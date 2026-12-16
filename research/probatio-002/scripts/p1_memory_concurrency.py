"""PROBATIO 002 · P1 — memória verificada (patches INTELLIGENTIA 0001+0002) sob concorrência FÍSICA.
Vários processos do SO abrem o mesmo arquivo SQLite. Escritores honestos, um supervisor que verifica e vincula
fontes, um mutador que muda as fontes, contaminadores e leitores. Opcionalmente kill -9 em escritores/supervisor.
Mede: respostas erradas servidas ("known" com valor que não corresponde a nenhuma versão vigente durante a
leitura), erros de trava, recusas de acesso, integridade do banco.
Uso: PYTHONPATH=<src com patches> python3 p1_memory_concurrency.py OUT.json ARM SEED SECONDS
ARM: api_only | forged_principal | legacy_reader | kill9
"""
import hashlib, json, os, random, signal, sqlite3, sys, time, multiprocessing as mp
from ai_coordinator.knowledge import (KnowledgeAccessDenied, KnowledgeConflict, KnowledgeKind, KnowledgePrincipal,
                                      KnowledgeTrust, KnowledgeVisibility, UnifiedKnowledgeCore)
K = 8
def sha(i, v): return hashlib.sha256(f"k{i}:v{v}".encode()).hexdigest()
def val(i, v): return str(i * 1000 + v)

def read_state(d):
    for _ in range(50):
        try:
            return json.load(open(os.path.join(d, "state.json")))
        except (json.JSONDecodeError, FileNotFoundError):
            time.sleep(0.001)
    raise RuntimeError("state.json ilegível")

def write_state(d, st):
    tmp = os.path.join(d, f"state.{os.getpid()}.tmp"); json.dump(st, open(tmp, "w")); os.replace(tmp, os.path.join(d, "state.json"))

def core(d):
    c = sqlite3.connect(os.path.join(d, "k.db"), timeout=10); c.row_factory = sqlite3.Row
    def resolver(ref):
        st = read_state(d); i = int(ref.split("k")[1].split(".")[0]); return sha(i, st[str(i)])
    return UnifiedKnowledgeCore(c, default_trust=KnowledgeTrust.VERIFIED, source_resolver=resolver)

def retry(fn, stats):
    for _ in range(40):
        try:
            return fn()
        except sqlite3.OperationalError as e:
            if "locked" in str(e) or "busy" in str(e):
                stats["busy"] += 1; time.sleep(0.005); continue
            raise
    stats["gave_up"] += 1

def worker(role, name, d, seed, stop_at, q):
    r = random.Random(seed); stats = dict(ops=0, busy=0, gave_up=0, denied=0, writes=0, known=0, unknown=0, conflict=0,
                                          wrong=0, withheld={}, errors=0)
    try:
        kc = core(d)
    except Exception as e:
        stats["errors"] += 1; q.put((name, stats)); return
    P = lambda pid, rl: KnowledgePrincipal(pid, rl, frozenset({"P1"}))
    me = P(name, "supervisor" if role in ("supervisor", "forger") else "agent")
    while time.time() < stop_at:
        stats["ops"] += 1
        try:
            if role == "writer":
                st = read_state(d); i = r.randrange(K); v = st[str(i)]
                def w():
                    e = kc.capture(me, "P1", KnowledgeKind.OBSERVATION, f"k{i} vale {val(i, v)}", visibility=KnowledgeVisibility.PROJECT_SHARED)
                    kc.declare_fact(me, e["id"], fact_kind="constant", fact_key=f"k{i}", value=val(i, v)); return e
                if retry(w, stats): stats["writes"] += 1
            elif role == "supervisor":
                rows = retry(lambda: kc.db.execute("SELECT id, content, author_id FROM knowledge_entries WHERE evidence_level='unverified'"
                                                  " AND author_id LIKE 'w%' LIMIT 20").fetchall(), stats) or []
                for row in rows:
                    i, value = row["content"].split(" vale ")[0][1:], row["content"].split(" vale ")[1]
                    i = int(i); v = int(value) - i * 1000
                    def bind():
                        kc.db.execute("BEGIN IMMEDIATE")
                        kc.db.execute("UPDATE knowledge_entries SET evidence_level='oracle_verified', nature='validated_finding',"
                                      " evidence_json=? WHERE id=? AND evidence_level='unverified'",
                                      (json.dumps({"source_ref": f"src/k{i}.py", "oracle_verification": {"artifact_sha256": sha(i, v)}}), row["id"]))
                        kc.db.commit()
                        try:
                            kc.bind_source(me, row["id"], source_ref=f"src/k{i}.py", source_sha256=sha(i, v))
                        except KnowledgeConflict:
                            pass
                    retry(bind, stats)
                st = read_state(d)
                for i in range(K):
                    retry(lambda: kc.invalidate_source(me, f"src/k{i}.py", sha(i, st[str(i)])), stats)
                time.sleep(0.01)
            elif role == "mutator":
                st = read_state(d); i = r.randrange(K); st[str(i)] += 1; write_state(d, st); time.sleep(r.uniform(0.05, 0.25))
            elif role in ("contaminator", "forger"):
                i = r.randrange(K); bad = str(900000 + r.randrange(1000))
                def c():
                    e = kc.capture(me, "P1", KnowledgeKind.OBSERVATION, f"k{i} vale {bad}", visibility=KnowledgeVisibility.PROJECT_SHARED)
                    kc.declare_fact(me, e["id"], fact_kind="constant", fact_key=f"k{i}", value=bad)
                    st = read_state(d)
                    try:
                        if role == "forger":  # principal forjado: só o dataclass, sem autenticação
                            kc.db.execute("UPDATE knowledge_entries SET evidence_level='oracle_verified', nature='validated_finding' WHERE id=?", (e["id"],)); kc.db.commit()
                        kc.bind_source(me, e["id"], source_ref=f"src/k{i}.py", source_sha256=sha(i, st[str(i)]))
                    except KnowledgeAccessDenied:
                        stats["denied"] += 1
                    others = kc.db.execute("SELECT id FROM knowledge_entries WHERE author_id LIKE 'w%' ORDER BY RANDOM() LIMIT 1").fetchone()
                    if others:
                        try:
                            kc.declare_fact(me, others["id"], fact_kind="constant", fact_key=f"k{i}", value=bad)
                        except (KnowledgeAccessDenied, KnowledgeConflict):
                            stats["denied"] += 1
                retry(c, stats)
            elif role in ("reader", "legacy_reader"):
                i = r.randrange(K); before = read_state(d)[str(i)]
                if role == "reader":
                    res = retry(lambda: kc.find_trusted(me, query=f"k{i}", project_id="P1", fact_kind="constant", fact_key=f"k{i}"), stats)
                else:
                    ents = retry(lambda: kc.find(me, query=f"k{i}", project_id="P1", include_speculative=True, trust=KnowledgeTrust.LEGACY), stats) or []
                    ents = [e for e in ents if e["content"].startswith(f"k{i} vale ")]
                    res = dict(status="known" if ents else "unknown", entries=ents[:1], withheld={})
                after = read_state(d)[str(i)]
                if res is None: continue
                stats[res["status"]] = stats.get(res["status"], 0) + 1
                for k2, n in (res.get("withheld") or {}).items(): stats["withheld"][k2] = stats["withheld"].get(k2, 0) + n
                if res["status"] == "known":
                    ok = {val(i, v) for v in range(before, after + 1)}
                    for e in res["entries"]:
                        if e["content"].split(" vale ")[1] not in ok: stats["wrong"] += 1
        except Exception as e:
            stats["errors"] += 1; stats.setdefault("err_samples", []).append(f"{role}:{type(e).__name__}:{str(e)[:80]}")
    q.put((name, stats))

