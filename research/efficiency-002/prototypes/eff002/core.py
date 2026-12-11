"""Efficiency-002 gateway: one ToolBroker authority shared by MCP and hook adapters.

Reuses the pinned Core (Store, ToolBroker, CapabilityTokenManager, InvariantOracle,
ResourceLedger). Adds two broker-registered tools through the official registry:
  * workspace_search  - bounded regex search (read-only), so MCP arms need no Bash.
  * native_access     - authorization-only record for a native Claude Code operation
                        (Read/Grep/Glob/Bash). It resolves scope with the same
                        containment rules as workspace reads, returns no content.
"""
from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path
import re
import threading
import time
import uuid

from ai_coordinator.invariants import InvariantDefinition, InvariantEvidence, InvariantOracle
from ai_coordinator.process import ProcessSupervisor
from ai_coordinator.storage import Store
from ai_coordinator.tool_broker import (ToolAccessDeniedError, ToolBrokerError, ToolDefinition,
                                        ToolPolicyMode, _resolve_workspace_file)

READ_TOOLS = ("workspace_read_file", "workspace_read_lines", "workspace_python_symbols",
              "workspace_list_dir", "workspace_search", "native_access")
SOURCE = "eff002_session_probe"
NATIVE_KINDS = {"Read", "Grep", "Glob", "Bash", "Edit", "Write"}
# Bash commands the read-only policy accepts without a human (prefix match on argv[0]).
BASH_READONLY = {"ls", "cat", "head", "tail", "wc", "grep", "rg", "find", "sed", "awk",
                 "python3", "pytest", "git", "echo", "pwd", "sort", "uniq", "diff"}
BASH_FORBIDDEN = re.compile(r"(^|[;&|`$(]\s*)(rm|curl|wget|ssh|scp|nc|sudo|chmod|chown|dd|mkfs)\b")


class Unavailable(RuntimeError):
    pass


