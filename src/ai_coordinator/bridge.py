"""Experimental agent bridge: one Core API that the CLI and MCP share.

The bridge exposes typed read operations of the ToolBroker to an external
agent (Claude Code, Codex, OpenCode) without a second authorization model:

* A supervisor opens a *bridge session* for one task revision, purpose,
  expected executor kind, tool set, TTL and call budget. Nothing secret is
  returned; the session row lives in the Coordinator's private SQLite store.
* The process that serves the agent (MCP server or a one-shot CLI call)
  attaches to the session. It observes the executor (the nearest agent
  ancestor process) through the operating system, binds the session to that
  process identity (PID + creation time) and receives an in-memory broker
  capability bound to its own PID. Each MCP attach increments the session
  epoch and revokes the previous server capability (fencing).
* Every call is gated by the session (state, epoch, expiry, atomic budget),
  re-verifies the executor identity, asks the Invariant Oracle for a
  preflight decision, pre-registers its correlation IDs, executes through the
  ToolBroker and only reports completion when the broker audit shows the
  ``allowed`` + ``completed`` pair for each step.

The feature is disabled unless ``AI_COORDINATOR_EXPERIMENTAL_BRIDGE=1``.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time
from typing import Any, Callable, Optional
import uuid

from .invariants import InvariantDefinition, InvariantEvidence, InvariantOracle, InvariantStatus
from .tool_broker import (
    READ_BATCH_DEFAULT_BYTES,
    READ_BATCH_MAX_BYTES,
    READ_BATCH_TOOLS,
    ToolBrokerError,
)

FEATURE_FLAG = "AI_COORDINATOR_EXPERIMENTAL_BRIDGE"
SESSION_ENV = "AI_COORDINATOR_BRIDGE_SESSION"
# EFFICIENCY 002 experimental switches (all default off).
RECEIPT_ENV = "AI_COORDINATOR_BRIDGE_RECEIPT"        # full | compact
ALWAYS_LOAD_ENV = "AI_COORDINATOR_BRIDGE_ALWAYS_LOAD"  # 1 = mark bridge tools anthropic/alwaysLoad
HINT_ENV = "AI_COORDINATOR_BRIDGE_HINT"              # 1 = one-line routing hint in server instructions
RECEIPT_MODES = ("full", "compact")
BRIDGE_CONTRACT = "ai-coordinator-bridge/1"
BATCH_TOOL = "read_batch"
DEFAULT_TOOLS = ("workspace_read_lines", "workspace_python_symbols", "workspace_search", BATCH_TOOL)
SESSION_TOOLS = (*DEFAULT_TOOLS, "workspace_list_dir", "workspace_read_file")
EXECUTOR_KINDS = {"claude": "claude_code", "codex": "codex", "opencode": "opencode"}
EXPECTED_KINDS = ("claude_code", "codex", "opencode", "any")
# Process names that sit between an agent and the bridge without being the agent.
_LAUNCHERS = {
    "python", "python3", "pythonw", "py", "uv", "uvx", "ai-coordinator", "ai-coordinator-mcp",
    "cmd", "bash", "sh", "dash", "zsh", "fish", "pwsh", "powershell", "conhost", "env",
}
VERIFIER = "bridge_executor_verifier"
MAX_SESSION_TTL = 8 * 3600
MAX_SESSION_CALLS = 2_000
MCP_TOKEN_TTL = 3600.0
CLI_TOKEN_TTL = 60.0
_HEX32 = re.compile(r"[0-9a-f]{32}")
_OPERATION_KEY = re.compile(r"[A-Za-z0-9_.:-]{1,64}")


class BridgeError(Exception):
    """Bridge refusal with a stable machine-readable code."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code

    def to_dict(self) -> dict[str, Any]:
        return {"status": "denied", "code": self.code, "message": str(self)}


def enabled() -> bool:
    return os.environ.get(FEATURE_FLAG) == "1"


def require_enabled() -> None:
    if not enabled():
        raise BridgeError("disabled", f"Ponte experimental desligada; defina {FEATURE_FLAG}=1")


