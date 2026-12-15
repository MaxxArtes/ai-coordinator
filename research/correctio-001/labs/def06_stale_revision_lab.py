"""DEF-06 probe: does a bridge session opened at task revision N keep operating after the
task advances to N+1 (stale binding)? Also probes resource-ledger intent at old revision."""
import json, os, sys, tempfile
from pathlib import Path
from unittest.mock import patch
import ai_coordinator
from ai_coordinator import bridge
from ai_coordinator.storage import Store

def self_executor():
    pid = os.getpid()
    return {"kind": "claude_code", "pid": pid, "create_time_ns": bridge.creation_time_ns(pid),
            "name": "python", "chain": ["python"], "verified": True}

out = {"ai_coordinator_file": ai_coordinator.__file__}
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp, patch.dict(os.environ, {bridge.FEATURE_FLAG: "1"}):
    base = Path(tmp); proj = base / "p"; proj.mkdir(); (proj / "mod.py").write_text("x = 1\n")
    store = Store(root=base / "c", supervisor_key="synthetic-correctio-key-0123456789")
    task = store.new(str(proj), "def06")
    sess = bridge.open_session(store, task_id=task["id"], revision=task["revision"], purpose="lab",
                               executor_kind="claude_code", ttl_seconds=600, max_calls=10)
    rt = bridge.BridgeRuntime(store, sess["session_id"], role="mcp", observe=self_executor)
    p = {"path": "mod.py", "start_line": 1, "end_line": 1}
    out["call_at_open_revision"] = rt.call("workspace_read_lines", p)["status"]
    upd = store.checkpoint(task["id"], task["revision"], {"summary": "advance"})
    out["task_revision_now"] = upd["revision"]; out["session_revision"] = task["revision"]
    try:
        out["call_after_task_advanced"] = rt.call("workspace_read_lines", p)["status"]
    except Exception as e:  # noqa: BLE001
        out["call_after_task_advanced"] = f"{type(e).__name__}: {getattr(e, 'code', '')} {str(e)[:80]}"
    try:
        rt2 = bridge.BridgeRuntime(store, sess["session_id"], role="mcp", observe=self_executor)
        out["fresh_attach_after_advance"] = rt2.call("workspace_read_lines", p)["status"]
    except Exception as e:  # noqa: BLE001
        out["fresh_attach_after_advance"] = f"{type(e).__name__}: {getattr(e, 'code', '')} {str(e)[:80]}"
    try:
        bridge.open_session(store, task_id=task["id"], revision=task["revision"], purpose="lab2",
                            executor_kind="claude_code", ttl_seconds=600, max_calls=10)
        out["open_session_with_stale_revision"] = "accepted"
    except Exception as e:  # noqa: BLE001
        out["open_session_with_stale_revision"] = f"rejected {type(e).__name__}: {str(e)[:80]}"
print(json.dumps(out, indent=1))
