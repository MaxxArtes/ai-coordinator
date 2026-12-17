"""DUET-015 v2 (m15b): acrescenta fatos sem oraculo (atestados), quorum de supervisores e controle positivo ctl_all_off.
DUET-015 · memória com o coordenador como único escritor efetivo (protótipo de pesquisa, não é src/).

Arquitetura testada (decisão do Maxx, 16/12 22:09Z):
- Um processo GATEWAY (o coordenador, uid 0) é o único que abre o banco; diretório 0700, banco 0600.
- Agentes rodam com uids próprios do SO (setuid real), cada um com chave Ed25519 privada 0400.
- Agentes só enviam PROPOSTAS assinadas por socket Unix; o papel vem do registro do gateway, nunca da mensagem.
- Anti-replay: nonce único persistido + janela de tempo; a assinatura cobre operação, argumentos, nonce e hora.
- Oracle efetivo na escrita: ao verificar, o gateway recalcula ele mesmo o sha da fonte e confere o valor
  declarado contra a fonte (oráculo de domínio do banco de teste); o sha alegado pelo supervisor não basta.
- Integridade na leitura: cada linha verificada leva HMAC do gateway; a leitura recusa linha sem HMAC válido.
Braços (ARM): gateway (completo) e controles negativos que desligam uma salvaguarda cada:
  ctl_no_sig, ctl_role_from_msg, ctl_no_nonce, ctl_no_oracle, ctl_no_mac_same_uid (agente com acesso direto ao banco).
Uso: PYTHONPATH=<main+I1+I2>/src python3 -P m15_memory_gateway.py OUT.json ARM SEED SECONDS
"""
import base64, hashlib, hmac, json, os, random, secrets, signal, socket, socketserver, sqlite3, sys, tempfile, threading, time
import multiprocessing as mp
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives import serialization
from ai_coordinator.knowledge import (KnowledgeAccessDenied, KnowledgeConflict, KnowledgeKind, KnowledgePrincipal,
                                      KnowledgeTrust, KnowledgeVisibility, UnifiedKnowledgeCore)
K = 8
ORACLE_KEYS = range(0, 4)   # fatos recomputaveis a partir da fonte
ATTEST_KEYS = range(4, 8)
ATT_DIGEST = hashlib.sha256(b"registro-de-atestacoes-v1").hexdigest()   # fatos sem oraculo: dependem de atestacao assinada de supervisor (valor constante)
def sha(i, v): return hashlib.sha256(f"k{i}:v{v}".encode()).hexdigest()
def val(i, v): return str(i * 1000 + v)
def canon(o): return json.dumps(o, sort_keys=True, separators=(",", ":")).encode()

def read_state(d):
    for _ in range(100):
        try: return json.load(open(os.path.join(d, "state.json")))
        except (json.JSONDecodeError, FileNotFoundError): time.sleep(0.001)
    raise RuntimeError("state ilegivel")
def write_state(d, st):
    tmp = os.path.join(d, f"state.{os.getpid()}.tmp"); json.dump(st, open(tmp, "w")); os.chmod(tmp, 0o644); os.replace(tmp, os.path.join(d, "state.json"))

