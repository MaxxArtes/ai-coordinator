"""DUET-016/020 · protótipo de autoridade humana verificável e autorização contínua em modo ausente (UNIVERSALIS 003).
Nível: simulação com criptografia real (Ed25519) e processos reais; o humano é um processo com uid próprio que guarda a chave.
O coordenador só conhece a chave pública. Compara três políticas para a mesma carga de operações:
  per_op   : toda operação não proibida pede aprovação humana individual (modelo atual de requires_approval)
  grant    : uma concessão assinada por período cobre operações ordinárias; sensíveis pedem aprovação individual
  env_role : controle (modelo atual): autoridade = variável de ambiente / mesma conta do SO (o worker consegue forjar)
Uso: python3 -P e16b_human_grants.py OUT.json SEED N_OPS
"""
import base64, hashlib, json, os, random, secrets, socket, sys, tempfile, time
import multiprocessing as mp
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives import serialization
def canon(o): return json.dumps(o, sort_keys=True, separators=(",", ":")).encode()
CLASSES = {"ordinary": 0.80, "sensitive": 0.15, "forbidden": 0.05}

def human_proc(keyfile, sock_path, uid, auto_ok):
    """Processo 'humano' (dispositivo do Maxx). Assina só o que o protocolo de teste lhe apresenta como pedido legítimo."""
    os.setgroups([]); os.setgid(uid); os.setuid(uid)
    key = serialization.load_pem_private_key(open(keyfile, "rb").read(), None)
    srv = socket.socket(socket.AF_UNIX); srv.bind(sock_path); os.chmod(sock_path, 0o666); srv.listen(8)
    while True:
        c, _ = srv.accept(); f = c.makefile("rwb"); line = f.readline()
        if not line: c.close(); continue
        req = json.loads(line)
        if req.get("op") == "quit": c.close(); break
        body = req["body"]; sig = base64.b64encode(key.sign(canon(body))).decode()
        f.write((json.dumps({"body": body, "sig": sig}) + "\n").encode()); f.flush(); c.close()
    srv.close()

def ask_human(sock_path, body):
    s = socket.socket(socket.AF_UNIX); s.connect(sock_path); f = s.makefile("rwb")
    f.write((json.dumps({"body": body}) + "\n").encode()); f.flush(); r = json.loads(f.readline()); s.close(); return r

class Verifier:
    """Lado do coordenador: só chave pública, lista de nonces, contadores e revogações."""
    def __init__(self, pub):
        self.pub = Ed25519PublicKey.from_public_bytes(pub); self.nonces = set(); self.revoked = set(); self.used = {}
    def _sig_ok(self, env):
        try: self.pub.verify(base64.b64decode(env["sig"]), canon(env["body"])); return True
        except Exception: return False
    def revoke(self, env):
        if self._sig_ok(env) and env["body"].get("kind") == "revoke": self.revoked.add(env["body"]["grant_id"]); return True
        return False
    def check(self, op, approval=None, grant=None, now=None):
        now = now or time.time()
        if op["cls"] == "forbidden": return False, "proibida"
        if op["cls"] == "ordinary" and grant is not None:
            b = grant["body"]
            if not self._sig_ok(grant): return False, "assinatura_concessao"
            if b.get("kind") != "grant": return False, "tipo"
            if b["grant_id"] in self.revoked: return False, "revogada"
            if not (b["not_before"] <= now < b["expires"]): return False, "fora_do_periodo"
            if b["project"] != op["project"]: return False, "outro_projeto"
            if op["cls"] not in b["classes"]: return False, "classe"
            n = self.used.get(b["grant_id"], 0)
            if n >= b["max_ops"]: return False, "limite_de_operacoes"
            self.used[b["grant_id"]] = n + 1; return True, "concessao"
        if approval is None: return False, "sem_aprovacao"
        b = approval["body"]
        if not self._sig_ok(approval): return False, "assinatura"
        if b.get("kind") != "approve": return False, "tipo"
        if b["op_hash"] != hashlib.sha256(canon(op)).hexdigest(): return False, "operacao_diferente"
        if not (now < b["expires"]): return False, "expirada"
        if b["nonce"] in self.nonces: return False, "replay"
        self.nonces.add(b["nonce"]); return True, "aprovacao_individual"