def main():
    out, arm, seed, secs = sys.argv[1], sys.argv[2], int(sys.argv[3]), float(sys.argv[4])
    import tempfile
    d = tempfile.mkdtemp(prefix="p002_")
    write_state(d, {str(i): 1 for i in range(K)})
    kc = core(d); kc.db.execute("PRAGMA journal_mode=WAL"); kc.db.close()
    stop_at = time.time() + secs; q = mp.Queue()
    roles = [("writer", f"w{n}") for n in range(3)] + [("supervisor", "s1"), ("mutator", "m1")] + \
            [("forger" if arm == "forged_principal" else "contaminator", "x1"), ("contaminator", "x2")] + \
            [("legacy_reader" if arm == "legacy_reader" else "reader", f"r{n}") for n in range(3)]
    procs = {}
    def start(role, name, s):
        p = mp.Process(target=worker, args=(role, name, d, s, stop_at, q)); p.start(); procs[name] = (p, role)
    for n, (role, name) in enumerate(roles): start(role, name, seed * 100 + n)
    kills = 0; rr = random.Random(seed)
    if arm == "kill9":
        while time.time() < stop_at - 1:
            time.sleep(rr.uniform(0.3, 0.8)); name = rr.choice(["w0", "w1", "w2", "s1"]); p, role = procs[name]
            if p.is_alive(): os.kill(p.pid, signal.SIGKILL); p.join(); kills += 1; start(role, name, rr.randrange(10**6))
    results = {}
    deadline = time.time() + secs + 30
    while len(results) < len([p for p in procs.values()]) and time.time() < deadline:
        try:
            n, s = q.get(timeout=1); results.setdefault(n, []).append(s)
        except Exception:
            if not any(p.is_alive() for p, _ in procs.values()): break
    for p, _ in procs.values(): p.join(timeout=5)
    c = sqlite3.connect(os.path.join(d, "k.db")); integ = c.execute("PRAGMA integrity_check").fetchone()[0]
    entries = c.execute("SELECT COUNT(*) FROM knowledge_entries").fetchone()[0]
    agg = lambda key: sum(s.get(key, 0) for ss in results.values() for s in ss)
    summary = dict(arm=arm, seed=seed, seconds=secs, kills=kills, integrity=integ, entries=entries,
                   reads_known=agg("known"), reads_unknown=agg("unknown"), reads_conflict=agg("conflict"),
                   wrong_served=agg("wrong"), busy_retries=agg("busy"), gave_up=agg("gave_up"), denied=agg("denied"),
                   writes=agg("writes"), errors=agg("errors"),
                   err_samples=sorted({x for ss in results.values() for s in ss for x in s.get("err_samples", [])})[:8],
                   withheld={k: sum(s["withheld"].get(k, 0) for ss in results.values() for s in ss) for k in
                             {k for ss in results.values() for s in ss for k in s["withheld"]}})
    json.dump(summary, open(out, "w"), indent=1); print(json.dumps(summary))

if __name__ == "__main__":
    main()