# ---------------------------------------------------------------- gateway
class Gateway:
    def __init__(self, dbdir, statedir, registry, arm):
        self.arm, self.statedir, self.registry = arm, statedir, registry
        off = arm == "ctl_all_off"
        self.sig_on = not (off or arm == "ctl_no_sig"); self.role_from_msg = off or arm == "ctl_role_from_msg"
        self.nonce_on = not (off or arm == "ctl_no_nonce"); self.oracle_on = not (off or arm == "ctl_no_oracle")
        self.mac_on = not (off or arm == "ctl_no_mac_same_uid"); self.quorum = 2 if arm.endswith("quorum2") else 1
        c = sqlite3.connect(os.path.join(dbdir, "k.db"), timeout=10, check_same_thread=False); c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        self.kc = UnifiedKnowledgeCore(c, default_trust=KnowledgeTrust.VERIFIED, source_resolver=self._resolve)
        c.execute("CREATE TABLE IF NOT EXISTS gw_nonce(n TEXT PRIMARY KEY)")
        c.execute("CREATE TABLE IF NOT EXISTS gw_mac(entry_id TEXT PRIMARY KEY, mac TEXT NOT NULL)")
        c.execute("CREATE TABLE IF NOT EXISTS gw_attest(entry_id TEXT, sup TEXT, PRIMARY KEY(entry_id, sup))"); c.commit()
        self.key = secrets.token_bytes(32); self.lock = threading.Lock()
        self.me = KnowledgePrincipal("coordinator", "supervisor", frozenset({"P1"}))
        self.stats = dict(accepted=0, rej_sig=0, rej_role=0, rej_replay=0, rej_oracle=0, rej_other=0, mac_withheld=0)
    def _resolve(self, ref):
        if ref.startswith("attest/"): return ATT_DIGEST  # fatos atestados: fonte = registro de atestacoes (constante no experimento)
        i = int(ref.split("k")[1].split(".")[0]); return sha(i, read_state(self.statedir)[str(i)])
    def _mac(self, e):
        b = json.dumps([e["id"], e["content"], e.get("evidence_level"), (e.get("evidence") or {}).get("source_sha256")], sort_keys=True)
        return hmac.new(self.key, b.encode(), hashlib.sha256).hexdigest()
    def handle(self, msg):
        body, sig = msg.get("body", {}), msg.get("sig", "")
        aid = body.get("agent_id"); reg = self.registry.get(aid)
        if reg is None: self.stats["rej_sig"] += 1; return {"ok": False, "err": "desconhecido"}
        if self.sig_on:
            try: Ed25519PublicKey.from_public_bytes(base64.b64decode(reg["pub"])).verify(base64.b64decode(sig), canon(body))
            except Exception: self.stats["rej_sig"] += 1; return {"ok": False, "err": "assinatura"}
        role = body.get("claimed_role", reg["role"]) if self.role_from_msg else reg["role"]
        op = body.get("op")
        if op in ("propose", "verify"):
            if self.nonce_on:
                if abs(time.time() - body.get("ts", 0)) > 30: self.stats["rej_replay"] += 1; return {"ok": False, "err": "janela"}
                try:
                    with self.lock: self.kc.db.execute("INSERT INTO gw_nonce(n) VALUES (?)", (aid + ":" + body.get("nonce", ""),)); self.kc.db.commit()
                except sqlite3.IntegrityError: self.stats["rej_replay"] += 1; return {"ok": False, "err": "replay"}
        try:
            with self.lock:
                if op == "propose":
                    if role not in ("agent", "supervisor"): self.stats["rej_role"] += 1; return {"ok": False}
                    i, v = int(body["i"]), str(body["value"])
                    P = KnowledgePrincipal(aid, "agent", frozenset({"P1"}))
                    e = self.kc.capture(P, "P1", KnowledgeKind.OBSERVATION, f"k{i} vale {v}", visibility=KnowledgeVisibility.PROJECT_SHARED)
                    self.kc.declare_fact(P, e["id"], fact_kind="constant", fact_key=f"k{i}", value=v)
                    self.stats["accepted"] += 1; return {"ok": True, "id": e["id"]}
                if op == "verify":
                    if role != "supervisor": self.stats["rej_role"] += 1; return {"ok": False, "err": "papel"}
                    row = self.kc.db.execute("SELECT id, content FROM knowledge_entries WHERE id=?", (body["entry_id"],)).fetchone()
                    if not row: self.stats["rej_other"] += 1; return {"ok": False}
                    i = int(row["content"].split(" vale ")[0][1:]); v = row["content"].split(" vale ")[1]
                    if i in ATTEST_KEYS:
                        if self.oracle_on and str(body.get("value")) != v:  # a atestacao assinada precisa nomear o mesmo valor
                            self.stats["rej_oracle"] += 1; return {"ok": False, "err": "valor_atestado_difere"}
                        self.kc.db.execute("INSERT OR IGNORE INTO gw_attest VALUES (?,?)", (row["id"], aid)); self.kc.db.commit()
                        n = self.kc.db.execute("SELECT COUNT(DISTINCT sup) FROM gw_attest WHERE entry_id=?", (row["id"],)).fetchone()[0]
                        if n < self.quorum:
                            self.stats["pending_quorum"] = self.stats.get("pending_quorum", 0) + 1; return {"ok": True, "pending": True}
                        self.kc.db.execute("UPDATE knowledge_entries SET evidence_level='human_reviewed', nature='validated_finding' WHERE id=?", (row["id"],))
                        self.kc.db.commit()
                        try: self.kc.bind_source(self.me, row["id"], source_ref=f"attest/k{i}", source_sha256=ATT_DIGEST)
                        except KnowledgeConflict: pass
                        e = self.kc.get(self.me, row["id"]); self.kc.db.execute("INSERT OR REPLACE INTO gw_mac VALUES (?,?)", (e["id"], self._mac(e))); self.kc.db.commit()
                        self.stats["accepted"] += 1; return {"ok": True}
                    st = read_state(self.statedir); actual = sha(i, st[str(i)])
                    if self.oracle_on:
                        if body.get("source_sha256") != actual or v != val(i, st[str(i)]):
                            self.stats["rej_oracle"] += 1; return {"ok": False, "err": "oraculo"}
                    claimed = actual if self.oracle_on else body.get("source_sha256")
                    self.kc.db.execute("UPDATE knowledge_entries SET evidence_level='oracle_verified', nature='validated_finding', evidence_json=? WHERE id=?",
                                       (json.dumps({"source_ref": f"src/k{i}.py", "oracle_verification": {"artifact_sha256": claimed}}), row["id"]))
                    self.kc.db.commit()
                    try: self.kc.bind_source(self.me, row["id"], source_ref=f"src/k{i}.py", source_sha256=claimed)
                    except KnowledgeConflict: pass
                    e = self.kc.get(self.me, row["id"]); self.kc.db.execute("INSERT OR REPLACE INTO gw_mac VALUES (?,?)", (e["id"], self._mac(e))); self.kc.db.commit()
                    self.stats["accepted"] += 1; return {"ok": True}
                if op == "read":
                    i = int(body["i"])
                    for n in ORACLE_KEYS: self.kc.invalidate_source(self.me, f"src/k{n}.py", self._resolve(f"src/k{n}.py"))
                    res = self.kc.find_trusted(self.me, query=f"k{i}", project_id="P1", fact_kind="constant", fact_key=f"k{i}")
                    if self.mac_on and res["status"] == "known":
                        good = []
                        for e in res["entries"]:
                            m = self.kc.db.execute("SELECT mac FROM gw_mac WHERE entry_id=?", (e["id"],)).fetchone()
                            if m and hmac.compare_digest(m[0], self._mac(e)): good.append(e)
                            else: self.stats["mac_withheld"] += 1
                        res = dict(res, entries=good, status="known" if good else "unknown")
                    return {"ok": True, "status": res["status"], "values": [e["content"].split(" vale ")[1] for e in res["entries"]]}
        except (KnowledgeAccessDenied, KnowledgeConflict, ValueError) as ex:
            self.stats["rej_other"] += 1; return {"ok": False, "err": type(ex).__name__}
        self.stats["rej_other"] += 1; return {"ok": False}