def ensure_schema(db: Any) -> None:
    db.executescript("""
        CREATE TABLE IF NOT EXISTS bridge_sessions (
            session_id TEXT PRIMARY KEY,
            task_id TEXT NOT NULL,
            revision INTEGER NOT NULL,
            purpose TEXT NOT NULL,
            project_root TEXT NOT NULL,
            tools_json TEXT NOT NULL,
            expected_executor TEXT NOT NULL,
            created_at REAL NOT NULL,
            expires_at REAL NOT NULL,
            max_calls INTEGER NOT NULL,
            calls_made INTEGER NOT NULL DEFAULT 0,
            state TEXT NOT NULL,
            epoch INTEGER NOT NULL DEFAULT 0,
            executor_kind TEXT,
            executor_pid INTEGER,
            executor_create_ns INTEGER,
            executor_chain_json TEXT,
            server_pid INTEGER,
            server_create_ns INTEGER,
            server_token_id TEXT,
            opened_by_json TEXT,
            closed_reason TEXT
        );
        CREATE TABLE IF NOT EXISTS bridge_operations (
            operation_id TEXT PRIMARY KEY,
            session_id TEXT NOT NULL,
            epoch INTEGER NOT NULL,
            operation_key TEXT,
            tool TEXT NOT NULL,
            params_digest TEXT NOT NULL,
            planned_correlations_json TEXT NOT NULL,
            state TEXT NOT NULL,
            receipt_json TEXT,
            created_at REAL NOT NULL,
            finished_at REAL,
            UNIQUE(session_id, operation_key)
        );
    """)
    db.commit()


# ---------------------------------------------------------------------------
# Executor observation
# ---------------------------------------------------------------------------

def _stem(name: str) -> str:
    base = os.path.basename(str(name or "")).strip().lower()
    return base[:-4] if base.endswith(".exe") else base


def creation_time_ns(pid: int) -> Optional[int]:
    """Return the OS creation time of a process, or None when it cannot be verified."""
    from .process import PosixProcessController, WindowsProcessController

    try:
        if os.name == "nt":
            value = WindowsProcessController.get_creation_time(int(pid))
        else:
            value = PosixProcessController.get_creation_time(int(pid))
    except (OSError, ValueError):
        return None
    return int(value) if value else None


def _process_table() -> dict[int, tuple[int, str]]:
    """Map PID to (parent PID, executable name) using one OS snapshot."""
    table: dict[int, tuple[int, str]] = {}
    if os.name == "nt":
        import ctypes
        from . import process as proc

        snapshot = proc.kernel32.CreateToolhelp32Snapshot(proc.TH32CS_SNAPPROCESS, 0)
        if not snapshot or snapshot == proc.WAIT_FAILED:
            return table
        try:
            entry = proc.PROCESSENTRY32()
            entry.dwSize = ctypes.sizeof(proc.PROCESSENTRY32)
            ok = proc.kernel32.Process32First(snapshot, ctypes.byref(entry))
            while ok:
                name = entry.szExeFile.decode("mbcs", errors="replace")
                table[int(entry.th32ProcessID)] = (int(entry.th32ParentProcessID), name)
                ok = proc.kernel32.Process32Next(snapshot, ctypes.byref(entry))
        finally:
            proc.kernel32.CloseHandle(snapshot)
        return table
    proc_dir = Path("/proc")
    if proc_dir.is_dir():
        for item in proc_dir.iterdir():
            if not item.name.isdigit():
                continue
            try:
                raw = (item / "stat").read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            name = raw[raw.find("(") + 1:raw.rfind(")")]
            fields = raw[raw.rfind(")") + 2:].split()
            if len(fields) > 1:
                table[int(item.name)] = (int(fields[1]), name)
        return table
    try:
        output = subprocess.run(["ps", "-A", "-o", "pid=,ppid=,comm="], capture_output=True,
                                text=True, timeout=5, check=True).stdout
    except (OSError, subprocess.SubprocessError):
        return table
    for line in output.splitlines():
        parts = line.split(None, 2)
        if len(parts) == 3 and parts[0].isdigit() and parts[1].isdigit():
            table[int(parts[0])] = (int(parts[1]), parts[2])
    return table


def observe_executor(start_pid: Optional[int] = None, max_depth: int = 10) -> dict[str, Any]:
    """Find the nearest agent ancestor of ``start_pid`` through the OS process table.

    The walk stops when a parent PID no longer exists or was created after its
    child (PID reuse). Launchers and shells are skipped; the first known agent
    wins. Without a known agent the first non-launcher ancestor is reported
    with kind ``unknown``. ``verified`` is true only when the chosen process
    has an OS creation time.
    """
    current = os.getpid() if start_pid is None else int(start_pid)
    table = _process_table()
    child_created = creation_time_ns(current)
    chain: list[str] = []
    fallback: Optional[dict[str, Any]] = None
    chosen: Optional[dict[str, Any]] = None
    for _ in range(max_depth):
        entry = table.get(current)
        if not entry:
            break
        parent = entry[0]
        if parent <= 0 or parent == current or parent not in table:
            break
        parent_created = creation_time_ns(parent)
        if not parent_created or (child_created and parent_created > child_created):
            break
        stem = _stem(table[parent][1])
        chain.append(stem)
        candidate = {"pid": parent, "create_time_ns": parent_created, "name": stem}
        kind = EXECUTOR_KINDS.get(stem)
        if kind:
            chosen = {**candidate, "kind": kind}
            break
        if fallback is None and stem not in _LAUNCHERS:
            fallback = {**candidate, "kind": "unknown"}
        current, child_created = parent, parent_created
    result = chosen or fallback or {"pid": None, "create_time_ns": None, "name": None, "kind": "unknown"}
    result["verified"] = bool(result.get("pid") and result.get("create_time_ns"))
    result["chain"] = chain
    return result


