"""CORRECTIO MCP: concurrent first calls must share one bridge runtime (no self-fencing).
Uses labs/mcp_stub as a stand-in for the optional `mcp` package (tool registration only)."""
import os
import sys
import tempfile
import threading
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "labs" / "mcp_stub"))

from ai_coordinator import bridge, mcp_server  # noqa: E402
from ai_coordinator.api import Coordinator  # noqa: E402


def _executor():
    pid = os.getpid()
    return {"kind": "claude_code", "pid": pid, "create_time_ns": bridge.creation_time_ns(pid),
            "name": "python", "chain": ["python"], "verified": True}


def test_concurrent_first_calls_do_not_fence_each_other():
    orig = bridge.runtime_from_env

    def rfe(store):
        rt = orig(store)
        rt._observe = _executor
        return rt

    for _ in range(3):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = Path(tmp); proj = base / "p"; proj.mkdir(); (proj / "a.py").write_text("x = 1\n")
            data = base / "data"
            env = {bridge.FEATURE_FLAG: "1", "AI_COORDINATOR_HOME": str(data)}
            with patch.dict(os.environ, env):
                c = Coordinator(data); t = c.store.new(str(proj), "race")
                sid = bridge.open_session(c.store, task_id=t["id"], revision=t["revision"], purpose="race",
                                          executor_kind="claude_code", ttl_seconds=600, max_calls=100)["session_id"]
                c.close()
            errors = []
            with patch.dict(os.environ, {**env, bridge.SESSION_ENV: sid}), patch.object(bridge, "runtime_from_env", rfe):
                fn = mcp_server.create_server().tools["workspace_read_lines"]
                barrier = threading.Barrier(8)

                def go():
                    barrier.wait()
                    try:
                        fn(path="a.py", start_line=1, end_line=1)
                    except Exception as error:  # noqa: BLE001
                        errors.append(str(error)[:80])

                threads = [threading.Thread(target=go) for _ in range(8)]
                [x.start() for x in threads]
                [x.join() for x in threads]
            assert errors == []