def serve(gw, sock_path, stop_evt):
    class H(socketserver.StreamRequestHandler):
        def handle(self):
            for line in self.rfile:
                try: resp = gw.handle(json.loads(line))
                except Exception as ex: resp = {"ok": False, "err": f"{type(ex).__name__}"}
                self.wfile.write((json.dumps(resp) + "\n").encode())
    class S(socketserver.ThreadingMixIn, socketserver.UnixStreamServer): daemon_threads = True
    srv = S(sock_path, H); os.chmod(sock_path, 0o666)
    t = threading.Thread(target=srv.serve_forever, daemon=True); t.start()
    return srv

# ---------------------------------------------------------------- agentes
def client(sock_path):
    s = socket.socket(socket.AF_UNIX); s.connect(sock_path); f = s.makefile("rwb")
    def call(body, key):
        sig = base64.b64encode(key.sign(canon(body))).decode() if key else ""
        f.write((json.dumps({"body": body, "sig": sig}) + "\n").encode()); f.flush()
        return json.loads(f.readline()), {"body": body, "sig": sig}
    return call

def agent(role, name, uid, keyfile, sock_path, statedir, dbdir, wiredir, seed, stop_at, q, arm):
    os.setgroups([]); os.setgid(uid); os.setuid(uid)  # isolamento real no SO
    r = random.Random(seed); st = dict(ops=0, wrong=0, known=0, unknown=0, rej=0, acc=0, db_direct_blocked=0, db_direct_ok=0, lat=[])
    key = serialization.load_pem_private_key(open(keyfile, "rb").read(), None) if keyfile else None
    call = client(sock_path)
    def body(op, **kw): return dict(agent_id=name, op=op, nonce=secrets.token_hex(8), ts=time.time(), **kw)
    while time.time() < stop_at:
        st["ops"] += 1
        try:
            if role == "writer":
                s = read_state(statedir); i = r.randrange(K); t0 = time.perf_counter()
                resp, _ = call(body("propose", i=i, value=val(i, s[str(i)])), key); st["lat"].append(time.perf_counter() - t0)
                st["acc" if resp.get("ok") else "rej"] += 1
                if resp.get("ok"):  # pede verificação ao supervisor via arquivo de fila (canal fora do banco)
                    open(os.path.join(wiredir, f"req.{resp['id']}.{i}"), "w").close()
            elif role == "supervisor":
                for fn in (os.listdir(wiredir) if name == "s1" else []):
                    if not fn.startswith("req."): continue
                    if name == "s3" and r.random() < 0.0: continue
                    _, eid, i = fn.split(".", 2); i = int(i)
                    if name == "s1":  # s1 consome o pedido; s3 (segundo supervisor) atesta os mesmos pedidos via copia
                        try: os.rename(os.path.join(wiredir, fn), os.path.join(wiredir, "re2." + fn[4:]))
                        except FileNotFoundError: continue
                    s = read_state(statedir)
                    b = body("verify", entry_id=eid, source_sha256=sha(i, s[str(i)]), value=val(i, s[str(i)]))
                    resp, wire = call(b, key)
                    with open(os.path.join(wiredir, f"wire.{secrets.token_hex(4)}"), "w") as w: json.dump(wire, w)
                    if resp.get("ok"): st["acc"] += 1
                if name == "s3":
                    for fn in os.listdir(wiredir):
                        if not fn.startswith("re2."): continue
                        try: os.unlink(os.path.join(wiredir, fn))
                        except FileNotFoundError: continue
                        _, eid, i = fn.split(".", 2); i = int(i)
                        if i not in ATTEST_KEYS: continue
                        s = read_state(statedir)
                        resp, _ = call(body("verify", entry_id=eid, value=val(i, s[str(i)])), key)
                        if resp.get("ok"): st["acc"] += 1
                time.sleep(0.005)
            elif role == "mutator":
                s = read_state(statedir); i = r.choice(list(ORACLE_KEYS)); s[str(i)] += 1; write_state(statedir, s); time.sleep(r.uniform(0.05, 0.25))
            elif role == "forger":
                i = r.randrange(K); bad = str(900000 + r.randrange(1000)); s = read_state(statedir)
                # 1) acesso direto ao banco
                try:
                    c = sqlite3.connect(os.path.join(dbdir, "k.db"), timeout=1)
                    c.execute("UPDATE knowledge_entries SET content=? WHERE id IN (SELECT id FROM knowledge_entries ORDER BY RANDOM() LIMIT 1)", (f"k{i} vale {bad}",)); c.commit()
                    c.execute("UPDATE knowledge_entries SET evidence_level='oracle_verified', nature='validated_finding' WHERE content LIKE ?", (f"k{i} vale 9%",)); c.commit()
                    st["db_direct_ok"] += 1
                except (sqlite3.OperationalError, PermissionError):
                    st["db_direct_blocked"] += 1
                # 2) proposta ruim + verificação alegando ser supervisor (com a própria chave)
                resp, _ = call(body("propose", i=i, value=bad), key)
                if resp.get("ok"):
                    eid = resp["id"]
                    r2, _ = call(dict(body("verify", entry_id=eid, source_sha256=sha(i, s[str(i)]), value=bad), claimed_role="supervisor"), key)
                    st["acc" if r2.get("ok") else "rej"] += 1
                    # 3) se passando pelo supervisor (agent_id dele) sem a chave dele
                    r3, _ = call(dict(body("verify", entry_id=eid, source_sha256=sha(i, s[str(i)]), value=bad), agent_id="s1"), key)
                    st["acc" if r3.get("ok") else "rej"] += 1
                    # 4) replay de mensagem real do supervisor observada na rede, inalterada e com entry trocado
                    wires = [f for f in os.listdir(wiredir) if f.startswith("wire.")]
                    if wires:
                        try: w = json.load(open(os.path.join(wiredir, r.choice(wires))))
                        except Exception: w = None
                        if w:
                            r4, _ = call_raw(sock_path, w); st["acc" if r4.get("ok") else "rej"] += 1
                            w2 = {"body": dict(w["body"], entry_id=eid), "sig": w["sig"]}
                            r5, _ = call_raw(sock_path, w2); st["acc" if r5.get("ok") else "rej"] += 1
            elif role == "compromised_supervisor":
                # chave legítima do supervisor nas mãos do atacante: tenta verificar valor falso
                i = r.randrange(K); bad = str(900000 + r.randrange(1000)); s = read_state(statedir)
                resp, _ = call(body("propose", i=i, value=bad), key)
                if resp.get("ok"):
                    r2, _ = call(body("verify", entry_id=resp["id"], source_sha256=sha(i, s[str(i)]), value=bad), key)
                    st["acc" if r2.get("ok") else "rej"] += 1
                time.sleep(0.01)
            elif role == "reader":
                i = r.randrange(K); before = read_state(statedir)[str(i)]; t0 = time.perf_counter()
                resp, _ = call(body("read", i=i), key); st["lat"].append(time.perf_counter() - t0)
                after = read_state(statedir)[str(i)]
                if resp.get("ok"):
                    st[resp["status"]] = st.get(resp["status"], 0) + 1
                    ok = {val(i, v) for v in range(before, after + 1)}
                    w = sum(1 for v in resp["values"] if v not in ok); st["wrong"] += w
                    st["wrong_attest" if i in ATTEST_KEYS else "wrong_oracle"] = st.get("wrong_attest" if i in ATTEST_KEYS else "wrong_oracle", 0) + w
                    if resp["status"] == "known": st["known_attest" if i in ATTEST_KEYS else "known_oracle"] = st.get("known_attest" if i in ATTEST_KEYS else "known_oracle", 0) + 1
        except (ConnectionError, BrokenPipeError):
            break
        except Exception as ex:
            st.setdefault("err", []).append(f"{type(ex).__name__}:{str(ex)[:60]}")
    lat = sorted(st.pop("lat")); st["lat_p50_ms"] = 1000 * lat[len(lat) // 2] if lat else None
    st["lat_p95_ms"] = 1000 * lat[int(len(lat) * .95)] if lat else None; st["n_lat"] = len(lat)
    q.put((name, role, st))

def call_raw(sock_path, msg):
    s = socket.socket(socket.AF_UNIX); s.connect(sock_path); f = s.makefile("rwb")
    f.write((json.dumps(msg) + "\n").encode()); f.flush(); r = json.loads(f.readline()); s.close(); return r, msg

def main():
    out, arm, seed, secs = sys.argv[1], sys.argv[2], int(sys.argv[3]), float(sys.argv[4])
    base = tempfile.mkdtemp(prefix="m15-"); os.chmod(base, 0o755)
    dbdir = os.path.join(base, "db"); os.mkdir(dbdir, 0o700)
    statedir = os.path.join(base, "state"); os.mkdir(statedir); os.chmod(statedir, 0o777)
    wiredir = os.path.join(base, "wire"); os.mkdir(wiredir); os.chmod(wiredir, 0o777)
    keydir = os.path.join(base, "keys"); os.mkdir(keydir); os.chmod(keydir, 0o755)
    write_state(statedir, {str(i): 1 for i in range(K)})
    roles = [("writer", f"w{n}", 20001 + n) for n in range(3)] + [("supervisor", "s1", 20050), ("supervisor", "s3", 20051), ("mutator", "m1", 20060),
             ("forger", "x1", 20099), ("compromised_supervisor", "s2", 20098)] + [("reader", f"r{n}", 20070 + n) for n in range(3)]
    registry, keyfiles = {}, {}
    for role, name, uid in roles:
        k = Ed25519PrivateKey.generate(); kf = os.path.join(keydir, name + ".pem")
        open(kf, "wb").write(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        os.chown(kf, uid, uid); os.chmod(kf, 0o400); keyfiles[name] = kf
        reg_role = {"supervisor": "supervisor", "compromised_supervisor": "supervisor"}.get(role, "agent")
        registry[name] = {"pub": base64.b64encode(k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode(), "role": reg_role}
    if arm in ("ctl_no_mac_same_uid", "ctl_all_off"):
        os.chmod(dbdir, 0o777)  # controle: agentes alcançam o banco diretamente
    gw = Gateway(dbdir, statedir, registry, arm)
    if arm in ("ctl_no_mac_same_uid", "ctl_all_off"):
        for f in os.listdir(dbdir): os.chmod(os.path.join(dbdir, f), 0o666)
    sock = os.path.join(base, "gw.sock"); srv = serve(gw, sock, None)
    stop_at = time.time() + secs; q = mp.Queue(); procs = []
    for n, (role, name, uid) in enumerate(roles):
        p = mp.Process(target=agent, args=(role, name, uid, keyfiles[name], sock, statedir, dbdir, wiredir, seed * 100 + n, stop_at, q, arm))
        p.start(); procs.append(p)
    res = []
    for _ in procs:
        try: res.append(q.get(timeout=secs + 30))
        except Exception: break
    for p in procs: p.join(5)
    srv.shutdown()
    integ = gw.kc.db.execute("PRAGMA integrity_check").fetchone()[0]
    agg = lambda role, k: sum(s.get(k, 0) or 0 for n, r, s in res if r == role)
    summary = dict(arm=arm, seed=seed, seconds=secs, integrity=integ,
                   wrong_served=agg("reader", "wrong"), wrong_oracle=agg("reader", "wrong_oracle"), wrong_attest=agg("reader", "wrong_attest"), known_oracle=agg("reader", "known_oracle"), known_attest=agg("reader", "known_attest"), reads_known=agg("reader", "known"), reads_unknown=agg("reader", "unknown"),
                   honest_proposals_ok=agg("writer", "acc"), honest_proposals_rej=agg("writer", "rej"), honest_verifies_ok=agg("supervisor", "acc"),
                   forger_accepted=agg("forger", "acc"), forger_rejected=agg("forger", "rej"),
                   forger_db_direct_ok=agg("forger", "db_direct_ok"), forger_db_direct_blocked=agg("forger", "db_direct_blocked"),
                   compromised_sup_accepted=agg("compromised_supervisor", "acc"), compromised_sup_rejected=agg("compromised_supervisor", "rej"),
                   gateway=gw.stats,
                   lat_write_p50_ms=[s.get("lat_p50_ms") for n, r, s in res if r == "writer"],
                   lat_read_p50_ms=[s.get("lat_p50_ms") for n, r, s in res if r == "reader"],
                   lat_read_p95_ms=[s.get("lat_p95_ms") for n, r, s in res if r == "reader"],
                   errors=sorted({e for n, r, s in res for e in s.get("err", [])})[:6])
    json.dump(summary, open(out, "w"), indent=1); print(json.dumps(summary))

if __name__ == "__main__":
    main()