def _executor_alive(pid: Optional[int], create_ns: Optional[int]) -> bool:
    """True only while the bound process runs with the same creation time.

    Creation time alone is not enough: on Windows a terminated process still
    answers GetProcessTimes while any handle to it stays open, so the Core's
    ``is_running`` check (creation time plus exit state) is reused here.
    """
    if not pid or not create_ns:
        return False
    from .process import PosixProcessController, WindowsProcessController

    controller = WindowsProcessController if os.name == "nt" else PosixProcessController
    try:
        return bool(controller.is_running(int(pid), int(create_ns)))
    except OSError:
        return False


def params_digest(tool: str, params: dict[str, Any]) -> str:
    canonical = json.dumps({"tool": tool, "parameters": params}, sort_keys=True,
                           ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Supervisor operations
# ---------------------------------------------------------------------------

def open_session(
    store: Any,
    *,
    task_id: str,
    revision: int,
    purpose: str,
    executor_kind: str,
    tools: Optional[list[str]] = None,
    ttl_seconds: float = 3600.0,
    max_calls: int = 200,
) -> dict[str, Any]:
    """Open a bridge session for one task revision. Returns only public data."""
    require_enabled()
    if os.environ.get("AI_COORDINATOR_ROLE") == "worker":
        raise BridgeError("worker_forbidden", "Workers subordinados nao podem abrir sessoes da ponte")
    if executor_kind not in EXPECTED_KINDS:
        raise BridgeError("invalid_executor_kind", f"executor_kind deve ser um de {EXPECTED_KINDS}")
    purpose = str(purpose or "").strip()
    if not 1 <= len(purpose) <= 200:
        raise BridgeError("invalid_purpose", "A finalidade deve ter de 1 a 200 caracteres")
    selected = list(dict.fromkeys(tools or DEFAULT_TOOLS))
    if not selected or any(tool not in SESSION_TOOLS for tool in selected):
        raise BridgeError("invalid_tools", f"Ferramentas permitidas: {SESSION_TOOLS}")
    ttl = float(ttl_seconds)
    if not 1 <= ttl <= MAX_SESSION_TTL:
        raise BridgeError("invalid_ttl", f"TTL deve estar entre 1 e {MAX_SESSION_TTL} segundos")
    if not 1 <= int(max_calls) <= MAX_SESSION_CALLS:
        raise BridgeError("invalid_budget", f"max_calls deve estar entre 1 e {MAX_SESSION_CALLS}")
    task = store.task(task_id)
    if int(task["revision"]) != int(revision):
        raise BridgeError("stale_revision",
                          f"Revisao {revision} difere da revisao atual {task['revision']} da tarefa")
    project_root = Path(task["project"]).resolve()
    if not project_root.is_dir():
        raise BridgeError("project_missing", f"Projeto da tarefa inexistente: {project_root}")
    ensure_schema(store.db)
    session_id = uuid.uuid4().hex
    now = time.time()
    opener = observe_executor()
    with store._lock:
        store.db.execute(
            """INSERT INTO bridge_sessions (session_id, task_id, revision, purpose, project_root,
               tools_json, expected_executor, created_at, expires_at, max_calls, state, opened_by_json)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'open', ?)""",
            (session_id, task["id"], int(revision), purpose, str(project_root), json.dumps(selected),
             executor_kind, now, now + ttl, int(max_calls),
             json.dumps({"kind": opener["kind"], "chain": opener["chain"]})),
        )
        store.db.commit()
    return session_status(store, session_id)


def _session_row(store: Any, session_id: str) -> dict[str, Any]:
    if not isinstance(session_id, str) or not _HEX32.fullmatch(session_id):
        raise BridgeError("invalid_session", "Identificador de sessao invalido")
    ensure_schema(store.db)
    row = store.db.execute("SELECT * FROM bridge_sessions WHERE session_id=?", (session_id,)).fetchone()
    if row is None:
        raise BridgeError("unknown_session", "Sessao da ponte inexistente")
    keys = [d[0] for d in store.db.execute("SELECT * FROM bridge_sessions LIMIT 0").description]
    return dict(zip(keys, row))


def session_status(store: Any, session_id: str) -> dict[str, Any]:
    row = _session_row(store, session_id)
    task = store.task(row["task_id"])
    now = time.time()
    state = row["state"]
    if state in ("open", "bound") and now >= row["expires_at"]:
        state = "expired"
    return {
        "contract": BRIDGE_CONTRACT,
        "session_id": row["session_id"],
        "task_id": row["task_id"],
        "revision": row["revision"],
        "task_revision_now": task["revision"],
        "revision_current": int(task["revision"]) == int(row["revision"]),
        "purpose": row["purpose"],
        "project_root": row["project_root"],
        "tools": json.loads(row["tools_json"]),
        "expected_executor": row["expected_executor"],
        "state": state,
        "epoch": row["epoch"],
        "expires_in_seconds": max(0, int(row["expires_at"] - now)),
        "calls_made": row["calls_made"],
        "max_calls": row["max_calls"],
        "executor": None if row["executor_pid"] is None else {
            "kind": row["executor_kind"], "pid": row["executor_pid"],
            "create_time_ns": row["executor_create_ns"],
            "chain": json.loads(row["executor_chain_json"] or "[]"),
            "alive": _executor_alive(row["executor_pid"], row["executor_create_ns"]),
        },
        "closed_reason": row["closed_reason"],
    }


def revoke_session(store: Any, session_id: str, reason: str = "revoked_by_supervisor") -> dict[str, Any]:
    row = _session_row(store, session_id)
    with store._lock:
        store.db.execute(
            "UPDATE bridge_sessions SET state='revoked', closed_reason=? WHERE session_id=?",
            (str(reason)[:200], session_id),
        )
        store.db.commit()
    if row["server_token_id"]:
        store.tool_broker.token_manager.revoke_token(row["server_token_id"], reason="bridge_session_revoked")
    return session_status(store, session_id)


def list_operations(store: Any, session_id: str, limit: int = 50) -> list[dict[str, Any]]:
    _session_row(store, session_id)
    rows = store.db.execute(
        """SELECT operation_id, epoch, operation_key, tool, params_digest, planned_correlations_json,
                  state, receipt_json, created_at, finished_at
           FROM bridge_operations WHERE session_id=? ORDER BY created_at DESC LIMIT ?""",
        (session_id, max(1, min(int(limit), 500))),
    ).fetchall()
    keys = ("operation_id", "epoch", "operation_key", "tool", "params_digest", "planned_correlations",
            "state", "receipt", "created_at", "finished_at")
    items = []
    for row in rows:
        item = dict(zip(keys, row))
        item["planned_correlations"] = json.loads(item["planned_correlations"])
        item["receipt"] = json.loads(item["receipt"]) if item["receipt"] else None
        items.append(item)
    return items


def audit_pairs(store: Any, correlation_ids: list[str]) -> dict[str, list[dict[str, Any]]]:
    """Return broker audit rows for each correlation ID, oldest first."""
    found: dict[str, list[dict[str, Any]]] = {cid: [] for cid in correlation_ids}
    if not correlation_ids:
        return found
    marks = ",".join("?" for _ in correlation_ids)
    rows = store.db.execute(
        f"""SELECT id, correlation_id, task_id, run_id, caller_pid, tool_name, decision
            FROM tool_broker_audit WHERE correlation_id IN ({marks}) ORDER BY id""",
        list(correlation_ids),
    ).fetchall()
    for audit_id, cid, task_id, run_id, pid, tool, decision in rows:
        found[cid].append({"audit_id": audit_id, "task_id": task_id, "run_id": run_id,
                           "caller_pid": pid, "tool": tool, "decision": decision})
    return found


def reconcile_session(store: Any, session_id: str) -> dict[str, Any]:
    """Resolve operations left in ``requested`` from the broker audit, without re-executing."""
    _session_row(store, session_id)
    pending = store.db.execute(
        "SELECT operation_id, planned_correlations_json FROM bridge_operations "
        "WHERE session_id=? AND state='requested'", (session_id,),
    ).fetchall()
    resolved = []
    for operation_id, planned_json in pending:
        planned = json.loads(planned_json)
        audit = audit_pairs(store, planned)
        steps = {cid: _step_state(rows) for cid, rows in audit.items()}
        if all(state == "completed" for state in steps.values()):
            state = "completed_unacknowledged"
        elif all(state == "not_started" for state in steps.values()):
            state = "not_started"
        else:
            state = "indeterminate"
        with store._lock:
            store.db.execute(
                "UPDATE bridge_operations SET state=?, finished_at=?, receipt_json=? "
                "WHERE operation_id=? AND state='requested'",
                (state, time.time(), json.dumps({"reconciled": True, "steps": steps}), operation_id),
            )
            store.db.commit()
        resolved.append({"operation_id": operation_id, "state": state, "steps": steps})
    return {"session_id": session_id, "reconciled": resolved}


def _step_state(rows: list[dict[str, Any]]) -> str:
    decisions = [row["decision"] for row in rows]
    if decisions == ["allowed", "completed"]:
        return "completed"
    if not decisions:
        return "not_started"
    if decisions == ["allowed"]:
        return "indeterminate"
    if decisions[-1] == "error":
        return "error"
    return "denied" if "allowed" not in decisions else "indeterminate"


# ---------------------------------------------------------------------------
# Runtime used by the MCP server and by one-shot CLI calls
# ---------------------------------------------------------------------------

class BridgeRuntime:
    """Serve one bridge session from the current process."""

    def __init__(
        self,
        store: Any,
        session_id: str,
        *,
        role: str = "mcp",
        observe: Callable[[], dict[str, Any]] = observe_executor,
        receipt_mode: str = "full",
    ):
        require_enabled()
        if role not in ("mcp", "cli"):
            raise ValueError("role deve ser mcp ou cli")
        if receipt_mode not in RECEIPT_MODES:
            raise ValueError(f"receipt_mode deve ser um de {RECEIPT_MODES}")
        self.receipt_mode = receipt_mode
        self.store = store
        self.session_id = session_id
        self.role = role
        self._observe = observe
        self._lock = threading.RLock()
        self._token: Optional[str] = None
        self.token_id: Optional[str] = None
        self.epoch: Optional[int] = None
        self.run_id: Optional[str] = None
        self.executor: Optional[dict[str, Any]] = None
        self._identity_pass: Optional[str] = None
        self.oracle = InvariantOracle(trusted_verifiers={VERIFIER}, run_lookup=self._oracle_lookup)
        _session_row(store, session_id)

    # -- attach -------------------------------------------------------------
    def attach(self) -> dict[str, Any]:
        with self._lock:
            row = _session_row(self.store, self.session_id)
            self._check_session_open(row)
            observed = self._observe()
            if not observed.get("verified"):
                raise BridgeError("identity_unknown",
                                  "Identidade do executor indeterminada; nenhuma capacidade concedida")
            expected = row["expected_executor"]
            if expected != "any" and observed["kind"] != expected:
                raise BridgeError("executor_kind_mismatch",
                                  f"Executor observado '{observed['kind']}' difere do esperado '{expected}'")
            if row["executor_pid"] is not None and (
                int(row["executor_pid"]) != int(observed["pid"])
                or abs(int(row["executor_create_ns"]) - int(observed["create_time_ns"])) > 2_000_000_000
            ):
                raise BridgeError("executor_mismatch",
                                  "Sessao vinculada a outro processo executor; abra uma nova sessao")
            new_epoch = row["epoch"] + 1 if (self.role == "mcp" or row["epoch"] == 0) else row["epoch"]
            own_pid = os.getpid()
            own_created = creation_time_ns(own_pid)
            if not own_created:
                raise BridgeError("identity_unknown", "Identidade do processo da ponte indeterminada")
            with self.store._lock:
                cursor = self.store.db.execute(
                    """UPDATE bridge_sessions SET state='bound', epoch=?, executor_kind=?, executor_pid=?,
                       executor_create_ns=?, executor_chain_json=?
                       WHERE session_id=? AND epoch=? AND state IN ('open','bound')""",
                    (new_epoch, observed["kind"], int(observed["pid"]), int(observed["create_time_ns"]),
                     json.dumps(observed.get("chain", [])), self.session_id, row["epoch"]),
                )
                self.store.db.commit()
            if cursor.rowcount != 1:
                raise BridgeError("attach_conflict", "Outro processo alterou a sessao durante o vinculo")
            broker_tools = self._broker_tools(json.loads(row["tools_json"]))
            remaining_ttl = row["expires_at"] - time.time()
            ttl = min(remaining_ttl, MCP_TOKEN_TTL if self.role == "mcp" else CLI_TOKEN_TTL)
            remaining_calls = row["max_calls"] - row["calls_made"]
            self.run_id = (f"bridge-{self.session_id[:12]}-e{new_epoch}" if self.role == "mcp"
                           else f"bridge-{self.session_id[:12]}-e{new_epoch}-cli{own_pid}")
            token = self.store.tool_broker.token_manager.issue_token(
                row["task_id"], self.run_id, own_pid, row["project_root"], broker_tools,
                worker_create_time_ns=own_created, ttl_seconds=max(1.0, ttl),
                max_calls=max(1, remaining_calls),
            )
            token_id = token[4:].partition("_")[0]
            if self.role == "mcp":
                previous = row["server_token_id"]
                with self.store._lock:
                    self.store.db.execute(
                        "UPDATE bridge_sessions SET server_pid=?, server_create_ns=?, server_token_id=? "
                        "WHERE session_id=? AND epoch=?",
                        (own_pid, own_created, token_id, self.session_id, new_epoch),
                    )
                    self.store.db.commit()
                if previous:
                    self.store.tool_broker.token_manager.revoke_token(previous, reason="fenced_by_new_epoch")
            self._token, self.token_id, self.epoch = token, token_id, new_epoch
            self.executor = {k: observed.get(k) for k in ("kind", "pid", "create_time_ns", "name", "chain")}
            return self.capabilities()

    @staticmethod
    def _broker_tools(session_tools: list[str]) -> list[str]:
        tools = [tool for tool in session_tools if tool != BATCH_TOOL]
        return tools

    def _check_session_open(self, row: dict[str, Any]) -> None:
        if row["state"] == "revoked":
            raise BridgeError("session_revoked", "Sessao da ponte revogada")
        if row["state"] not in ("open", "bound"):
            raise BridgeError("session_closed", f"Sessao da ponte em estado {row['state']}")
        if time.time() >= row["expires_at"]:
            raise BridgeError("session_expired", "Sessao da ponte expirada")

    def capabilities(self) -> dict[str, Any]:
        status = session_status(self.store, self.session_id)
        return {
            **status,
            "role": self.role,
            "attached_epoch": self.epoch,
            "capability_id": self.token_id,
            "mediation": "cooperative",
            "coverage_note": ("Somente chamadas a estas ferramentas passam pelo Coordinator; "
                              "ferramentas nativas do agente nao sao observadas por esta ponte."),
        }

    # -- call ---------------------------------------------------------------
    def call(self, tool: str, params: dict[str, Any], operation_key: Optional[str] = None) -> dict[str, Any]:
        with self._lock:
            if self._token is None:
                self.attach()
            return self._call(tool, params, operation_key)

    def _call(self, tool: str, params: dict[str, Any], operation_key: Optional[str]) -> dict[str, Any]:
        row = _session_row(self.store, self.session_id)
        session_tools = json.loads(row["tools_json"])
        if tool not in session_tools:
            raise BridgeError("tool_not_in_session", f"Ferramenta '{tool}' fora do escopo da sessao")
        if not isinstance(params, dict):
            raise BridgeError("invalid_parameters", "Parametros devem ser um objeto")
        if operation_key is not None and not _OPERATION_KEY.fullmatch(str(operation_key)):
            raise BridgeError("invalid_operation_key", "operation_key deve ter 1 a 64 caracteres [A-Za-z0-9_.:-]")
        steps, batch_options = self._plan(tool, params, session_tools)
        digest = params_digest(tool, params)

        if operation_key is not None:
            previous = self.store.db.execute(
                "SELECT operation_id, params_digest, state, receipt_json FROM bridge_operations "
                "WHERE session_id=? AND operation_key=?", (self.session_id, operation_key),
            ).fetchone()
            if previous is not None:
                if previous[1] != digest:
                    raise BridgeError("operation_key_conflict",
                                      "operation_key ja usada com outros parametros nesta sessao")
                return {"status": "already_recorded", "operation_id": previous[0], "state": previous[2],
                        "receipt": json.loads(previous[3]) if previous[3] else None,
                        "note": "Operacao nao reexecutada. Use nova operation_key para ler novamente."}

        # 1. Session gate: state, epoch fencing, expiry and atomic budget.
        cost = len(steps)
        with self.store._lock:
            cursor = self.store.db.execute(
                """UPDATE bridge_sessions SET calls_made = calls_made + ?
                   WHERE session_id=? AND state='bound' AND epoch=? AND expires_at > ?
                     AND calls_made + ? <= max_calls""",
                (cost, self.session_id, self.epoch, time.time(), cost),
            )
            self.store.db.commit()
        if cursor.rowcount != 1:
            row = _session_row(self.store, self.session_id)
            self._check_session_open(row)
            if row["epoch"] != self.epoch:
                raise BridgeError("epoch_fenced", "Outra instancia assumiu a sessao; esta capacidade foi cercada")
            raise BridgeError("session_budget_exhausted", "Orcamento de chamadas da sessao esgotado")

        # 2. Executor identity must still be the bound process.
        identity_ok = _executor_alive(row["executor_pid"], row["executor_create_ns"])
        operation_id = uuid.uuid4().hex
        self._identity_pass = operation_id if identity_ok else None

        # 3. Oracle preflight pinned to task, revision and this operation.
        oracle = self._preflight(row, operation_id)
        if not identity_ok or oracle["status"] != InvariantStatus.PASS or not oracle["verified"]:
            self._record(operation_id, operation_key, tool, digest, [], "denied",
                         {"reason": "executor_identity" if not identity_ok else "oracle", "oracle": oracle})
            raise BridgeError("executor_identity_lost" if not identity_ok else "oracle_" + oracle["status"],
                              "Preflight negou a operacao; identidade ou evidencia ausente")

        # 4. Pre-register correlation IDs, then dispatch through the broker.
        planned = [f"{operation_id[:16]}-{index:02d}" for index in range(len(steps))]
        self._record(operation_id, operation_key, tool, digest, planned, "requested", None)
        broker = self.store.tool_broker
        started = time.perf_counter()
        try:
            if tool == BATCH_TOOL:
                outcome = broker.execute_read_batch(
                    self._token, steps, caller_pid=os.getpid(), correlation_ids=planned, **batch_options)
                completed = outcome["completed"]
                status = outcome["status"]
            else:
                single = broker.execute(self._token, tool, params, caller_pid=os.getpid(),
                                        correlation_id=planned[0])
                completed, status, outcome = [single], "success", single
        except ToolBrokerError as error:
            receipt = self._receipt(row, operation_id, operation_key, tool, params, digest, planned, oracle,
                                    started, status="denied", error=type(error).__name__)
            self._finish(operation_id, "denied", receipt)
            raise BridgeError("broker_denied", f"{type(error).__name__}: {error}") from error
        except (OSError, ValueError) as error:
            receipt = self._receipt(row, operation_id, operation_key, tool, params, digest, planned, oracle,
                                    started, status="failed", error=type(error).__name__)
            self._finish(operation_id, "failed", receipt)
            raise BridgeError("operation_failed", f"{type(error).__name__}: {error}") from error

        receipt = self._receipt(row, operation_id, operation_key, tool, params, digest, planned, oracle,
                                started, status=status)
        final_state = {"success": "completed", "partial": "partial", "failed": "failed"}[status]
        if status == "success" and not receipt["completion"]["verified"]:
            final_state = "indeterminate"
        self._finish(operation_id, final_state, receipt)
        response: dict[str, Any] = {"status": status, "receipt": self._visible_receipt(receipt)}
        if tool == BATCH_TOOL:
            response["steps"] = [
                {"correlation_id": item["correlation_id"],
                 **({"result": item["result"]} if "result" in item else
                    {"result_withheld": True, "result_bytes": item.get("result_bytes")})}
                for item in completed
            ]
            for key in ("failed_index", "stopped_index", "reason", "error", "total_bytes"):
                if key in outcome:
                    response[key] = outcome[key]
        else:
            response["result"] = outcome["result"]
        return response

    def _visible_receipt(self, receipt: dict[str, Any]) -> dict[str, Any]:
        """Receipt returned to the agent. The full receipt is always stored in the Core."""
        if self.receipt_mode == "full":
            return receipt
        return {"operation_id": receipt["operation_id"], "verified": receipt["completion"]["verified"],
                "steps": len(receipt["completion"]["steps"])}

    def _plan(self, tool: str, params: dict[str, Any], session_tools: list[str]) -> tuple[list[dict], dict]:
        if tool != BATCH_TOOL:
            return [{"tool": tool, "parameters": params}], {}
        allowed = {"steps", "max_total_bytes", "deadline_seconds"}
        if set(params) - allowed or "steps" not in params:
            raise BridgeError("invalid_parameters", "read_batch aceita steps, max_total_bytes e deadline_seconds")
        steps = params["steps"]
        if not isinstance(steps, list) or not 1 <= len(steps) <= 8:
            raise BridgeError("invalid_parameters", "O lote deve conter de 1 a 8 operacoes")
        for step in steps:
            if not isinstance(step, dict) or set(step) != {"tool", "parameters"}:
                raise BridgeError("invalid_parameters", "Cada operacao deve conter apenas tool e parameters")
            if step["tool"] not in READ_BATCH_TOOLS or step["tool"] not in session_tools:
                raise BridgeError("tool_not_in_session", f"Etapa '{step['tool']}' fora do escopo da sessao")
        options = {"max_total_bytes": int(params.get("max_total_bytes", READ_BATCH_DEFAULT_BYTES))}
        if not 1 <= options["max_total_bytes"] <= READ_BATCH_MAX_BYTES:
            raise BridgeError("invalid_parameters", f"max_total_bytes deve estar entre 1 e {READ_BATCH_MAX_BYTES}")
        if params.get("deadline_seconds") is not None:
            options["deadline_seconds"] = float(params["deadline_seconds"])
        return steps, options

    def _oracle_lookup(self, task_id: str, run_id: str) -> Optional[dict[str, Any]]:
        if self._identity_pass and run_id == self._identity_pass:
            return {"status": "complete", "exit_code": 0}
        return None

    def _preflight(self, row: dict[str, Any], operation_id: str) -> dict[str, Any]:
        invariant = InvariantDefinition(
            id="bridge-executor-identity", task_id=row["task_id"],
            description="Operacao da ponte executada pelo processo vinculado a sessao",
            require_authenticity_proof=True,
        )
        evidence = None
        if self._identity_pass == operation_id:
            token = self.oracle.issue_evidence_token(row["task_id"], int(row["revision"]), invariant.id,
                                                     VERIFIER, run_id=operation_id)
            evidence = InvariantEvidence(source=VERIFIER, run_id=operation_id, exit_code=0,
                                         verification_token=token)
        decision = self.oracle.evaluate(row["task_id"], int(row["revision"]), invariant, evidence)
        return {"status": decision.status, "verified": bool(decision.verified), "evaluation_id": decision.id}

    def _record(self, operation_id: str, operation_key: Optional[str], tool: str, digest: str,
                planned: list[str], state: str, receipt: Optional[dict[str, Any]]) -> None:
        with self.store._lock:
            self.store.db.execute(
                """INSERT INTO bridge_operations (operation_id, session_id, epoch, operation_key, tool,
                   params_digest, planned_correlations_json, state, receipt_json, created_at, finished_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (operation_id, self.session_id, self.epoch, operation_key, tool, digest, json.dumps(planned),
                 state, json.dumps(receipt) if receipt else None, time.time(),
                 None if state == "requested" else time.time()),
            )
            self.store.db.commit()

    def _finish(self, operation_id: str, state: str, receipt: dict[str, Any]) -> None:
        with self.store._lock:
            self.store.db.execute(
                "UPDATE bridge_operations SET state=?, receipt_json=?, finished_at=? WHERE operation_id=?",
                (state, json.dumps(receipt), time.time(), operation_id),
            )
            self.store.db.commit()

    def _receipt(self, row, operation_id, operation_key, tool, params, digest, planned, oracle, started,
                 *, status, error=None) -> dict[str, Any]:
        audit = audit_pairs(self.store, planned)
        own_pid = os.getpid()
        steps = []
        for cid in planned:
            rows = audit[cid]
            consistent = all(r["task_id"] == row["task_id"] and r["run_id"] == self.run_id
                             and r["caller_pid"] == own_pid for r in rows)
            state = _step_state(rows) if consistent else "inconsistent"
            steps.append({"correlation_id": cid, "state": state,
                          "audit_ids": [r["audit_id"] for r in rows],
                          "tool": rows[0]["tool"] if rows else None})
        executed = [s for s in steps if s["state"] != "not_started"]
        verified = bool(executed) and all(s["state"] == "completed" for s in executed)
        return {
            "contract": BRIDGE_CONTRACT,
            "operation_id": operation_id,
            "operation_key": operation_key,
            "session_id": self.session_id,
            "task_id": row["task_id"],
            "revision": row["revision"],
            "purpose": row["purpose"],
            "executor": {**(self.executor or {}), "verified": True},
            "bridge_process": {"pid": own_pid, "role": self.role},
            "tool": tool,
            "parameters": params,
            "params_digest": digest,
            "capability": {"id": self.token_id, "epoch": self.epoch, "run_id": self.run_id},
            "oracle": oracle,
            "status": status,
            "error": error,
            "completion": {"verified": verified, "steps": steps},
            "duration_ms": round((time.perf_counter() - started) * 1000.0, 3),
        }


def runtime_from_env(store: Any) -> BridgeRuntime:
    session_id = os.environ.get(SESSION_ENV, "").strip()
    if not session_id:
        raise BridgeError("no_session", f"Defina {SESSION_ENV} com o identificador da sessao da ponte")
    mode = os.environ.get(RECEIPT_ENV, "full").strip() or "full"
    if mode not in RECEIPT_MODES:
        raise BridgeError("invalid_receipt_mode", f"{RECEIPT_ENV} deve ser um de {RECEIPT_MODES}")
    return BridgeRuntime(store, session_id, role="mcp", receipt_mode=mode)


def safe_error(error: BaseException) -> dict[str, Any]:
    if isinstance(error, BridgeError):
        return error.to_dict()
    return {"status": "denied", "code": "internal_error", "message": type(error).__name__}


__all__ = [
    "BRIDGE_CONTRACT", "BridgeError", "BridgeRuntime", "DEFAULT_TOOLS", "FEATURE_FLAG", "SESSION_ENV",
    "audit_pairs", "enabled", "list_operations", "observe_executor", "open_session", "reconcile_session",
    "revoke_session", "runtime_from_env", "safe_error", "session_status",
]
