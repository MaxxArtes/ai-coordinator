"""E3: quota under concurrency, kill -9 of the service, restart with a new epoch, memory growth (physical)."""
import json, os, signal, socket, subprocess, sys, tempfile, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
HERE = Path(__file__).resolve().parents[1]
PY = sys.executable


def start(tmp, quota):
    sock = os.path.join(tmp, "h.sock")
    p = subprocess.Popen([PY, "-I", str(HERE / "proto/hookd.py"), "--sock", sock, "--log", os.path.join(tmp, "d.jsonl"),
                          "--quota-db", os.path.join(tmp, "q.db"), "--quota", str(quota),
                          "--epoch-file", os.path.join(tmp, "epoch")], stdout=subprocess.PIPE, text=True)
    p.stdout.readline()
    return p, sock


def stats(sock):
    s = socket.socket(socket.AF_UNIX); s.connect(sock); s.sendall(b'{"stats":1}\n')
    return json.loads(s.makefile().readline())


def call(cbin, sock, tool="Edit"):
    r = subprocess.run([cbin, sock, "cooperative"], input=json.dumps({"tool_name": tool}).encode(), capture_output=True)
    if r.returncode == 2:
        return "blocked"
    return "denied" if b'"deny"' in r.stdout else "allowed"


def main(outdir):
    res = {}
    with tempfile.TemporaryDirectory() as tmp:
        cbin = os.path.join(tmp, "hook_client")
        subprocess.run(["gcc", "-O2", "-o", cbin, str(HERE / "proto/hook_client.c")], check=True)
        # 0) quota without failures: 6 parallel clients x 100 calls, quota 300
        d0, sock0 = start(tmp, 300)
        with ThreadPoolExecutor(6) as ex:
            outs0 = [o for chunk in ex.map(lambda n: [call(cbin, sock0) for _ in range(n)], [100] * 6) for o in chunk]
        d0.terminate(); d0.wait()
        res["quota_no_failure"] = {o: outs0.count(o) for o in ("allowed", "denied", "blocked")}
        for f in ("q.db", "q.db-wal", "q.db-shm", "epoch"):
            if os.path.exists(os.path.join(tmp, f)): os.remove(os.path.join(tmp, f))
        # 1) quota: 6 parallel clients x 100 calls, quota 300, kill -9 the service halfway, restart
        quota, outcomes, lock = 300, [], threading.Lock()
        d, sock = start(tmp, quota)
        epochs = [stats(sock)]
        stop_at = threading.Event()

        def worker(n):
            for i in range(n):
                o = call(cbin, sock)
                with lock: outcomes.append((time.time(), o))

        def killer():
            time.sleep(0.25); os.kill(d.pid, signal.SIGKILL); d.wait()
            with lock: outcomes.append((time.time(), "KILL"))
            time.sleep(0.2)
            nd, _ = start(tmp, quota)
            with lock: outcomes.append((time.time(), "RESTART"))
            holder.append(nd)
        holder = []
        with ThreadPoolExecutor(7) as ex:
            ex.submit(killer)
            list(ex.map(worker, [100] * 6))
        nd = holder[0]
        epochs.append(stats(sock))
        allowed = sum(1 for _, o in outcomes if o == "allowed")
        import sqlite3
        used = sqlite3.connect(os.path.join(tmp, "q.db")).execute("SELECT used FROM quota").fetchone()[0]
        res["quota_kill"] = {"calls": 600, "quota": quota, "allowed": allowed,
                             "denied_quota": sum(1 for _, o in outcomes if o == "denied"),
                             "blocked_fail_closed": sum(1 for _, o in outcomes if o == "blocked"),
                             "db_used": used, "epoch_before": epochs[0]["served"] >= 0 and 1, "epoch_after": int(open(os.path.join(tmp, "epoch")).read())}
        # 2) memory growth over 5000 calls on the restarted service (allowed path: cooperative Read observed)
        rss = [stats(sock)["rss_kb"]]
        for k in range(5):
            for _ in range(1000):
                call(cbin, sock, "Read")
            rss.append(stats(sock)["rss_kb"])
        res["rss_kb_every_1000"] = rss
        res["threads_after"] = stats(sock)["threads"]
        nd.terminate(); nd.wait()
        # 3) service down: every call must block (exit 2)
        res["service_down"] = {k: sum(1 for _ in range(50) if call(cbin, sock) == k) for k in ("blocked", "allowed", "denied")}
    Path(outdir, "e3_robust.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