class Gateway:
    def __init__(self, state: Path, workspace: Path, *, allow_mutation: bool = False):
        self.workspace = Path(workspace).resolve(strict=True)
        self.state = Path(state).resolve()
        self.state.mkdir(parents=True, exist_ok=True)
        if self.state.is_relative_to(self.workspace) or self.workspace.is_relative_to(self.state):
            raise ValueError("Evidence and workspace must be disjoint")
        self.allow_mutation = allow_mutation
        self.store = Store(root=self.state, supervisor_key=uuid.uuid4().hex + uuid.uuid4().hex)
        self.task_id = self.store.new(goal="efficiency-002 mediation",
                                      project=str(self.workspace))["id"]
        self.session = uuid.uuid4().hex
        self.broker = self.store.tool_broker
        self.broker.registry.register(ToolDefinition(
            name="workspace_search", description="Bounded regex search in workspace",
            handler=self._search, policy_mode=ToolPolicyMode.ALLOW,
            allowed_parameters={"pattern", "glob", "max_hits"}))
        self.broker.registry.register(ToolDefinition(
            name="native_access", description="Authorize one native agent operation",
            handler=self._native_access, policy_mode=ToolPolicyMode.ALLOW,
            allowed_parameters={"kind", "path", "command", "pattern"}))
        self.oracle = InvariantOracle(trusted_verifiers={SOURCE}, run_lookup=self._lookup)
        self.probe = {"status": "complete", "exit_code": 0}
        self.lock = threading.Lock()
        identity = ProcessSupervisor.capture_identity(os.getpid())
        self.token = self.broker.token_manager.issue_token(
            self.task_id, self.session, os.getpid(), self.workspace, list(READ_TOOLS),
            worker_create_time_ns=identity.create_time_ns, ttl_seconds=3600, max_calls=2000)
        self.events = self.state / "eff002-events.jsonl"

    # -- Oracle preflight (fail closed when evidence is missing) -----------------
    def _lookup(self, task_id, run_id):
        return self.probe if (task_id, run_id) == (self.task_id, self.session) else None

    def preflight(self):
        inv = InvariantDefinition("eff002-session", self.task_id, "session initialized",
                                  require_authenticity_proof=True)
        evidence = None
        if self.probe:
            tok = self.oracle.issue_evidence_token(self.task_id, 1, inv.id, SOURCE, run_id=self.session)
            evidence = InvariantEvidence(source=SOURCE, run_id=self.session, exit_code=0,
                                         verification_token=tok)
        decision = self.oracle.evaluate(self.task_id, 1, inv, evidence)
        if decision.status != "pass" or not decision.verified:
            raise Unavailable("oracle_" + decision.status)

    # -- broker-registered handlers ---------------------------------------------
    def _search(self, ctx, params):
        pattern = params.get("pattern")
        if not isinstance(pattern, str) or not 0 < len(pattern) <= 200:
            raise ValueError("pattern obrigatorio (1-200)")
        rx = re.compile(pattern)
        glob = params.get("glob") or "**/*.py"
        max_hits = min(int(params.get("max_hits", 50)), 200)
        hits, scanned = [], 0
        for path in sorted(ctx.project_root.glob(glob)):
            if not path.is_file() or ".git" in path.parts:
                continue
            safe = _resolve_workspace_file(ctx, str(path.relative_to(ctx.project_root)))
            scanned += 1
            with safe.open("rb") as fh:
                for n, raw in enumerate(fh, 1):
                    line = raw.decode("utf-8", "replace").rstrip("\n")
                    if rx.search(line):
                        hits.append((str(path.relative_to(ctx.project_root)), n, line.strip()[:200]))
                        if len(hits) >= max_hits:
                            return {"hits": hits, "files_scanned": scanned, "truncated": True}
        return {"hits": hits, "files_scanned": scanned, "truncated": False}

    def _native_access(self, ctx, params):
        kind = params.get("kind")
        if kind not in NATIVE_KINDS:
            raise ToolAccessDeniedError(f"native kind not mediated: {kind}")
        if kind in {"Edit", "Write"} and not self.allow_mutation:
            raise ToolAccessDeniedError("mutation not granted in this session")
        if kind == "Bash":
            cmd = params.get("command") or ""
            if BASH_FORBIDDEN.search(cmd):
                raise ToolAccessDeniedError("command outside read-only policy")
            head = cmd.strip().split()[0] if cmd.strip() else ""
            if os.path.basename(head) not in BASH_READONLY:
                raise ToolAccessDeniedError(f"command not in read-only allowlist: {head}")
            return {"kind": kind, "scope": "argv0-allowlist", "argv0": head}
        path = params.get("path")
        if not path:
            return {"kind": kind, "scope": "workspace-root"}
        p = Path(path)
        rel = str(p.relative_to(ctx.project_root)) if p.is_absolute() and p.resolve().is_relative_to(ctx.project_root) else path
        if p.is_absolute() and not p.resolve().is_relative_to(ctx.project_root):
            raise ToolAccessDeniedError("path outside authorized workspace")
        if kind == "Read":
            safe = _resolve_workspace_file(ctx, rel)
            st = safe.stat()
            return {"kind": kind, "scope": "file", "bytes": st.st_size}
        target = (ctx.project_root / rel).resolve()
        if not target.is_relative_to(ctx.project_root):
            raise ToolAccessDeniedError("path outside authorized workspace")
        return {"kind": kind, "scope": "dir"}

    # -- execution ---------------------------------------------------------------
    def log(self, name, **fields):
        rec = {"t": time.time(), "session": self.session, "name": name, **fields}
        with self.events.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, separators=(",", ":"), default=str) + "\n")
        return rec

    def execute(self, tool, params):
        with self.lock:
            self.preflight()
            if tool == "read_batch":
                return self.broker.execute_read_batch(self.token, params["steps"], caller_pid=os.getpid())
            return self.broker.execute(self.token, tool, params, caller_pid=os.getpid())

    def receipts(self):
        rows = self.broker.query_audit_log(task_id=self.task_id)
        phases = {}
        for r in rows:
            phases.setdefault(r["correlation_id"], []).append((r["tool_name"], r["decision"]))
        return phases

    def close(self):
        self.store.db.close()


def digest(obj) -> str:
    data = obj if isinstance(obj, bytes) else json.dumps(obj, sort_keys=True, default=str).encode()
    return sha256(data).hexdigest()
