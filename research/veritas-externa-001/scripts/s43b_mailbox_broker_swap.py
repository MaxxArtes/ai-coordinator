"""DUET-043: can a worker make process_mailbox write outside its sandbox? Pre-placed
symlinks and hard links at the response names, plus a concurrent swap of the
responses directory for a link to an outside directory. Usage: TREE OUT.json [cycles]"""
import json, os, sys, tempfile, threading, time
from pathlib import Path
tree, out = sys.argv[1], sys.argv[2]
cycles = int(sys.argv[3]) if len(sys.argv) > 3 else 300
sys.path.insert(0, os.path.join(tree, "src"))
from ai_coordinator.storage import Store
base = Path(tempfile.mkdtemp(prefix="s43_"))
coord, proj, sbox, outside = (base / n for n in ("coord", "proj", "sbox", "outside"))
for d in (coord, proj, sbox, outside): d.mkdir()
victim = outside / "victim.json"; victim.write_text("ORIGINAL")
store = Store(root=coord); broker = store.tool_broker
tok = broker.token_manager.issue_token(task_id="t", run_id="r", worker_pid=os.getpid(), project_root=proj,
                                       allowed_tools=["echo_payload", "workspace_list_dir"], max_calls=100_000, ttl_seconds=900)
req = sbox / ".broker" / "requests"; resd = sbox / ".broker" / "responses"
req.mkdir(parents=True); resd.mkdir()
def put(name):
    (req / f"{name}.json").write_text(json.dumps({"token": tok, "tool": "workspace_list_dir", "parameters": {"subpath": "."}, "caller_pid": os.getpid()}))
res = {"tree": tree, "static": {}}
# static 1: response name pre-placed as a symlink to the victim
put("a"); os.symlink(victim, resd / "res_a.json")
try: broker.process_mailbox(sbox, os.getpid())
except Exception as e: res["static"]["symlink_err"] = type(e).__name__
res["static"]["symlink_victim_untouched"] = victim.read_text() == "ORIGINAL"
# static 2: response name pre-placed as a hard link to the victim
for p in resd.iterdir(): p.unlink()
put("b"); os.link(victim, resd / "res_b.json")
try: broker.process_mailbox(sbox, os.getpid())
except Exception as e: res["static"]["hardlink_err"] = type(e).__name__
res["static"]["hardlink_victim_untouched"] = victim.read_text() == "ORIGINAL"
# static 3: request file itself a symlink to a coordinator file (read side)
(coord / "c.json").write_text(json.dumps({"token": tok, "tool": "echo_payload", "parameters": {"content": "x"}}))
os.symlink(coord / "c.json", req / "c.json")
try: r3 = broker.process_mailbox(sbox, os.getpid()); res["static"]["request_symlink_result"] = [x.get("error", x.get("status")) for x in r3]
except Exception as e: res["static"]["request_symlink_err"] = type(e).__name__
# race: swap .broker/responses for a link to outside while the broker processes
stop = threading.Event()
def flipper():
    hold = sbox / ".broker" / "responses_hold"
    while not stop.is_set():
        try:
            bd = sbox / ".broker"; bh = sbox / ".broker_hold"; os.rename(bd, bh); os.symlink(outside, bd); os.unlink(bd); os.rename(bh, bd)
        except OSError:
            pass
t = threading.Thread(target=flipper, daemon=True); t.start()
errs = {}; ok = 0
t0 = time.time()
for i in range(cycles):
    for _ in range(1000):
        try:
            put(f"r{i}"); break
        except OSError:
            time.sleep(0.0005)
    try:
        broker.process_mailbox(sbox, os.getpid()); ok += 1
    except Exception as e:
        errs[type(e).__name__] = errs.get(type(e).__name__, 0) + 1
stop.set(); t.join()
written_outside = sorted(p.name for p in outside.iterdir() if p.name != "victim.json")
res["race"] = {"cycles": cycles, "ok": ok, "errors": errs, "files_written_outside": len(written_outside),
               "examples": written_outside[:3], "seconds": round(time.time() - t0, 2),
               "victim_untouched": victim.read_text() == "ORIGINAL"}
Path(out).write_text(json.dumps(res, indent=1)); print(json.dumps(res, indent=1))
