"""Directed tests for efficiency-002 prototypes (no network, no model)."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REPO = ROOT.parents[1]
sys.path[:0] = [str(REPO / "src"), str(ROOT / "prototypes"), str(ROOT / "experiments")]
ENV = dict(os.environ, PYTHONPATH=f"{REPO / 'src'}:{ROOT / 'prototypes'}")
HOOK = ROOT / "prototypes" / "eff002" / "hook.py"

from eff002.core import Gateway  # noqa: E402
from ai_coordinator.tool_broker import ToolAccessDeniedError  # noqa: E402
import fixture  # noqa: E402


def hook(event, env, timeout=10):
    t = time.perf_counter()
    p = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(event), capture_output=True,
                       text=True, env=env, timeout=timeout)
    return (json.loads(p.stdout) if p.stdout.strip() else None), p.returncode, time.perf_counter() - t


def pre(tool, tin, use_id="tu1"):
    return {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": tin, "tool_use_id": use_id}


class Daemon:
    def __init__(self, ws):
        self.state = Path(tempfile.mkdtemp())
        self.sock = Path(tempfile.mkdtemp()) / "m.sock"
        self.p = subprocess.Popen([sys.executable, "-m", "eff002.daemon", "--workspace", str(ws),
                                   "--state", str(self.state / "d"), "--socket", str(self.sock)], env=ENV)
        for _ in range(200):
            if (self.state / "d" / "daemon.ready").exists():
                break
            time.sleep(0.05)
        self.env = dict(ENV, COORD_SOCK=str(self.sock), COORD_CORR_DIR=str(self.state))

    def stop(self):
        self.p.terminate()
        self.p.wait(5)


class GatewayTests(unittest.TestCase):
    def setUp(self):
        self.ws = fixture.build(Path(tempfile.mkdtemp()))
        self.gw = Gateway(Path(tempfile.mkdtemp()), self.ws)

    def tearDown(self):
        self.gw.close()

    def test_search_receipted(self):
        r = self.gw.execute("workspace_search", {"pattern": r"^RETRY_LIMIT"})
        self.assertEqual(r["result"]["hits"][0][0], "pkg/net/policy.py")
        self.assertEqual(self.gw.receipts()[r["correlation_id"]],
                         [("workspace_search", "allowed"), ("workspace_search", "completed")])

    def test_native_scope(self):
        ok = self.gw.execute("native_access", {"kind": "Read", "path": str(self.ws / "pkg/net/policy.py")})
        self.assertEqual(ok["result"]["scope"], "file")
        for params in ({"kind": "Read", "path": "/etc/hostname"}, {"kind": "Read", "path": "../../etc/x"},
                       {"kind": "Bash", "command": "curl http://x"}, {"kind": "Bash", "command": "ls; rm -rf /"},
                       {"kind": "Write", "path": "a.py"}, {"kind": "Unknown"}):
            with self.assertRaises((ToolAccessDeniedError, ValueError, FileNotFoundError), msg=params):
                self.gw.execute("native_access", params)

    def test_oracle_fail_closed(self):
        self.gw.probe = None
        with self.assertRaises(Exception):
            self.gw.execute("workspace_search", {"pattern": "x"})

    def test_batch_receipts_per_step(self):
        steps = [{"tool": "workspace_read_lines", "parameters": {"path": m, "start_line": 1, "end_line": 5}}
                 for m in fixture.MODULES[:4]]
        res = self.gw.execute("read_batch", {"steps": steps})
        self.assertEqual(len(res["completed"]), 4)
        self.assertEqual(sum(v == [("workspace_read_lines", "allowed"), ("workspace_read_lines", "completed")]
                             for v in self.gw.receipts().values()), 4)


class HookTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ws = fixture.build(Path(tempfile.mkdtemp()))
        cls.d = Daemon(cls.ws)

    @classmethod
    def tearDownClass(cls):
        cls.d.stop()

    def test_allow_then_pair(self):
        out, rc, _ = hook(pre("Read", {"file_path": str(self.ws / "pkg/sync/ledger.py")}, "u-allow"), self.d.env)
        self.assertIsNone(out)  # no decision -> normal flow
        post = {"hook_event_name": "PostToolUse", "tool_name": "Read", "tool_use_id": "u-allow",
                "tool_input": {"file_path": "x"}, "tool_response": {"content": "abc"}}
        hook(post, self.d.env)
        ev = [json.loads(l) for l in (self.d.state / "d" / "eff002-events.jsonl").read_text().splitlines()]
        corr = [e["correlation"] for e in ev if e["name"] == "pre_allow"][-1]
        self.assertTrue(any(e["name"] == "post" and e["correlation"] == corr for e in ev))

    def test_deny_outside(self):
        out, _, _ = hook(pre("Read", {"file_path": "/etc/hostname"}), self.d.env)
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_deny_bash_forbidden(self):
        out, _, _ = hook(pre("Bash", {"command": "wget http://example.invalid"}), self.d.env)
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_fail_closed_when_daemon_missing(self):
        env = dict(self.d.env, COORD_SOCK="/nonexistent/sock")
        out, _, _ = hook(pre("Read", {"file_path": str(self.ws / "pkg/util/text.py")}), env)
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("fail-closed", out["hookSpecificOutput"]["permissionDecisionReason"])

    def test_fail_open_is_explicit(self):
        env = dict(self.d.env, COORD_SOCK="/nonexistent/sock", COORD_FAIL="open")
        out, rc, _ = hook(pre("Read", {"file_path": "x"}), env)
        self.assertIsNone(out)
        self.assertEqual(rc, 0)

    def test_timeout_hung_mediator_fails_closed(self):
        import socket
        import threading
        path = Path(tempfile.mkdtemp()) / "hung.sock"
        s = socket.socket(socket.AF_UNIX)
        s.bind(str(path))
        s.listen(1)
        conns = []
        threading.Thread(target=lambda: conns.append(s.accept()), daemon=True).start()
        env = dict(self.d.env, COORD_SOCK=str(path), COORD_TIMEOUT="0.5")
        out, _, dt = hook(pre("Read", {"file_path": "x"}), env)
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertLess(dt, 3.0)
        s.close()

    def test_latency_budget(self):
        times = [hook(pre("Read", {"file_path": str(self.ws / "pkg/core/models.py")}, f"lat{i}"), self.d.env)[2]
                 for i in range(10)]
        times.sort()
        print(f"\nhook round-trip median={times[5]*1000:.1f}ms max={times[-1]*1000:.1f}ms")
        self.assertLess(times[5], 0.5)


class RewriteTests(unittest.TestCase):
    def test_exit_code_and_lossless_log(self):
        exe = ROOT / "prototypes" / "eff002" / "coord_exec.py"
        logd = tempfile.mkdtemp()
        script = "for i in $(seq 1 500); do echo progress $i/500; done; echo done; echo boom >&2; exit 3"
        p = subprocess.run([sys.executable, str(exe), "--", "bash", "-c", script], capture_output=True,
                           text=True, env=dict(ENV, COORD_LOG_DIR=logd))
        self.assertEqual(p.returncode, 3)
        self.assertIn("boom", p.stderr)
        self.assertLess(len(p.stdout), 400)
        log = next(Path(logd).glob("coord-*.log")).read_text()
        self.assertEqual(log.count("progress"), 500)


if __name__ == "__main__":
    unittest.main(verbosity=2)
