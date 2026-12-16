"""DISTRIBUTIO 003 · P1 — medição física: destino em processo/arquivo próprio atrás de HTTP real com
falhas injetadas (perda de requisição, ACK perdido, duplicação, atraso), kill -9 do DESTINO e dos
trabalhadores, crash em 4 pontos, partição além do lease, cancelamentos, reinício da fila, drenagem da
outbox até esvaziar para um consumidor durável noutro arquivo. Oráculo cruza os três arquivos.
Uso: python3 p1_remote_crash.py WORKDIR OUT.json CONFIG(fixed|control) SEEDS(1,2,3)
  fixed   = destino com cerca por token + lápide de compensação
  control = destino sem cerca e sem lápide (o que a 002 assumia implicitamente)
"""
import json, os, random, signal, socket, subprocess, sys, time, multiprocessing as mp
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "proto"))
import dq3
from dq3 import dq
from faultproxy import FaultProxy

N, WORKERS, LEASE, RUN_S = 400, 5, 0.6, 20
CRASH = {"before_intent": 0.02, "after_intent": 0.03, "after_effect": 0.04, "after_complete": 0.02}


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def start_sink(db, port, cfg):
    fence, tomb = ("1", "1") if cfg == "fixed" else ("0", "0")
    p = subprocess.Popen([sys.executable, os.path.join(HERE, "..", "proto", "sinkd.py"), db, str(port), fence, tomb],
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    p.stdout.readline()
    return p


def worker(qpath, wid, seed, stop_at, proxy_port):
    r = random.Random(seed)
    c = dq.connect(qpath); q = dq3.Queue3(c, dq.TrustStore(), "claude-duet")
    sink = dq3.RemoteSink(proxy_port, timeout=0.5)
    while time.time() < stop_at:
        got = q.claim(wid, time.time(), LEASE)
        if not got:
            time.sleep(0.01); continue
        tid, tok, idem = got
        if r.random() < CRASH["before_intent"]: os._exit(3)
        if not q.record_intent(tid, tok, idem, time.time()): continue
        if r.random() < CRASH["after_intent"]: os._exit(3)
        if wid.endswith("-part") and r.random() < 0.15:
            time.sleep(LEASE * 2.5)
        time.sleep(r.uniform(0.0, 0.01))
        ok = False
        for i in range(3):
            try:
                sink.apply(idem, tid, tok); ok = True; break
            except dq3.StaleToken:
                break
            except dq3.SinkUnavailable:
                time.sleep(0.03 * (i + 1))
        if not ok: continue
        if r.random() < CRASH["after_effect"]: os._exit(3)
        q.complete(tid, tok, idem, time.time())
        if r.random() < CRASH["after_complete"]: os._exit(3)


def oracle3(qpath, spath, apath):
    c = dq.connect(qpath)
    c.execute(f"ATTACH DATABASE '{spath}' AS s"); c.execute(f"ATTACH DATABASE '{apath}' AS a")
    q = lambda s: c.execute(s).fetchone()[0]
    # efeito aceito com token menor que um token já aceito antes para a mesma tarefa
    late = 0; best = {}
    for tid, tok, out in c.execute("SELECT task_id, token, outcome FROM s.attempts ORDER BY n"):
        if out in ("applied", "dup"):
            if tid in best and tok < best[tid]: late += 1
            best[tid] = max(best.get(tid, tok), tok)
    res = dict(
        done_without_effect=q("SELECT COUNT(*) FROM tasks t WHERE state='done' AND NOT EXISTS (SELECT 1 FROM s.effect e WHERE e.idem_key=t.idem_key)"),
        applied_twice=q("SELECT COUNT(*) FROM (SELECT idem_key FROM s.attempts WHERE outcome='applied' GROUP BY idem_key HAVING COUNT(*)>1)"),
        would_duplicate_without_idem=q("SELECT COALESCE(SUM(n-1),0) FROM (SELECT COUNT(*) n FROM s.attempts WHERE outcome IN ('applied','dup') GROUP BY idem_key)"),
        stale_effect_accepted_after_newer=late,
        stale_rejected_by_fence=q("SELECT COUNT(*) FROM s.attempts WHERE outcome='stale'"),
        cancelled_effect_not_compensated=q("SELECT COUNT(*) FROM tasks t JOIN s.effect e ON e.idem_key=t.idem_key WHERE t.state='cancelled' AND e.compensated=0"),
        ledger_compensated_sink_not=q("SELECT COUNT(*) FROM ledger l JOIN s.effect e ON e.idem_key=l.idem_key WHERE l.state='compensated' AND e.compensated=0"),
        done_effect_compensated=q("SELECT COUNT(*) FROM tasks t JOIN s.effect e ON e.idem_key=t.idem_key WHERE t.state='done' AND e.compensated=1"),
        done_with_two_results=q("SELECT COUNT(*) FROM (SELECT task_id FROM outbox WHERE kind='result' GROUP BY task_id HAVING COUNT(*)>1)"),
        ledger_intent_left=q("SELECT COUNT(*) FROM ledger WHERE state='intent'"),
        ledger_compensating_left=q("SELECT COUNT(*) FROM ledger WHERE state='compensating'"),
        outbox_undelivered=q("SELECT COUNT(*) FROM outbox WHERE delivered=0"),
        outbox_not_in_consumer=q("SELECT COUNT(*) FROM outbox o WHERE NOT EXISTS (SELECT 1 FROM a.acks k WHERE k.seq=o.seq)"),
        consumer_dup_deliveries=q("SELECT COUNT(*) - COUNT(DISTINCT seq) FROM a.seen"),
        integrity_queue=c.execute("PRAGMA integrity_check").fetchone()[0],
        integrity_sink=c.execute("PRAGMA s.integrity_check").fetchone()[0],
    )
    c.close()
    return res


VIOLATIONS = ("done_without_effect", "applied_twice", "stale_effect_accepted_after_newer", "cancelled_effect_not_compensated",
              "ledger_compensated_sink_not", "done_effect_compensated", "done_with_two_results", "ledger_intent_left",
              "ledger_compensating_left", "outbox_undelivered", "outbox_not_in_consumer")


def run(wd, seed, cfg):
    r = random.Random(seed)
    qpath, spath, apath = (os.path.join(wd, f"{n}_{cfg}_{seed}.db") for n in ("q", "sink", "acks"))
    for p in (qpath, spath, apath):
        for ext in ("", "-wal", "-shm"):
            if os.path.exists(p + ext): os.remove(p + ext)
    sport = free_port(); sinkp = start_sink(spath, sport, cfg)
    proxy = FaultProxy(sport, seed)
    issuer, ipub = dq.new_key()
    ts = dq.TrustStore(); ts.add_issuer_key("chatgpt-coord", "k1", ipub); ts.scope[("chatgpt-coord", "p")] = {"research"}
    c = dq.connect(qpath); q = dq3.Queue3(c, ts, "claude-duet")
    now = time.time()
    for i in range(N):
        body = dict(task_id=f"t{i}", project="p", issuer="chatgpt-coord", recipient="claude-duet", capabilities=["research"],
                    chain=["chatgpt-coord"], revision=1, issued_at=now, ttl_s=3600, idem_key=f"t{i}:1",
                    payload={"size": 1}, uncertainty=0.05, deadline=now + r.uniform(5, 60))
        raw = json.dumps(dq.sign_envelope(issuer, "k1", body)).encode()
        q.ingest(raw, time.time())
        if r.random() < 0.15: q.ingest(raw, time.time())
    t0 = time.time(); stop_at = t0 + RUN_S
    procs = {}; gen = [0]
    def spawn(k):
        gen[0] += 1
        p = mp.Process(target=worker, args=(qpath, f"w{k}" + ("-part" if k == 0 else ""), seed * 1000 + gen[0], stop_at, proxy.port))
        p.start(); procs[k] = p
    for k in range(WORKERS): spawn(k)
    rsink = dq3.RemoteSink(proxy.port, timeout=0.5)
    ev = dict(worker_exits=0, worker_kill9=0, sink_kill9=0, cancels=0, reconciles=0, sink_errors_in_reconcile=0)
    cancel_ids = r.sample(range(N), 16); next_sink_kill = t0 + r.uniform(2, 4)
    while time.time() < stop_at - 1:
        time.sleep(0.2)
        for k, p in list(procs.items()):
            if not p.is_alive(): ev["worker_exits"] += 1; spawn(k)
        if r.random() < 0.25:
            os.kill(procs[r.randrange(WORKERS)].pid, signal.SIGKILL); ev["worker_kill9"] += 1
        if time.time() > next_sink_kill:
            os.kill(sinkp.pid, signal.SIGKILL); sinkp.wait(); ev["sink_kill9"] += 1
            time.sleep(r.uniform(0.1, 0.6)); sinkp = start_sink(spath, sport, cfg)
            next_sink_kill = time.time() + r.uniform(2, 4)
        if cancel_ids and r.random() < 0.35:
            q.cancel(f"t{cancel_ids.pop()}", time.time()); ev["cancels"] += 1
        st = q.reconcile(rsink, time.time()); ev["reconciles"] += 1; ev["sink_errors_in_reconcile"] += st["sink_errors"]
    for p in procs.values():
        if p.is_alive(): os.kill(p.pid, signal.SIGKILL)
        p.join()
    while cancel_ids:
        q.cancel(f"t{cancel_ids.pop()}", time.time()); ev["cancels"] += 1
    # reinício da fila (fecha/reabre), finalização num executor limpo, mas AINDA pelo proxy com falhas
    c.close(); c = dq.connect(qpath); q = dq3.Queue3(c, ts, "claude-duet")
    time.sleep(LEASE + 0.05)
    fin = dict(rounds=0, outcomes={})
    for _ in range(400):
        q.reconcile(rsink, time.time()); fin["rounds"] += 1
        while True:
            o = q.execute_one(rsink, "finisher", time.time, LEASE)
            fin["outcomes"][o] = fin["outcomes"].get(o, 0) + 1
            if o in ("idle", "sink_down"): break
        left = c.execute("SELECT (SELECT COUNT(*) FROM tasks WHERE state IN ('ready','leased')) + "
                         "(SELECT COUNT(*) FROM ledger WHERE state IN ('intent','compensating'))").fetchone()[0]
        if left == 0: break
        time.sleep(LEASE + 0.05)
    ack = dq3.AckInbox(apath); lost = [0]
    def deliver(m):
        if r.random() < 0.3: lost[0] += 1; return False
        ack.receive(m)
        if r.random() < 0.1: lost[0] += 1; return False   # consumidor gravou, ACK de volta se perdeu
        return True
    drain_rounds = q.drain_until_empty(deliver)
    ack.c.close(); c.close()
    os.kill(sinkp.pid, signal.SIGKILL); sinkp.wait(); proxy.close()
    inv = oracle3(qpath, spath, apath)
    cq = dq.connect(qpath)
    states = dict(cq.execute("SELECT state, COUNT(*) FROM tasks GROUP BY state").fetchall()); cq.close()
    return dict(config=cfg, seed=seed, tasks=N, wall_s=round(time.time() - t0, 2), events=ev, proxy=proxy.stats,
                finisher=fin, outbox_drain_rounds=drain_rounds, ack_losses=lost[0], states=states, invariants=inv,
                violations=sum(inv[k] for k in VIOLATIONS) + (inv["integrity_queue"] != "ok") + (inv["integrity_sink"] != "ok"))


if __name__ == "__main__":
    wd, out, cfg = sys.argv[1], sys.argv[2], sys.argv[3]
    seeds = [int(x) for x in sys.argv[4].split(",")]
    os.makedirs(wd, exist_ok=True)
    rows = []
    for s in seeds:
        row = run(wd, s, cfg); rows.append(row); print(json.dumps(row), flush=True)
        json.dump(rows, open(out, "w"), indent=1)
