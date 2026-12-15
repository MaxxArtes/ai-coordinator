"""MCP hardening lab (alpha.2). Uses a stub `mcp` package (labs/mcp_stub) so the real
ai_coordinator.mcp_server closures can be called; synthetic data dir and keys only.

Probes: lazy-runtime race on first concurrent calls, session expiry, revocation racing calls,
client isolation (two sessions), shutdown (is the Coordinator closed?)."""
import json, os, sys, tempfile, threading, time, collections
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parent / "mcp_stub"))
import ai_coordinator
from ai_coordinator import bridge, mcp_server
from ai_coordinator.api import Coordinator
from ai_coordinator.storage import Store

def self_executor(*_a, **_k):
    pid = os.getpid()
    return {"kind": "claude_code", "pid": pid, "create_time_ns": bridge.creation_time_ns(pid),
            "name": "python", "chain": ["python"], "verified": True}

def env_for(data, session_id):
    return {bridge.FEATURE_FLAG: "1", bridge.SESSION_ENV: session_id, "AI_COORDINATOR_HOME": str(data)}

def mk(tmp, ttl=600, max_calls=500):
    base = Path(tmp); proj = base / "proj"; proj.mkdir(exist_ok=True); (proj / "a.py").write_text("x = 1\n")
    data = base / "data"
    with patch.dict(os.environ, {bridge.FEATURE_FLAG: "1", "AI_COORDINATOR_HOME": str(data)}):
        c = Coordinator(data); t = c.store.new(str(proj), "mcp lab")
        s = bridge.open_session(c.store, task_id=t["id"], revision=t["revision"], purpose="lab",
                                executor_kind="claude_code", ttl_seconds=ttl, max_calls=max_calls)
        c.close()
    return data, proj, s["session_id"]

out = {"ai_coordinator_file": ai_coordinator.__file__}
_orig_rfe = bridge.runtime_from_env
def _rfe(store):
    rt = _orig_rfe(store); rt._observe = self_executor; return rt
with patch.object(bridge, "runtime_from_env", _rfe):
    # 1. lazy runtime race
    races = []
    for rep in range(5):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            data, proj, sid = mk(tmp)
            with patch.dict(os.environ, env_for(data, sid)):
                srv = mcp_server.create_server(); fn = srv.tools["workspace_read_lines"]
                errs = collections.Counter(); barrier = threading.Barrier(8)
                def go():
                    barrier.wait()
                    try: fn(path="a.py", start_line=1, end_line=1)
                    except Exception as e: errs[str(e)[:70]] += 1  # noqa: BLE001
                th = [threading.Thread(target=go) for _ in range(8)]; [x.start() for x in th]; [x.join() for x in th]
                store = Store(data); epoch = store.db.execute("SELECT epoch FROM bridge_sessions WHERE session_id=?", (sid,)).fetchone()[0]; store.db.close()
                races.append({"errors": dict(errs), "final_epoch": epoch})
    out["lazy_runtime_race_8_threads"] = races
    # 2. expiry
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        data, proj, sid = mk(tmp, ttl=1)
        with patch.dict(os.environ, env_for(data, sid)):
            srv = mcp_server.create_server(); fn = srv.tools["workspace_read_lines"]
            first = fn(path="a.py", start_line=1, end_line=1)["status"]; time.sleep(1.5)
            try: after = fn(path="a.py", start_line=1, end_line=1)["status"]
            except Exception as e: after = str(e)[:90]  # noqa: BLE001
        out["expiry"] = {"before": first, "after_ttl": after}
    # 3. revocation racing calls
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        data, proj, sid = mk(tmp, max_calls=2000)
        with patch.dict(os.environ, env_for(data, sid)):
            srv = mcp_server.create_server(); fn = srv.tools["workspace_read_lines"]; fn(path="a.py", start_line=1, end_line=1)
            res = collections.Counter(); stop = threading.Event(); revoked_at = {}
            def caller():
                while not stop.is_set():
                    try: fn(path="a.py", start_line=1, end_line=1); res["ok_after" if revoked_at else "ok_before"] += 1
                    except Exception as e: res[("denied:" + str(e)[:40]) if revoked_at else "err_before"] += 1  # noqa: BLE001
            th = [threading.Thread(target=caller) for _ in range(4)]; [x.start() for x in th]; time.sleep(0.3)
            rs = Store(data); bridge.revoke_session(rs, sid); revoked_at["t"] = time.time()
            n_ok = res["ok_after"]; time.sleep(0.3); stop.set(); [x.join() for x in th]
            late = rs.db.execute("SELECT COUNT(*) FROM bridge_operations WHERE session_id=? AND created_at > ?", (sid, revoked_at["t"])).fetchone()[0]
            rs.db.close()
        out["revocation_race"] = {"results": dict(res), "operations_recorded_after_revoke": late}
    # 4. client isolation: client A's server cannot use client B's session id
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        data, proj, sid_a = mk(tmp)
        with patch.dict(os.environ, {bridge.FEATURE_FLAG: "1", "AI_COORDINATOR_HOME": str(data)}):
            c = Coordinator(data); t2 = c.store.new(str(proj), "other client")
            sid_b = bridge.open_session(c.store, task_id=t2["id"], revision=t2["revision"], purpose="b",
                                        executor_kind="claude_code", ttl_seconds=600, max_calls=50)["session_id"]; c.close()
        with patch.dict(os.environ, env_for(data, sid_a)):
            fa = mcp_server.create_server().tools["workspace_read_lines"]; fa(path="a.py", start_line=1, end_line=1)
        with patch.dict(os.environ, env_for(data, sid_b)):
            fb = mcp_server.create_server().tools["workspace_read_lines"]; fb(path="a.py", start_line=1, end_line=1)
        try: fa(path="a.py", start_line=1, end_line=1); a_after = "ok"
        except Exception as e: a_after = str(e)[:80]  # noqa: BLE001
        out["two_clients_two_sessions"] = {"client_a_after_b_started": a_after}
        # same session in two server processes -> second fences first
        with patch.dict(os.environ, env_for(data, sid_a)):
            fa2 = mcp_server.create_server().tools["workspace_read_lines"]; fa2(path="a.py", start_line=1, end_line=1)
        try: fa(path="a.py", start_line=1, end_line=1); fenced = "not fenced"
        except Exception as e: fenced = str(e)[:80]  # noqa: BLE001
        out["same_session_second_server"] = {"first_server_after_second_attached": fenced}
    # 5. shutdown: the server holds an open Coordinator forever
    import gc
    opened = [o for o in gc.get_objects() if isinstance(o, Coordinator)]
    out["coordinators_alive_after_tests"] = len(opened)
    out["server_has_shutdown_hook"] = any(hasattr(mcp_server, n) for n in ("shutdown", "close", "_close_runtime"))
print(json.dumps(out, indent=1))