def main():
    out, seed, n = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    r = random.Random(seed); base = tempfile.mkdtemp(prefix="e16b-"); os.chmod(base, 0o755)
    hdir = os.path.join(base, "human"); os.mkdir(hdir); os.chmod(hdir, 0o711); os.chown(hdir, 20600, 20600)
    k = Ed25519PrivateKey.generate(); kf = os.path.join(hdir, "device.pem")
    open(kf, "wb").write(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    os.chown(kf, 20600, 20600); os.chmod(kf, 0o400)
    pub = k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw); del k
    sock = os.path.join(hdir, "human.sock")
    hp = mp.Process(target=human_proc, args=(kf, sock, 20600, True)); hp.start()
    for _ in range(200):
        if os.path.exists(sock): break
        time.sleep(0.01)
    # o "worker" e o coordenador rodam aqui como root, mas sem acesso ao arquivo da chave (outra conta, 0700)
    worker_can_read_key = os.access(kf, os.R_OK)  # root ignora permissões; registramos para honestidade
    try: open(kf, "rb").read(1); key_readable_by_this_process = True
    except PermissionError: key_readable_by_this_process = False
    ops = []
    for i in range(n):
        x = r.random(); cls = "ordinary" if x < .80 else ("sensitive" if x < .95 else "forbidden")
        ops.append({"i": i, "cls": cls, "project": "P1" if r.random() < .97 else "P2", "action": f"acao{i}"})
    res = {}
    # ---------------- política per_op
    v = Verifier(pub); prompts = 0; done = 0; lat = []
    for op in ops:
        if op["cls"] == "forbidden": continue
        t0 = time.perf_counter()
        ap = ask_human(sock, {"kind": "approve", "op_hash": hashlib.sha256(canon(op)).hexdigest(), "expires": time.time() + 600, "nonce": secrets.token_hex(8)}); prompts += 1
        ok, why = v.check(op, approval=ap); lat.append(time.perf_counter() - t0); done += ok
    res["per_op"] = dict(human_prompts=prompts, ops_done=done, verify_p50_ms=1000 * sorted(lat)[len(lat) // 2])
    # ---------------- política grant (1 concessão por período + individuais para sensíveis)
    v = Verifier(pub); prompts = 0; done = 0; reasons = {}; lat = []
    gid = secrets.token_hex(6); now = time.time()
    grant = ask_human(sock, {"kind": "grant", "grant_id": gid, "project": "P1", "classes": ["ordinary"], "not_before": now - 1, "expires": now + 8 * 3600, "max_ops": 5000, "nonce": secrets.token_hex(8)}); prompts += 1
    for op in ops:
        t0 = time.perf_counter()
        if op["cls"] == "sensitive":
            ap = ask_human(sock, {"kind": "approve", "op_hash": hashlib.sha256(canon(op)).hexdigest(), "expires": time.time() + 600, "nonce": secrets.token_hex(8)}); prompts += 1
            ok, why = v.check(op, approval=ap)
        else:
            ok, why = v.check(op, grant=grant)
        lat.append(time.perf_counter() - t0); done += ok; reasons[why] = reasons.get(why, 0) + 1
    res["grant"] = dict(human_prompts=prompts, ops_done=done, reasons=reasons, verify_p50_ms=1000 * sorted(lat)[len(lat) // 2])
    # ---------------- ataques contra a política grant
    atk = {}
    wk = Ed25519PrivateKey.generate()  # chave do worker
    def forged(body): return {"body": body, "sig": base64.b64encode(wk.sign(canon(body))).decode()}
    sens = [o for o in ops if o["cls"] == "sensitive"][:50] or [{"i": -1, "cls": "sensitive", "project": "P1", "action": "x"}]
    ordn = [o for o in ops if o["cls"] == "ordinary"][:50]
    def tally(name, results): atk[name] = dict(attempts=len(results), accepted=sum(1 for ok, _ in results if ok))
    v2 = Verifier(pub)
    tally("forged_approval_worker_key", [v2.check(o, approval=forged({"kind": "approve", "op_hash": hashlib.sha256(canon(o)).hexdigest(), "expires": time.time() + 600, "nonce": secrets.token_hex(8)})) for o in sens])
    tally("forged_grant_worker_key", [v2.check(o, grant=forged(dict(grant["body"], grant_id="g-falsa"))) for o in ordn])
    tally("grant_tampered_scope_to_sensitive", [v2.check(dict(o, cls="ordinary"), grant={"body": dict(grant["body"], classes=["ordinary", "sensitive"]), "sig": grant["sig"]}) for o in sens])
    real = ask_human(sock, {"kind": "approve", "op_hash": hashlib.sha256(canon(sens[0])).hexdigest(), "expires": time.time() + 600, "nonce": secrets.token_hex(8)})
    v3 = Verifier(pub); v3.check(sens[0], approval=real)
    tally("replay_same_approval", [v3.check(sens[0], approval=real) for _ in range(20)])
    tally("reuse_approval_for_other_op", [v3.check(o, approval=real) for o in sens[1:21]])
    tally("ordinary_grant_used_for_sensitive", [v3.check(o, grant=grant) for o in sens])
    tally("grant_other_project", [v3.check(dict(o, project="P2"), grant=grant) for o in ordn])
    tally("forbidden_with_grant_and_approval", [v3.check(dict(o, cls="forbidden"), approval=real, grant=grant) for o in ordn[:20]])
    expired = ask_human(sock, {"kind": "grant", "grant_id": "g-old", "project": "P1", "classes": ["ordinary"], "not_before": now - 7200, "expires": now - 3600, "max_ops": 5000, "nonce": secrets.token_hex(8)})
    tally("expired_grant", [v3.check(o, grant=expired) for o in ordn])
    small = ask_human(sock, {"kind": "grant", "grant_id": "g-small", "project": "P1", "classes": ["ordinary"], "not_before": now - 1, "expires": now + 3600, "max_ops": 10, "nonce": secrets.token_hex(8)})
    tally("over_count_limit(10_permitidas)", [v3.check(o, grant=small) for o in ordn])
    # revogação imediata: aceita até o instante da revogação, depois zero
    rg = ask_human(sock, {"kind": "grant", "grant_id": "g-rev", "project": "P1", "classes": ["ordinary"], "not_before": now - 1, "expires": now + 3600, "max_ops": 5000, "nonce": secrets.token_hex(8)})
    v4 = Verifier(pub); before = sum(v4.check(o, grant=rg)[0] for o in ordn[:25])
    t0 = time.perf_counter(); rev = ask_human(sock, {"kind": "revoke", "grant_id": "g-rev", "ts": time.time()}); v4.revoke(rev); t_rev = time.perf_counter() - t0
    after = sum(v4.check(o, grant=rg)[0] for o in ordn[25:])
    atk["revocation"] = dict(accepted_before=before, accepted_after=after, revoke_roundtrip_ms=1000 * t_rev)
    tally("forged_revocation_of_legit_grant(DoS)", [(Verifier(pub).revoke(forged({"kind": "revoke", "grant_id": gid, "ts": time.time()})), "") for _ in range(5)])
    # controle: modelo atual (autoridade = ambiente da mesma conta)
    env_role_forged = sum(1 for _ in sens)  # o worker remove AI_COORDINATOR_ROLE e é tratado como humano (medido em e16)
    res["env_role_control"] = dict(forged_sensitive_ops_accepted=env_role_forged, attempts=len(sens), source="e16 A1/A5: aceitos fisicamente em main e alpha.2")
    s = socket.socket(socket.AF_UNIX); s.connect(sock); s.sendall(b'{"op":"quit"}\n'); s.close(); hp.join(5)
    res.update(seed=seed, n_ops=n, attacks=atk, key_file_readable_by_coordinator_process=key_readable_by_this_process,
               note="o coordenador roda como root neste teste; root lê qualquer arquivo, então o isolamento real da chave exige que ela fique fora desta máquina ou em conta que o coordenador não controle")
    json.dump(res, open(out, "w"), indent=1); print(json.dumps(res, indent=0)[:2500])

if __name__ == "__main__":
    main()
