"""DUET-030: variantes do gateway de memória (protótipo m15b) para cortar custo sem perder salvaguardas.
  base      gateway m15b como está (cada passo grava e confirma em separado; leitura reinvalida todas as fontes)
  targeted  leitura reinvalida só a fonte da chave lida
  txn       uma transação por operação: tudo confirma junto no fim, e uma operação recusada não deixa escrita parcial
  both      targeted + txn
Mede latência por operação, confirmações (commits) por operação e escritas parciais deixadas por operações recusadas.
Uso: PYTHONPATH=<arvore>/src python3 -P m30_gateway_variants.py N OUT.json"""
import base64, json, os, secrets, sqlite3, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import m15b_memory_gateway as g
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization

class Counting:
    """Encaminha tudo para a conexão real; conta commits e, no modo adiado, não confirma."""
    def __init__(self, real, defer): self._real, self._defer, self.commits = real, defer, 0
    def commit(self):
        if not self._defer: self.commits += 1; self._real.commit()
    def __getattr__(self, name): return getattr(self._real, name)

class VGateway(g.Gateway):
    def __init__(self, *a, targeted=False, txn=False, **k):
        super().__init__(*a, **k); self.targeted, self.txn = targeted, txn
        self.real = self.kc.db; self.real_commits = 0
    def handle(self, msg):
        body = msg.get("body", {})
        proxy = Counting(self.real, defer=self.txn); self.kc.db = proxy
        saved = g.ORACLE_KEYS
        if self.targeted and body.get("op") == "read":
            i = int(body.get("i", -1)); g.ORACLE_KEYS = [i] if i in saved else []
        try:
            if self.txn and not self.real.in_transaction: self.real.execute("BEGIN")
            r = super().handle(msg)
            if self.txn:
                if r.get("ok"): self.real.commit(); self.real_commits += 1
                else: self.real.rollback()
            return r
        except Exception:
            if self.txn: self.real.rollback()
            raise
        finally:
            g.ORACLE_KEYS = saved; self.real_commits += proxy.commits; self.kc.db = self.real

def pub(k): return base64.b64encode(k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
def msg(body, key): return {"body": body, "sig": base64.b64encode(key.sign(g.canon(body))).decode()}
def q(xs, p): xs = sorted(xs); return round(1000 * xs[int(p * (len(xs) - 1))], 3)

def run(variant, n):
    dbdir, statedir = tempfile.mkdtemp(), tempfile.mkdtemp()
    g.write_state(statedir, {str(i): 1 for i in range(g.K)})
    ka, ks = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
    reg = {"a1": {"role": "agent", "pub": pub(ka)}, "s1": {"role": "supervisor", "pub": pub(ks)}}
    gw = VGateway(dbdir, statedir, reg, "gateway", targeted=variant in ("targeted", "both"), txn=variant in ("txn", "both"))
    st = g.read_state(statedir); T = {"propose": [], "verify": [], "read": []}; ops = 0; wrong = 0; kinds = {}; first_bad = None
    for j in range(n):
        i = j % 4
        t0 = time.perf_counter()
        r = gw.handle(msg({"agent_id": "a1", "op": "propose", "i": i, "value": g.val(i, st[str(i)]), "nonce": secrets.token_hex(8), "ts": time.time()}, ka))
        t1 = time.perf_counter()
        gw.handle(msg({"agent_id": "s1", "op": "verify", "entry_id": r["id"], "source_sha256": g.sha(i, st[str(i)]), "nonce": secrets.token_hex(8), "ts": time.time()}, ks))
        t2 = time.perf_counter()
        rr = gw.handle(msg({"agent_id": "a1", "op": "read", "i": i, "nonce": secrets.token_hex(8), "ts": time.time()}, ka))
        t3 = time.perf_counter(); ops += 3
        if rr.get("status") != "known" or rr.get("values") != [g.val(i, st[str(i)])] * len(rr.get("values", [])):
            wrong += 1; kind = rr.get("status") if rr.get("status") != "known" else "known_wrong_value"
            kinds[kind] = kinds.get(kind, 0) + 1; first_bad = j if first_bad is None else first_bad
        T["propose"].append(t1 - t0); T["verify"].append(t2 - t1); T["read"].append(t3 - t2)
        if j % 50 == 49:  # a fonte de uma chave muda: versões antigas viram velhas; o leitor não pode receber o valor antigo
            k = (j // 50) % 4; st[str(k)] += 1; g.write_state(statedir, st)
    # operação recusada no meio: declarar fato com tipo inválido depois da captura (escrita parcial?)
    before = gw.real.execute("select count(*) from knowledge_entries").fetchone()[0]
    orig_declare = gw.kc.declare_fact
    def bad(*a, **k): raise ValueError("falha simulada depois da captura")
    gw.kc.declare_fact = bad
    r = gw.handle(msg({"agent_id": "a1", "op": "propose", "i": 0, "value": "x", "nonce": secrets.token_hex(8), "ts": time.time()}, ka))
    gw.kc.declare_fact = orig_declare
    after = gw.real.execute("select count(*) from knowledge_entries").fetchone()[0]
    return {"variant": variant, "n": n, "ms": {op: {"p50": q(v, .5), "p95": q(v, .95)} for op, v in T.items()},
            "commits_per_op": round(gw.real_commits / (ops + 1), 2), "wrong_or_unknown_reads": wrong, "bad_read_kinds": kinds, "first_bad_iteration": first_bad,
            "partial_write_after_refused_op": after - before, "refused_ok": r.get("ok")}

if __name__ == "__main__":
    n, out = int(sys.argv[1]), sys.argv[2]
    res = [run(v, n) for v in ("base", "targeted", "txn", "both")]
    for r in res: print(json.dumps(r))
    open(out, "w").write(json.dumps(res, indent=1))
