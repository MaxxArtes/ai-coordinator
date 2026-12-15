"""DISTRIBUTIO 001 · P1 — medição física de reivindicação em SQLite local.

Processos reais disputam tarefas num arquivo SQLite (WAL). Mede duplicatas,
latência de reivindicação, vazão, CPU e memória. Inclui:
  - modo 'atomic': UPDATE ... RETURNING dentro de BEGIN IMMEDIATE, com lease e token;
  - modo 'naive' (controle negativo): SELECT e depois UPDATE sem transação;
  - teste de crash: kill -9 num processo, lease expira, outro reivindica, e o
    processo antigo tenta concluir com token velho (deve ser rejeitado).
Uso: python3 -I p1_sqlite_claims.py WORKDIR OUT.json
"""
from __future__ import annotations

import json
import multiprocessing as mp
import os
import resource
import signal
import sqlite3
import sys
import time

N_TASKS = 4000
N_PROCS = 8


def init(db):
    if os.path.exists(db):
        os.remove(db)
    c = sqlite3.connect(db)
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("create table q(id integer primary key, state text, holder int, token int, lease_until real)")
    c.execute("create table effects(task int, holder int, token int)")
    c.executemany("insert into q values(?, 'READY', null, 0, 0)", [(i,) for i in range(N_TASKS)])
    c.commit()
    c.close()


def worker(db, mode, wid, out_q):
    c = sqlite3.connect(db, timeout=30, isolation_level=None)
    lat = []
    n = 0
    while True:
        t0 = time.perf_counter()
        if mode == "atomic":
            c.execute("BEGIN IMMEDIATE")
            row = c.execute(
                "update q set state='CLAIMED', holder=?, token=token+1, lease_until=? "
                "where id=(select id from q where state='READY' or (state='CLAIMED' and lease_until<?) order by id limit 1) "
                "returning id, token", (wid, time.time() + 5, time.time())).fetchone()
            c.execute("COMMIT")
        else:
            row = c.execute("select id, token from q where state='READY' order by id limit 1").fetchone()
            if row:
                time.sleep(0)  # janela de corrida
                c.execute("update q set state='CLAIMED', holder=?, token=token+1 where id=?", (wid, row[0]))
                row = (row[0], row[1] + 1)
        lat.append(time.perf_counter() - t0)
        if not row:
            break
        tid, tok = row
        # efeito externo + conclusão com fencing
        c.execute("BEGIN IMMEDIATE")
        ok = c.execute("update q set state='DONE' where id=? and token=? and state='CLAIMED'", (tid, tok)).rowcount
        if ok or mode == "naive":
            c.execute("insert into effects values(?,?,?)", (tid, wid, tok))
        c.execute("COMMIT")
        n += 1
    ru = resource.getrusage(resource.RUSAGE_SELF)
    out_q.put(dict(wid=wid, n=n, lat=lat, cpu=ru.ru_utime + ru.ru_stime, maxrss_kb=ru.ru_maxrss))


def pct(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(p * len(xs)))] if xs else None


def run_mode(workdir, mode):
    db = os.path.join(workdir, f"q_{mode}.db")
    init(db)
    q = mp.Queue()
    t0 = time.perf_counter()
    ps = [mp.Process(target=worker, args=(db, mode, i, q)) for i in range(N_PROCS)]
    for p in ps:
        p.start()
    res = [q.get() for _ in ps]
    for p in ps:
        p.join()
    wall = time.perf_counter() - t0
    c = sqlite3.connect(db)
    eff = c.execute("select count(*), count(distinct task) from effects").fetchone()
    done = c.execute("select count(*) from q where state='DONE'").fetchone()[0]
    lat = [x for r in res for x in r["lat"]]
    return dict(mode=mode, procs=N_PROCS, tasks=N_TASKS, wall_s=round(wall, 3),
                tasks_per_s=round(N_TASKS / wall, 1), effects=eff[0], distinct_effects=eff[1],
                duplicate_effects=eff[0] - eff[1], done=done,
                claim_p50_ms=round(pct(lat, .5) * 1e3, 3), claim_p95_ms=round(pct(lat, .95) * 1e3, 3),
                claim_p99_ms=round(pct(lat, .99) * 1e3, 3),
                cpu_s_total=round(sum(r["cpu"] for r in res), 3),
                maxrss_kb_max=max(r["maxrss_kb"] for r in res),
                per_worker=[r["n"] for r in res])


def crash_test(workdir):
    db = os.path.join(workdir, "q_crash.db")
    if os.path.exists(db):
        os.remove(db)
    c = sqlite3.connect(db, isolation_level=None)
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("create table q(id integer primary key, state text, holder int, token int, lease_until real)")
    c.execute("insert into q values(1,'READY',null,0,0)")

    def claim(conn, wid, lease):
        conn.execute("BEGIN IMMEDIATE")
        r = conn.execute("update q set state='CLAIMED', holder=?, token=token+1, lease_until=? where id=1 and "
                         "(state='READY' or (state='CLAIMED' and lease_until<?)) returning token",
                         (wid, time.time() + lease, time.time())).fetchone()
        conn.execute("COMMIT")
        return r[0] if r else None

    def child(db_):
        cc = sqlite3.connect(db_, isolation_level=None)
        claim(cc, 100, 1.0)
        time.sleep(60)

    p = mp.Process(target=child, args=(db,))
    p.start()
    time.sleep(0.5)
    os.kill(p.pid, signal.SIGKILL)
    p.join()
    before = claim(c, 200, 5)  # lease ainda válida: deve falhar
    time.sleep(1.2)
    new_tok = claim(c, 200, 5)  # lease expirada: reivindica com token 2
    stale = c.execute("update q set state='DONE' where id=1 and token=1").rowcount  # trabalhador antigo
    fresh = c.execute("update q set state='DONE' where id=1 and token=?", (new_tok,)).rowcount
    integrity = c.execute("pragma integrity_check").fetchone()[0]
    return dict(claim_while_lease_valid=before, reclaimed_token=new_tok, stale_completion_rows=stale,
                fresh_completion_rows=fresh, integrity=integrity)


def main():
    workdir, out = sys.argv[1], sys.argv[2]
    os.makedirs(workdir, exist_ok=True)
    res = dict(sqlite_version=sqlite3.sqlite_version, python=sys.version.split()[0], cpus=os.cpu_count(),
               runs=[run_mode(workdir, m) for m in ("atomic", "atomic", "atomic", "naive", "naive", "naive")],
               crash=crash_test(workdir))
    json.dump(res, open(out, "w"), indent=1)
    for r in res["runs"]:
        print({k: v for k, v in r.items() if k != "per_worker"})
    print(res["crash"])


if __name__ == "__main__":
    main()
