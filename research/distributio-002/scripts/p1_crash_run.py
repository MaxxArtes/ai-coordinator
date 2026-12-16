"""DISTRIBUTIO 002 · P1 — medição física: protótipo integrado sob crash real.

N tarefas assinadas chegam por um transporte que perde 10%, duplica 15% e reordena; trabalhadores em
processos separados morrem com os._exit em 4 pontos (antes da intenção, entre intenção e efeito,
entre efeito e conclusão, depois da conclusão) e o pai ainda dá kill -9 em trabalhadores aleatórios;
um trabalhador "particionado" para além do lease e volta. Cancelamentos chegam no meio. Ao fim,
reconciliação e o oráculo de invariantes. Nenhum efeito externo real: o destino é uma tabela.
Uso: python3 -I p1_crash_run.py WORKDIR OUT.json
"""
import json, os, random, signal, sys, time, multiprocessing as mp
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "proto"))
import dq

N, WORKERS, LEASE = 600, 6, 0.6
CRASH = {"before_intent": 0.02, "after_intent": 0.03, "after_effect": 0.04, "after_complete": 0.02}


def worker(path, wid, seed, stop_at):
    r = random.Random(seed)
    c = dq.connect(path); q = dq.Queue(c, dq.TrustStore(), "claude-duet"); sink = dq.Sink(c)
    stale = 0
    while time.time() < stop_at:
        got = q.claim(wid, time.time(), LEASE)
        if not got:
            time.sleep(0.01); continue
        tid, tok, idem = got
        if r.random() < CRASH["before_intent"]: os._exit(3)
        q.record_intent(tid, tok, idem, time.time())
        if r.random() < CRASH["after_intent"]: os._exit(3)
        if wid.endswith("-part") and r.random() < 0.15:
            time.sleep(LEASE * 2.5)          # partição: some além do lease e volta
        time.sleep(r.uniform(0.0, 0.01))     # "trabalho"
        sink.apply(idem, tid, tok, time.time())   # efeito idempotente (pode ser de token velho)
        if r.random() < CRASH["after_effect"]: os._exit(3)
        if not q.complete(tid, tok, idem, time.time()):
            stale += 1
        if r.random() < CRASH["after_complete"]: os._exit(3)
    c.close()


def run(workdir, seed):
    r = random.Random(seed)
    path = os.path.join(workdir, f"q{seed}.db")
    for ext in ("", "-wal", "-shm"):
        if os.path.exists(path + ext): os.remove(path + ext)
    issuer, ipub = dq.new_key()
    ts = dq.TrustStore(); ts.add_issuer_key("chatgpt-coord", "k1", ipub); ts.scope[("chatgpt-coord", "p")] = {"research"}
    c = dq.connect(path); q = dq.Queue(c, ts, "claude-duet"); sink = dq.Sink(c)
    now = time.time()
    raws = []
    for i in range(N):
        body = dict(task_id=f"t{i}", project="p", issuer="chatgpt-coord", recipient="claude-duet",
                    capabilities=["research"], chain=["chatgpt-coord"], revision=1, issued_at=now, ttl_s=3600,
                    idem_key=f"t{i}:1", payload={"size": 1}, uncertainty=0.05, deadline=now + r.uniform(5, 60))
        raws.append(json.dumps(dq.sign_envelope(issuer, "k1", body)).encode())
    # transporte não confiável: perde, duplica, reordena; o emissor reenvia o que não teve ACK
    pending = set(range(N)); deliveries = dups = losses = rounds = 0
    while pending:
        rounds += 1
        batch = []
        for i in pending:
            if r.random() < 0.10: losses += 1; continue
            batch.append(i)
            if r.random() < 0.15: batch.append(i); dups += 1
        r.shuffle(batch)
        for i in batch:
            q.ingest(raws[i], time.time()); deliveries += 1
        acked = {int(t[1:]) for (t,) in c.execute("SELECT task_id FROM inbox WHERE decision='ACCEPT'")}
        pending -= acked
    t0 = time.time(); stop_at = t0 + 25
    procs = {}
    def spawn(k):
        wid = f"w{k}" + ("-part" if k == 0 else "")
        p = mp.Process(target=worker, args=(path, wid, seed * 100 + k + len(procs) * 1000, stop_at)); p.start(); procs[k] = p
    for k in range(WORKERS): spawn(k)
    kills = exits = cancels = recs = 0
    cancel_ids = r.sample(range(N), 12)
    while time.time() < stop_at - 1:
        time.sleep(0.2)
        for k, p in list(procs.items()):
            if not p.is_alive():
                exits += 1; spawn(k)
        if r.random() < 0.25:
            k = r.randrange(WORKERS); os.kill(procs[k].pid, signal.SIGKILL); kills += 1
        if cancel_ids and r.random() < 0.3:
            q.cancel(f"t{cancel_ids.pop()}", time.time()); cancels += 1
        q.reconcile(sink, time.time()); recs += 1
        left = c.execute("SELECT COUNT(*) FROM tasks WHERE state IN ('ready','leased')").fetchone()[0]
        if left == 0 and not cancel_ids: break
    for p in procs.values():
        if p.is_alive(): os.kill(p.pid, signal.SIGKILL)
        p.join()
    # reinício: fecha e reabre o banco, reconcilia e termina o resto num executor limpo
    c.close(); c = dq.connect(path); q = dq.Queue(c, ts, "claude-duet"); sink = dq.Sink(c)
    time.sleep(LEASE + 0.05); q.reconcile(sink, time.time())
    while True:
        got = q.claim("finisher", time.time(), LEASE)
        if not got: break
        tid, tok, idem = got
        q.record_intent(tid, tok, idem, time.time()); sink.apply(idem, tid, tok, time.time()); q.complete(tid, tok, idem, time.time())
    q.reconcile(sink, time.time())
    acks = []
    lost_acks = 0
    for _ in range(5):   # ACKs pela outbox com 30% de perda; consumidor deduplica por seq
        def deliver(m):
            nonlocal lost_acks
            if r.random() < 0.3: lost_acks += 1; return False
            acks.append(m["seq"]); return True
        q.drain_outbox(deliver)
    inv = dq.oracle(c)
    states = dict(c.execute("SELECT state, COUNT(*) FROM tasks GROUP BY state").fetchall())
    att = c.execute("SELECT SUM(attempts), MAX(attempts) FROM tasks").fetchone()
    stale = c.execute("SELECT COUNT(*) FROM sink_attempts sa JOIN tasks t ON t.idem_key=sa.idem_key WHERE sa.token<t.token").fetchone()[0]
    return dict(seed=seed, tasks=N, transport_deliveries=deliveries, transport_dups=dups, transport_losses=losses,
                resend_rounds=rounds, worker_exits=exits, kill9=kills, cancels=cancels, reconciles=recs,
                states=states, attempts_total=att[0], attempts_max=att[1], stale_token_effect_attempts=stale,
                lost_acks=lost_acks, acks_unique=len(set(acks)), acks_total=len(acks),
                undelivered_outbox=c.execute("SELECT COUNT(*) FROM outbox WHERE delivered=0").fetchone()[0],
                wall_s=round(time.time() - t0, 2), invariants=inv)


if __name__ == "__main__":
    wd, out = sys.argv[1], sys.argv[2]
    os.makedirs(wd, exist_ok=True)
    rows = [run(wd, s) for s in (1, 2, 3)]
    json.dump(rows, open(out, "w"), indent=1)
    for x in rows: print(json.dumps(x))
