"""Named integration gates with a deterministic agent fixture."""
import asyncio
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from ai_coordinator.tool_broker import ToolBrokerError

from prototypes.compact_cli import Capture, cancel_fixture_child, compact
from prototypes.gateway import Gateway, Unavailable, verified_correlations


class IntegrationGate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.workspace = self.root / "workspace"
        self.workspace.mkdir()
        self.source = self.workspace / "sample.py"
        self.source.write_text("def soma(a, b):\n    return a + b\n", encoding="utf-8")
        self.gateway = Gateway(self.root / "state", self.workspace)
        self.addCleanup(self.gateway.close)

    def verified(self, results):
        ids = {r["correlation_id"] for r in results}
        self.assertEqual(ids, verified_correlations(
            self.gateway.broker.query_audit_log(run_id=self.gateway.session)))

    def test_T01_session_initialized(self):
        capabilities = self.gateway.capabilities()
        self.assertEqual(capabilities["coverage"], "partial")
        self.assertIn("workspace_read_lines", capabilities["tools"])
        self.assertIn("read_batch", capabilities["tools"])

    def test_T02_read(self):
        response = self.gateway.execute("workspace_read_file", {"path": "sample.py"})
        self.assertEqual(response["result"]["content"], self.source.read_text())
        self.verified([response])

    def test_T03_lines(self):
        r = self.gateway.execute("workspace_read_lines", {"path": "sample.py", "start_line": 2,
                                                           "end_line": 2})
        self.assertIn("return a + b", str(r["result"]))
        self.assertNotIn("def soma", str(r["result"]))
        self.verified([r])

    def test_T04_ast(self):
        r = self.gateway.execute("workspace_python_symbols", {"path": "sample.py"})
        self.assertIn("soma", str(r["result"]))
        self.assertNotIn("return a + b", str(r["result"]))
        self.verified([r])

    def test_T05_terminal_fixture(self):
        receipt = self.gateway.execute("fixture_terminal", {})
        result = receipt["result"]
        self.assertEqual(result["exit_code"], 7)
        self.assertEqual(result["streams"]["stdout"]["preview"], "fixture")
        self.verified([receipt])

    def test_T06_compaction_preserves_verbatim_log_and_error(self):
        ok = Capture(0, b"progress\n" * 25 + b"25 passed\n", b"warning\n", 0)
        reduced = compact(ok, self.gateway.retain_log)
        stream = reduced["streams"]["stdout"]
        self.assertIn("25 passed", stream["preview"])
        self.assertLess(len(stream["preview"].encode()), stream["raw_bytes"])
        self.assertEqual(self.gateway.retrieve_log(stream["log_id"]), ok.stdout)
        self.assertIn("warning", reduced["streams"]["stderr"]["preview"])
        data = self.gateway.store.resource_ledger.list_resources(self.gateway.task_id)
        self.assertEqual(sorted(r.status for r in data), ["applied", "applied"])
        failed = compact(Capture(2, b"details\n" * 20, b"test failed\n", 0),
                         self.gateway.retain_log)
        self.assertEqual(failed["exit_code"], 2)
        self.assertEqual(failed["streams"]["stdout"]["preview"].splitlines(), ["details"] * 20)
        self.assertIn("test failed", failed["streams"]["stderr"]["preview"])

    def test_T07_mcp_stdio_real_client(self):
        state = self.root / "other"
        async def client():
            params = StdioServerParameters(command=sys.executable, args=[
                "-m", "prototypes.mcp_adapter", "--workspace", str(self.workspace),
                "--state", str(state)], env={"PYTHONPATH": os.environ["PYTHONPATH"]})
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    tools = await session.list_tools()
                    self.assertIn("workspace_read_lines", {t.name for t in tools.tools})
                    response = await session.call_tool("workspace_read_lines", {"request": {
                        "path": "sample.py", "start_line": 2, "end_line": 2}})
                    self.assertFalse(response.isError)
                    payload = response.structuredContent or json.loads(response.content[0].text)
                    invalid = await session.call_tool("workspace_read_lines", {"request": {
                        "path": "sample.py", "start_line": 0, "end_line": 2}})
                    self.assertTrue(invalid.isError)
                    return payload["correlation_id"]
        correlation = asyncio.run(asyncio.wait_for(client(), timeout=12))
        database = state / "coordination.sqlite"
        self.assertTrue(database.is_file(), "MCP did not persist Core audit DB")
        with sqlite3.connect(database) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute("SELECT * FROM tool_broker_audit ORDER BY id").fetchall()
            self.assertEqual(verified_correlations(rows), {correlation})
        journal = [json.loads(line) for line in
                   (state / "integration-events.jsonl").read_text().splitlines()]
        self.assertEqual([event["name"] for event in journal], ["requested", "reserved", "finished"])
        self.assertEqual(len({event["operation"] for event in journal}), 1)
        self.assertEqual(journal[-1]["correlations"], [correlation])

    def test_T08_batch_receipts(self):
        parameters = {"path": "sample.py", "start_line": 1, "end_line": 1}
        step = {"tool": "workspace_read_lines", "parameters": parameters}
        result = self.gateway.execute("read_batch", {"steps": [step, step]})
        self.assertEqual(result["status"], "success")
        self.assertEqual(len(result["completed"]), 2)
        self.verified(result["completed"])

    def test_T09_authorization_scope_and_file_boundary(self):
        with self.assertRaises(ToolBrokerError):
            self.gateway.execute("calculate_hash", {"content": "synthetic"})
        self.assertFalse(verified_correlations(self.gateway.broker.query_audit_log()))
        outside = self.root / "fixture-outside.txt"
        outside.write_text("fixture canary", encoding="utf-8")
        result = self.gateway.execute("workspace_read_file", {"path": "sample.py"})
        self.assertIn("def soma", str(result["result"]))
        with self.assertRaises(Exception) as rejected:
            self.gateway.execute("workspace_read_file", {"path": str(outside)})
        self.assertIn(type(rejected.exception).__name__,
                      {"ToolAccessDeniedError", "FileSandboxSecurityError", "PathTraversalError"})
        self.verified([result])

    def test_T10_core_failure_blocks_without_native_fallback(self):
        self.gateway.probe = None
        with self.assertRaisesRegex(Unavailable, "oracle_unknown"):
            self.gateway.execute("workspace_read_file", {"path": "sample.py"})
        self.assertEqual(self.gateway.broker.query_audit_log(), [])
        self.assertEqual(self.gateway.journal[-1]["name"], "blocked")

    def test_T11_cancel_child_and_renew_session(self):
        self.assertNotEqual(cancel_fixture_child(), 0)
        self.gateway.state = "cancelled"
        with self.assertRaisesRegex(Unavailable, "cancelled"):
            self.gateway.execute("workspace_read_file", {"path": "sample.py"})
        with self.subTest("new fixture session"):
            renewed = Gateway(self.root / "renewed", self.workspace)
            self.addCleanup(renewed.close)
            self.assertNotEqual(renewed.session, self.gateway.session)
            self.assertEqual(renewed.execute("workspace_read_file",
                                             {"path": "sample.py"})["status"], "success")

    def test_T12_fixture_control_requires_evidence_and_declines_direct(self):
        with self.assertRaises(ValueError):
            Gateway(self.root / "missing", self.workspace, mode="controlled_fixture")
        controlled = Gateway(self.root / "controlled", self.workspace,
                             mode="controlled_fixture", confinement=True)
        self.addCleanup(controlled.close)
        self.assertEqual(controlled.observe_native("workspace_read_file")["name"],
                         "native_blocked_in_fixture")
        result = controlled.execute("workspace_read_file", {"path": "sample.py"})
        self.assertEqual({result["correlation_id"]},
                         verified_correlations(controlled.broker.query_audit_log()))
        self.assertEqual(controlled.capabilities()["native_supervision"], "unknown")

    def test_evidence_checker_excludes_partial_and_cross_session_evidence(self):
        self.assertFalse(verified_correlations([
            dict(task_id="a", run_id="one", tool_name="read", correlation_id="ticket",
                 caller_pid=1, decision="allowed"),
            dict(task_id="a", run_id="two", tool_name="read", correlation_id="ticket",
                 caller_pid=1, decision="completed"),
        ]))

    def test_backpressure_keeps_second_operation_out(self):
        with self.gateway.slot_guard():
            with self.assertRaisesRegex(Unavailable, "capacity_exhausted"):
                self.gateway.execute("workspace_read_file", {"path": "sample.py"})
        self.assertEqual(self.gateway.broker.query_audit_log(), [])

    def test_revoked_session_capability(self):
        verified = self.gateway.broker.token_manager.verify_token(
            self.gateway.token, caller_pid=os.getpid())
        self.gateway.broker.token_manager.revoke_token(verified.token_id)
        with self.assertRaises(ToolBrokerError):
            self.gateway.execute("workspace_read_file", {"path": "sample.py"})
        self.assertFalse(verified_correlations(self.gateway.broker.query_audit_log()))
