"""Integration gate for the experimental Core -> CLI/MCP bridge (0.7.0-alpha.2).

Gate IDs follow docs/core-evolution-001/INTEGRATION_GATE.md. These tests use a
local executor stub for identity so they are deterministic on CI; the real
Claude Code run is recorded separately as evidence.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from ai_coordinator import bridge
from ai_coordinator.storage import Store

SOURCE = "import os\n\n\nclass Alpha:\n    def run(self):\n        return 'secret-body'\n\n\ndef beta():\n    return 2\n"


def self_executor() -> dict:
    pid = os.getpid()
    return {"kind": "claude_code", "pid": pid, "create_time_ns": bridge.creation_time_ns(pid),
            "name": "python", "chain": ["python"], "verified": True}


class BridgeGateBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        base = Path(self.tmp.name)
        self.project = base / "project"
        self.project.mkdir()
        (self.project / "mod.py").write_text(SOURCE, encoding="utf-8")
        (self.project / "big.txt").write_text("\n".join("x" * 200 for _ in range(200)), encoding="utf-8")
        self.store = Store(root=base / "coordinator", supervisor_key="bridge-gate-key-0123456789abcdef")
        self.task = self.store.new(str(self.project), "bridge gate")
        self.flag = patch.dict(os.environ, {bridge.FEATURE_FLAG: "1"})
        self.flag.start()
        os.environ.pop("AI_COORDINATOR_ROLE", None)

    def tearDown(self):
        self.flag.stop()
        self.store.db.close()
        self.tmp.cleanup()

    def open(self, **overrides):
        options = dict(task_id=self.task["id"], revision=self.task["revision"], purpose="gate",
                       executor_kind="claude_code", ttl_seconds=600, max_calls=50)
        options.update(overrides)
        return bridge.open_session(self.store, **options)

    def runtime(self, session=None, role="mcp", observe=self_executor):
        session = session or self.open()
        return bridge.BridgeRuntime(self.store, session["session_id"], role=role, observe=observe)

    def audit_decisions(self, correlation_id):
        rows = self.store.db.execute(
            "SELECT decision FROM tool_broker_audit WHERE correlation_id=? ORDER BY id", (correlation_id,)
        ).fetchall()
        return [row[0] for row in rows]


class G01SessionTests(BridgeGateBase):
    def test_feature_flag_off_refuses_everything(self):
        with patch.dict(os.environ, {bridge.FEATURE_FLAG: "0"}):
            with self.assertRaises(bridge.BridgeError) as ctx:
                self.open()
        self.assertEqual(ctx.exception.code, "disabled")

    def test_open_pins_revision_and_returns_no_secret(self):
        session = self.open()
        dumped = json.dumps(session)
        self.assertNotIn("cap_", dumped)
        self.assertNotIn(self.store.supervisor_key, dumped)
        self.assertEqual(session["state"], "open")
        self.assertEqual(session["revision"], self.task["revision"])
        with self.assertRaises(bridge.BridgeError) as ctx:
            self.open(revision=self.task["revision"] + 1)
        self.assertEqual(ctx.exception.code, "stale_revision")

    def test_worker_role_cannot_open_sessions(self):
        with patch.dict(os.environ, {"AI_COORDINATOR_ROLE": "worker"}):
            with self.assertRaises(bridge.BridgeError) as ctx:
                self.open()
        self.assertEqual(ctx.exception.code, "worker_forbidden")

    def test_attach_binds_executor_and_hides_capability_token(self):
        runtime = self.runtime()
        info = runtime.attach()
        self.assertEqual(info["state"], "bound")
        self.assertEqual(info["epoch"], 1)
        self.assertEqual(info["executor"]["pid"], os.getpid())
        self.assertEqual(info["mediation"], "cooperative")
        self.assertNotIn("cap_", json.dumps(info))


class G02toG06ReadAndReceiptTests(BridgeGateBase):
    def test_read_lines_returns_lines_and_verified_receipt(self):
        response = self.runtime().call("workspace_read_lines", {"path": "mod.py", "start_line": 4, "end_line": 6})
        self.assertEqual(response["result"]["lines"], ["class Alpha:", "    def run(self):", "        return 'secret-body'"])
        receipt = response["receipt"]
        for field in ("session_id", "task_id", "executor", "operation_id", "tool", "params_digest",
                      "capability", "oracle", "completion", "revision", "purpose", "parameters"):
            self.assertIn(field, receipt)
        self.assertTrue(receipt["completion"]["verified"])
        self.assertEqual(receipt["oracle"]["status"], "pass")
        step = receipt["completion"]["steps"][0]
        self.assertEqual(self.audit_decisions(step["correlation_id"]), ["allowed", "completed"])

    def test_python_symbols_returns_declarations_without_bodies(self):
        response = self.runtime().call("workspace_python_symbols", {"path": "mod.py"})
        names = {item["name"] for item in response["result"]["symbols"]}
        self.assertTrue({"Alpha", "beta"} <= names)
        self.assertNotIn("secret-body", json.dumps(response["result"]))
        self.assertTrue(response["receipt"]["completion"]["verified"])

    def test_batch_has_one_receipt_per_step(self):
        steps = [
            {"tool": "workspace_read_lines", "parameters": {"path": "mod.py", "start_line": 1, "end_line": 1}},
            {"tool": "workspace_python_symbols", "parameters": {"path": "mod.py"}},
            {"tool": "workspace_read_lines", "parameters": {"path": "mod.py", "start_line": 9, "end_line": 10}},
        ]
        response = self.runtime().call("read_batch", {"steps": steps})
        self.assertEqual(response["status"], "success")
        receipt_steps = response["receipt"]["completion"]["steps"]
        self.assertEqual(len(receipt_steps), 3)
        self.assertEqual(len({s["correlation_id"] for s in receipt_steps}), 3)
        for step in receipt_steps:
            self.assertEqual(step["state"], "completed")
            self.assertEqual(self.audit_decisions(step["correlation_id"]), ["allowed", "completed"])
        self.assertEqual(response["steps"][2]["result"]["lines"], ["def beta():", "    return 2"])

    def test_batch_byte_budget_withholds_payload_but_keeps_receipt(self):
        steps = [{"tool": "workspace_read_lines", "parameters": {"path": "big.txt", "start_line": 1, "end_line": 50}}
                 for _ in range(3)]
        response = self.runtime().call("read_batch", {"steps": steps, "max_total_bytes": 15_000})
        self.assertEqual(response["status"], "partial")
        self.assertEqual(response["reason"], "byte_budget")
        self.assertTrue(response["steps"][-1]["result_withheld"])
        self.assertLessEqual(response["total_bytes"], 15_000)
        executed = [s for s in response["receipt"]["completion"]["steps"] if s["state"] != "not_started"]
        self.assertEqual(len(executed), 2)
        self.assertTrue(all(s["state"] == "completed" for s in executed))

    def test_batch_deadline_stops_before_next_step(self):
        steps = [{"tool": "workspace_read_lines", "parameters": {"path": "mod.py", "start_line": 1, "end_line": 1}}
                 for _ in range(4)]
        response = self.runtime().call("read_batch", {"steps": steps, "deadline_seconds": 0.000001})
        self.assertEqual(response["status"], "partial")
        self.assertEqual(response["reason"], "deadline")
        self.assertEqual(len(response["steps"]), 1)
        states = [s["state"] for s in response["receipt"]["completion"]["steps"]]
        self.assertEqual(states, ["completed", "not_started", "not_started", "not_started"])

    def test_batch_deadline_does_not_depend_on_coarse_monotonic_clock(self):
        # Windows + Python 3.11: time.monotonic() ticks every ~15.6 ms (CI run 48834793000).
        steps = [{"tool": "workspace_read_lines", "parameters": {"path": "mod.py", "start_line": 1, "end_line": 1}}
                 for _ in range(3)]
        with patch("ai_coordinator.tool_broker.time.monotonic", return_value=1000.0):
            response = self.runtime().call("read_batch", {"steps": steps, "deadline_seconds": 0.000001})
        self.assertEqual(response["status"], "partial")
        self.assertEqual(response["reason"], "deadline")


class G07DenialTests(BridgeGateBase):
    def test_tool_outside_session_scope_is_refused_before_broker(self):
        runtime = self.runtime(self.open(tools=["workspace_read_lines"]))
        with self.assertRaises(bridge.BridgeError) as ctx:
            runtime.call("workspace_python_symbols", {"path": "mod.py"})
        self.assertEqual(ctx.exception.code, "tool_not_in_session")
        with self.assertRaises(bridge.BridgeError):
            runtime.call("read_batch", {"steps": [
                {"tool": "workspace_read_lines", "parameters": {"path": "mod.py", "start_line": 1, "end_line": 1}}]})

    def test_path_outside_project_is_denied_by_broker_and_recorded(self):
        runtime = self.runtime()
        with self.assertRaises(bridge.BridgeError) as ctx:
            runtime.call("workspace_read_lines", {"path": "../escape.txt", "start_line": 1, "end_line": 1})
        self.assertIn(ctx.exception.code, {"broker_denied", "operation_failed"})
        operations = bridge.list_operations(self.store, runtime.session_id)
        self.assertIn(operations[0]["state"], {"denied", "failed"})
        self.assertFalse(operations[0]["receipt"]["completion"]["verified"])

    def test_session_budget_is_enforced_atomically(self):
        runtime = self.runtime(self.open(max_calls=2))
        params = {"path": "mod.py", "start_line": 1, "end_line": 1}
        runtime.call("workspace_read_lines", params)
        runtime.call("workspace_read_lines", params)
        with self.assertRaises(bridge.BridgeError) as ctx:
            runtime.call("workspace_read_lines", params)
        self.assertEqual(ctx.exception.code, "session_budget_exhausted")


class G08RevocationAndFencingTests(BridgeGateBase):
    def test_revoked_session_stops_further_calls(self):
        runtime = self.runtime()
        runtime.call("workspace_read_lines", {"path": "mod.py", "start_line": 1, "end_line": 1})
        bridge.revoke_session(self.store, runtime.session_id)
        with self.assertRaises(bridge.BridgeError) as ctx:
            runtime.call("workspace_read_lines", {"path": "mod.py", "start_line": 1, "end_line": 1})
        self.assertEqual(ctx.exception.code, "session_revoked")
        revoked = self.store.db.execute(
            "SELECT revoked FROM tool_broker_tokens WHERE token_id=?", (runtime.token_id,)).fetchone()[0]
        self.assertEqual(revoked, 1)

    def test_expired_session_refuses_attach_and_calls(self):
        runtime = self.runtime(self.open(ttl_seconds=1))
        time.sleep(1.1)
        with self.assertRaises(bridge.BridgeError) as ctx:
            runtime.call("workspace_read_lines", {"path": "mod.py", "start_line": 1, "end_line": 1})
        self.assertEqual(ctx.exception.code, "session_expired")

    def test_new_mcp_attach_fences_previous_instance(self):
        session = self.open()
        first = self.runtime(session)
        first.attach()
        second = self.runtime(session)
        second.attach()
        self.assertEqual(second.epoch, first.epoch + 1)
        with self.assertRaises(bridge.BridgeError) as ctx:
            first.call("workspace_read_lines", {"path": "mod.py", "start_line": 1, "end_line": 1})
        self.assertEqual(ctx.exception.code, "epoch_fenced")
        revoked = self.store.db.execute(
            "SELECT revoked FROM tool_broker_tokens WHERE token_id=?", (first.token_id,)).fetchone()[0]
        self.assertEqual(revoked, 1)
        self.assertEqual(second.call("workspace_read_lines",
                                     {"path": "mod.py", "start_line": 1, "end_line": 1})["status"], "success")


class G09FailClosedTests(BridgeGateBase):
    def test_unknown_identity_grants_no_capability(self):
        before = self.store.db.execute("SELECT COUNT(*) FROM tool_broker_tokens").fetchone()[0]
        unknown = lambda: {"kind": "unknown", "pid": None, "create_time_ns": None, "chain": [], "verified": False}
        runtime = self.runtime(observe=unknown)
        with self.assertRaises(bridge.BridgeError) as ctx:
            runtime.call("workspace_read_lines", {"path": "mod.py", "start_line": 1, "end_line": 1})
        self.assertEqual(ctx.exception.code, "identity_unknown")
        after = self.store.db.execute("SELECT COUNT(*) FROM tool_broker_tokens").fetchone()[0]
        self.assertEqual(before, after)

    def test_executor_kind_mismatch_is_refused(self):
        runtime = self.runtime(self.open(executor_kind="codex"))
        with self.assertRaises(bridge.BridgeError) as ctx:
            runtime.attach()
        self.assertEqual(ctx.exception.code, "executor_kind_mismatch")

    def test_session_bound_to_other_executor_is_refused(self):
        session = self.open()
        self.runtime(session).attach()
        other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        try:
            impostor = lambda: {"kind": "claude_code", "pid": other.pid,
                                "create_time_ns": bridge.creation_time_ns(other.pid),
                                "chain": [], "verified": True}
            with self.assertRaises(bridge.BridgeError) as ctx:
                self.runtime(session, observe=impostor).attach()
            self.assertEqual(ctx.exception.code, "executor_mismatch")
        finally:
            other.kill()
            other.wait()

    def test_dead_executor_denies_operation_through_oracle(self):
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        child_identity = {"kind": "claude_code", "pid": child.pid,
                          "create_time_ns": bridge.creation_time_ns(child.pid), "chain": [], "verified": True}
        runtime = self.runtime(observe=lambda: dict(child_identity))
        runtime.attach()
        child.kill()
        child.wait()
        with self.assertRaises(bridge.BridgeError) as ctx:
            runtime.call("workspace_read_lines", {"path": "mod.py", "start_line": 1, "end_line": 1})
        self.assertEqual(ctx.exception.code, "executor_identity_lost")
        operation = bridge.list_operations(self.store, runtime.session_id)[0]
        self.assertEqual(operation["state"], "denied")
        self.assertEqual(operation["receipt"]["oracle"]["status"], "unknown")
        self.assertEqual(operation["planned_correlations"], [])


class G10RecoveryTests(BridgeGateBase):
    def test_lost_acknowledgement_is_reconciled_without_reexecution(self):
        runtime = self.runtime()
        params = {"path": "mod.py", "start_line": 1, "end_line": 1}
        with patch.object(bridge.BridgeRuntime, "_finish", side_effect=RuntimeError("process died")):
            with self.assertRaises(RuntimeError):
                runtime.call("workspace_read_lines", params, operation_key="op-1")
        audit_before = self.store.db.execute("SELECT COUNT(*) FROM tool_broker_audit").fetchone()[0]
        replay = runtime.call("workspace_read_lines", params, operation_key="op-1")
        self.assertEqual(replay["status"], "already_recorded")
        self.assertEqual(replay["state"], "requested")
        report = bridge.reconcile_session(self.store, runtime.session_id)
        self.assertEqual(report["reconciled"][0]["state"], "completed_unacknowledged")
        audit_after = self.store.db.execute("SELECT COUNT(*) FROM tool_broker_audit").fetchone()[0]
        self.assertEqual(audit_before, audit_after)

    def test_operation_key_reuse_with_other_parameters_is_rejected(self):
        runtime = self.runtime()
        runtime.call("workspace_read_lines", {"path": "mod.py", "start_line": 1, "end_line": 1}, "op-2")
        with self.assertRaises(bridge.BridgeError) as ctx:
            runtime.call("workspace_read_lines", {"path": "mod.py", "start_line": 2, "end_line": 2}, "op-2")
        self.assertEqual(ctx.exception.code, "operation_key_conflict")

    def test_dispatch_interrupted_before_any_step_reconciles_as_not_started(self):
        runtime = self.runtime()
        with patch.object(self.store.tool_broker, "execute", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                runtime.call("workspace_read_lines", {"path": "mod.py", "start_line": 1, "end_line": 1}, "op-3")
        report = bridge.reconcile_session(self.store, runtime.session_id)
        self.assertEqual(report["reconciled"][0]["state"], "not_started")


class Efficiency002FlagTests(BridgeGateBase):
    def test_compact_receipt_keeps_full_receipt_in_core(self):
        session = self.open()
        runtime = bridge.BridgeRuntime(self.store, session["session_id"], observe=self_executor,
                                       receipt_mode="compact")
        response = runtime.call("workspace_read_lines", {"path": "mod.py", "start_line": 1, "end_line": 1})
        self.assertEqual(set(response["receipt"]), {"operation_id", "verified", "steps"})
        self.assertTrue(response["receipt"]["verified"])
        stored = bridge.list_operations(self.store, session["session_id"])[0]["receipt"]
        self.assertEqual(stored["operation_id"], response["receipt"]["operation_id"])
        self.assertIn("executor", stored)
        self.assertTrue(stored["completion"]["verified"])

    def test_invalid_receipt_mode_is_refused(self):
        with self.assertRaises(ValueError):
            bridge.BridgeRuntime(self.store, self.open()["session_id"], observe=self_executor,
                                 receipt_mode="none")


class WorkspaceSearchTests(BridgeGateBase):
    def search(self, **params):
        return self.runtime().call("workspace_search", params)

    def test_literal_search_returns_path_line_and_text(self):
        result = self.search(pattern="def beta")["result"]
        self.assertEqual(result["matches"], [{"path": "mod.py", "line": 9, "text": "def beta():"}])
        self.assertFalse(result["truncated"])

    def test_literal_mode_escapes_regex_and_regex_mode_is_opt_in(self):
        self.assertEqual(self.search(pattern="be.a")["result"]["matches"], [])
        self.assertEqual(len(self.search(pattern="be.a", regex=True)["result"]["matches"]), 1)
        with self.assertRaises(bridge.BridgeError):
            self.search(pattern="(", regex=True)

    def test_glob_ignore_case_and_match_cap(self):
        (self.project / "notes.md").write_text("DEF beta\n" * 5, encoding="utf-8")
        only_py = self.search(pattern="def beta", glob="*.py")["result"]
        self.assertEqual({m["path"] for m in only_py["matches"]}, {"mod.py"})
        capped = self.search(pattern="def beta", ignore_case=True, max_matches=3)["result"]
        self.assertEqual(len(capped["matches"]), 3)
        self.assertTrue(capped["truncated"])

    def test_skips_binary_and_cache_directories(self):
        (self.project / "blob.bin").write_bytes(b"def beta\0\0")
        (self.project / "__pycache__").mkdir()
        (self.project / "__pycache__" / "x.py").write_text("def beta", encoding="utf-8")
        result = self.search(pattern="def beta")["result"]
        self.assertEqual({m["path"] for m in result["matches"]}, {"mod.py"})
        self.assertEqual(result["skipped_binary"], 1)

    def test_escaping_root_is_denied(self):
        with self.assertRaises(bridge.BridgeError) as ctx:
            self.search(pattern="x", path="..")
        self.assertIn(ctx.exception.code, {"broker_denied", "operation_failed"})

    def test_symlinked_directory_is_not_followed(self):
        outside = Path(self.tmp.name) / "outside"
        outside.mkdir()
        (outside / "leak.py").write_text("def beta_outside", encoding="utf-8")
        try:
            os.symlink(outside, self.project / "linked", target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("criacao de symlink indisponivel")
        result = self.search(pattern="beta_outside")["result"]
        self.assertEqual(result["matches"], [])

    def test_coordinator_private_dir_inside_project_is_skipped(self):
        private = self.project / "coordinator-private"
        private.mkdir()
        (private / "secret.txt").write_text("PRIVATE_MARKER_7731", encoding="utf-8")
        (self.project / "public.txt").write_text("PRIVATE_MARKER_7731", encoding="utf-8")
        with patch.object(self.store.tool_broker, "coordinator_private_dir", str(private)):
            result = self.search(pattern="PRIVATE_MARKER_7731")["result"]
        self.assertEqual({m["path"] for m in result["matches"]}, {"public.txt"})

    def test_search_step_in_batch_has_its_own_receipt(self):
        response = self.runtime().call("read_batch", {"steps": [
            {"tool": "workspace_search", "parameters": {"pattern": "class Alpha"}},
            {"tool": "workspace_read_lines", "parameters": {"path": "mod.py", "start_line": 4, "end_line": 6}}]})
        self.assertEqual(response["status"], "success")
        self.assertEqual(response["steps"][0]["result"]["matches"][0]["line"], 4)
        self.assertTrue(all(s["state"] == "completed" for s in response["receipt"]["completion"]["steps"]))


class ExecutorObservationTests(unittest.TestCase):
    def test_observation_reports_chain_and_verification_flag(self):
        observed = bridge.observe_executor()
        self.assertIn("verified", observed)
        self.assertIsInstance(observed["chain"], list)
        if observed["verified"]:
            self.assertTrue(observed["pid"] and observed["create_time_ns"])


class McpExposureTests(unittest.TestCase):
    def listing(self, env):
        try:
            from ai_coordinator.mcp_server import create_server
        except ImportError:
            self.skipTest("mcp nao instalado")
        keys = (bridge.FEATURE_FLAG, bridge.SESSION_ENV, bridge.ALWAYS_LOAD_ENV, bridge.HINT_ENV)
        with patch.dict(os.environ, env, clear=False):
            for key in keys:
                if key not in env:
                    os.environ.pop(key, None)
            try:
                server = create_server()
            except RuntimeError:
                self.skipTest("dependencia MCP opcional ausente")
            import asyncio
            tools = asyncio.run(server.list_tools())
        tools = tools.tools if hasattr(tools, "tools") else tools
        metas = {tool.name: tool.model_dump(by_alias=True, exclude_none=True).get("_meta") for tool in tools}
        return metas, server.instructions

    def tool_names(self, env):
        return set(self.listing(env)[0])

    def test_always_load_marks_only_bridge_tools_and_hint_is_opt_in(self):
        session = {bridge.FEATURE_FLAG: "1", bridge.SESSION_ENV: "0" * 32}
        metas, instructions = self.listing(session)
        self.assertTrue(all(meta is None for meta in metas.values()))
        self.assertNotIn("workspace_read_lines", instructions)
        metas, instructions = self.listing({**session, bridge.ALWAYS_LOAD_ENV: "1", bridge.HINT_ENV: "1"})
        eager = {name for name, meta in metas.items() if meta and meta.get("anthropic/alwaysLoad")}
        self.assertEqual(eager, {"bridge_status", "workspace_read_lines", "workspace_python_symbols",
                                 "workspace_search", "read_batch"})
        self.assertIn("workspace_read_lines", instructions)

    def test_bridge_tools_hidden_without_feature_flag(self):
        names = self.tool_names({})
        self.assertNotIn("workspace_read_lines", names)
        self.assertIn("bootstrap_project", names)

    def test_bridge_tools_listed_with_flag_and_session(self):
        names = self.tool_names({bridge.FEATURE_FLAG: "1", bridge.SESSION_ENV: "0" * 32})
        self.assertTrue({"bridge_status", "workspace_read_lines", "workspace_python_symbols", "read_batch"} <= names)


if __name__ == "__main__":
    unittest.main()
