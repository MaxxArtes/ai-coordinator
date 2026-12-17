"""DUET-042b: the same swap race through the real ToolBroker.execute path
(token, policy, audit), with sandbox_root = a worker-writable directory and the
swap target = the coordinator's own store directory. Usage: TREE OUT.json [calls]"""
import json, os, sys, tempfile, threading, time
from pathlib import Path
tree, out = sys.argv[1], sys.argv[2]
calls = int(sys.argv[3]) if len(sys.argv) > 3 else 1000
sys.path.insert(0, os.path.join(tree, "src"))
from ai_coordinator.storage import Store
base = Path(tempfile.mkdtemp(prefix="s42b_"))
coord = base / "coord"; proj = base / "proj"; sbox = base / "sbox"
for d in (coord, proj, sbox): d.mkdir()
store = Store(root=coord, supervisor_key="s42b_supervisor_key_0123456789")
(coord / "canary.txt").write_text("COORD-CANARY")
coord_files = sorted(p.name for p in coord.iterdir())
(sbox / "w").mkdir(); (sbox / "w" / "canary.txt").write_text("WORKER")
broker = store.tool_broker
def token():
    return broker.token_manager.issue_token(task_id="t", run_id="r", worker_pid=os.getpid(),
        project_root=proj, allowed_tools=["workspace_read_file"], max_calls=10_000, ttl_seconds=600)
tok = token()
stop = threading.Event()
def flipper():
    real, hold = sbox / "w", sbox / "w_hold"
    while not stop.is_set():
        try:
            os.rename(real, hold); os.symlink(coord, real); os.unlink(real); os.rename(hold, real)
        except OSError:
            pass
t = threading.Thread(target=flipper); t.start()
counts = {"worker": 0, "coord_leak": 0, "denied": 0, "error": {}}
t0 = time.time()
for i in range(calls):
    try:
        r = broker.execute(tok, "workspace_read_file", {"path": "w/canary.txt"}, caller_pid=os.getpid(), sandbox_root=sbox)
        body = json.dumps(r)
        if "COORD-CANARY" in body: counts["coord_leak"] += 1
        elif "WORKER" in body: counts["worker"] += 1
        else: counts["error"]["unexpected"] = counts["error"].get("unexpected", 0) + 1
    except Exception as e:
        n = type(e).__name__; counts["error"][n] = counts["error"].get(n, 0) + 1
stop.set(); t.join()
counts["seconds"] = round(time.time() - t0, 2)
# how did the audit log record the leaking calls?
rows = store.db.execute("SELECT decision, COUNT(*) FROM tool_broker_audit GROUP BY decision").fetchall() if hasattr(store, "db") else []
counts["audit"] = [list(r) for r in rows]
counts["coord_dir_files"] = coord_files
Path(out).write_text(json.dumps(counts, indent=1))
print(json.dumps(counts, indent=1))
