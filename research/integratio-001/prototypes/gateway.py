"""Local fixture harness backed by the pinned Coordinator Core."""
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys
import threading
import uuid

from ai_coordinator.invariants import InvariantDefinition, InvariantEvidence, InvariantOracle
from ai_coordinator.process import ProcessSupervisor
from ai_coordinator.resource_ledger import ResourceAction, ResourceType
from ai_coordinator.storage import Store
from ai_coordinator.tool_broker import ToolBrokerError, ToolDefinition, ToolPolicyMode

from prototypes.compact_cli import capture, compact


TOOLS = ("workspace_read_file", "workspace_read_lines", "workspace_python_symbols",
         "workspace_list_dir")
MODES = ("cooperative", "mediated", "controlled_fixture")
SOURCE = "lab_completed_probe"


class Unavailable(RuntimeError):
    pass


class Gateway:
    def __init__(self, base, workspace, mode="mediated", confinement=False):
        if mode not in MODES or (mode == "controlled_fixture" and not confinement):
            raise ValueError("Unverified mode or fixture perimeter")
        self.workspace = workspace.resolve(strict=True)
        self.base = base.resolve()
        if self.base.is_relative_to(self.workspace) or self.workspace.is_relative_to(self.base):
            raise ValueError("Evidence and workspace must be disjoint")
        self.store = Store(root=self.base, supervisor_key=uuid.uuid4().hex + uuid.uuid4().hex)
        self.task_id = self.store.new(goal="Synthetic integration validation",
                                     project=str(self.workspace))["id"]
        self.session = uuid.uuid4().hex
        self.mode = mode
        self.broker = self.store.tool_broker
        self.broker.registry.register(ToolDefinition(
            name="fixture_terminal", description="Fixed local lab health probe",
            handler=self._fixture_terminal, policy_mode=ToolPolicyMode.ALLOW,
            allowed_parameters=set()))
        self.state = "ready"
        self.probe = {"status": "complete", "exit_code": 0}
        self.oracle = InvariantOracle(trusted_verifiers={SOURCE}, run_lookup=self._lookup_probe)
        self.perimeter = "fixture_only" if confinement else "partial"
        self.slot = threading.BoundedSemaphore(1)
        self.journal = []
        identity = ProcessSupervisor.capture_identity(os.getpid())
        self.token = self.broker.token_manager.issue_token(
            self.task_id, self.session, os.getpid(), self.workspace, [*TOOLS, "fixture_terminal"],
            worker_create_time_ns=identity.create_time_ns, ttl_seconds=600, max_calls=250)

    def _lookup_probe(self, task_id, run_id):
        if task_id == self.task_id and run_id == self.session:
            return self.probe
        return None

    def _fixture_terminal(self, context, parameters):
        if parameters:
            raise ValueError("Fixture terminal accepts no parameters")
        result = capture([sys.executable, "-I", "-c",
                          "import sys; print('fixture'); sys.exit(7)"], context.project_root)
        return compact(result, self.retain_log)

    def capabilities(self):
        return {"session": self.session, "mode": self.mode, "coverage": self.perimeter,
                "tools": list(TOOLS) + ["read_batch"], "slots": 1,
                "native_supervision": "unknown", "persistent_session_recovery": False,
                "internal_fixture_only": ["fixture_terminal"]}

    def _preflight(self):
        invariant = InvariantDefinition("lab-session", self.task_id,
                                        "Retain evidence of locally initialized fixture",
                                        require_authenticity_proof=True)
        evidence = None
        if self.probe:
            token = self.oracle.issue_evidence_token(self.task_id, 1, invariant.id, SOURCE,
                                                     run_id=self.session)
            evidence = InvariantEvidence(source=SOURCE, run_id=self.session, exit_code=0,
                                         verification_token=token)
        return self.oracle.evaluate(self.task_id, 1, invariant, evidence)

    def event(self, name, **fields):
        event = {"session": self.session, "name": name, **fields}
        payload = json.dumps(event, ensure_ascii=False, separators=(",", ":")) + "\n"
        with (self.base / "integration-events.jsonl").open("a", encoding="utf-8") as log:
            log.write(payload)
            log.flush()
            os.fsync(log.fileno())
        self.journal.append(event)
        return event

    @contextmanager
    def slot_guard(self):
        if self.state != "ready":
            raise Unavailable(self.state)
        if not self.slot.acquire(blocking=False):
            raise Unavailable("capacity_exhausted")
        try:
            decision = self._preflight()
            if decision.status != "pass" or not decision.verified:
                raise Unavailable("oracle_" + decision.status)
            yield decision
        finally:
            self.slot.release()

    def execute(self, tool, parameters):
        operation_id = uuid.uuid4().hex
        self.event("requested", operation=operation_id, requested=tool)
        try:
            with self.slot_guard() as decision:
                self.event("reserved", operation=operation_id, units=1, oracle=decision.status)
                if tool == "read_batch":
                    result = self.broker.execute_read_batch(
                        self.token, parameters["steps"], caller_pid=os.getpid())
                    matching = [step["correlation_id"] for step in result["completed"]]
                else:
                    result = self.broker.execute(self.token, tool, parameters,
                                                 caller_pid=os.getpid())
                    matching = [result["correlation_id"]]
                self.event("finished", operation=operation_id, requested=tool,
                           status=result["status"], correlations=matching)
                return {"operation": operation_id, **result}
        except (Unavailable, ToolBrokerError, ValueError, OSError) as error:
            self.event("blocked", operation=operation_id, requested=tool,
                       reason=str(error) if isinstance(error, Unavailable) else type(error).__name__)
            raise

    def observe_native(self, operation):
        """Record only trusted fixture-driver observations."""
        if self.mode != "cooperative":
            return self.event("native_blocked_in_fixture", requested=operation)
        self.perimeter = "partial"
        return self.event("native_observed", requested=operation)

    def retain_log(self, data):
        if not isinstance(data, bytes) or len(data) > 262144:
            raise ValueError("Log exceeds fixture budget")
        log_id = uuid.uuid4().hex
        target = self.base / (log_id + ".log")
        record = self.store.resource_ledger.record_intent(
            self.task_id, 1, ResourceType.FILE, str(target), ResourceAction.CREATE,
            log_id, run_id=self.session, compensable=False)
        with target.open("xb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        digest = sha256(target.read_bytes()).hexdigest()
        self.store.resource_ledger.confirm_applied(record.id, post_hash=digest)
        self.store.db.commit()
        self.event("ledger_applied", resource=record.id, log_id=log_id,
                   sha256=digest, bytes=len(data))
        return log_id

    def retrieve_log(self, log_id):
        if self.state != "ready" or not re.fullmatch("[0-9a-f]{32}", log_id):
            raise Unavailable("log_unavailable")
        expected = next((e["sha256"] for e in self.journal
                         if e["name"] == "ledger_applied" and e["log_id"] == log_id), None)
        if not expected:
            raise Unavailable("log_not_in_session")
        with (self.base / (log_id + ".log")).open("rb") as handle:
            data = handle.read(262145)
        if len(data) > 262144 or sha256(data).hexdigest() != expected:
            raise Unavailable("log_integrity")
        return data

    def close(self):
        self.state = "closed"
        self.store.db.close()


def verified_correlations(rows):
    """Verify DB rows without trusting activity names or an invocation string."""
    phases = {}
    for row in rows:
        key = (row["task_id"], row["run_id"], row["correlation_id"], row["tool_name"],
               row["caller_pid"])
        phases.setdefault(key, []).append(row["decision"])
    return {key[2] for key, actions in phases.items()
            if key[0] != "unknown" and key[1] != "unknown" and key[4] is not None
            and actions == ["allowed", "completed"]}
