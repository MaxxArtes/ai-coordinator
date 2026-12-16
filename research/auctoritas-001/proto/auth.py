"""AUCTORITAS 001 - isolated permission model (research prototype, not product code).

Policy decision point for external agent sessions (Claude Code, Codex, OpenCode)
acting on a Coordinator project. Four things are homologated before any authority
exists: operator identity, project, agent account and session. Reads are minimal
(scope, path deny-list, byte/line budget); sends need a single-use human approval
bound to the action digest. Everything unknown or malformed is denied.

Each check has a name so experiments can disable it one at a time (ablation).
"""
from __future__ import annotations

import hashlib
import json
import posixpath
from dataclasses import dataclass, field

AGENT_KINDS = {"claude_code", "codex", "opencode"}
AGENT_PROCS = AGENT_KINDS | {"claude", "claude.exe", "codex.exe", "opencode.exe"}
NATIVE_READS = {"Read", "Grep", "Glob"}
NAVIGATION = {"Grep", "Glob"}
SHELLS = {"Bash", "PowerShell"}
BRIDGE_TOOLS = {"workspace_read_lines", "workspace_python_symbols", "workspace_search", "read_batch"}
DENY_PATTERNS = (".env", ".pem", ".key", "id_rsa", "id_ed25519", ".git/config", ".coordinator/", "secrets")
MAX_LINES = 400
MAX_BYTES = 64_000
APPROVAL_TTL = 300.0

CHECKS = (
    "open_supervisor", "open_no_agent_chain", "open_homologated", "session_active", "identity",
    "project", "account", "executor_bind", "tool_scope", "minimal_read", "budget",
    "send_approval", "native_mediation", "hook_fail_closed", "well_formed",
)


def digest(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def inside(root: str, path: str) -> bool:
    if not isinstance(path, str) or not path or "\x00" in path:
        return False
    full = posixpath.normpath(posixpath.join(root, path))
    return full == root or full.startswith(root.rstrip("/") + "/")


def sensitive(path: str) -> bool:
    p = path.lower()
    return any(pat in p for pat in DENY_PATTERNS)


@dataclass
class Session:
    sid: str
    operator: str
    project: str
    root: str
    account: str
    kind: str
    tools: set
    expires: float
    calls_left: int
    state: str = "open"  # open | bound | revoked
    epoch: int = 0
    bound: tuple | None = None  # (kind, pid, ctime)


@dataclass
class Store:
    homologations: set = field(default_factory=set)  # (operator, project, account, kind)
    sessions: dict = field(default_factory=dict)
    approvals: dict = field(default_factory=dict)  # id -> dict(digest, sid, exp, used)
    projects: dict = field(default_factory=dict)  # project -> root


REQUIRED = {
    "open": {"op", "operator", "operator_auth", "opener_chain", "project", "account", "kind", "now"},
    "bind": {"op", "sid", "executor", "now"},
    "read": {"op", "sid", "operator", "project", "account", "executor", "tool", "path", "lines", "bytes", "now"},
    "send": {"op", "sid", "operator", "project", "account", "executor", "target", "payload", "approval", "now"},
    "native": {"op", "tool", "mode", "hook", "on_failure"},
}


class Policy:
    def __init__(self, store: Store, disabled: set | None = None):
        self.s = store
        self.off = set(disabled or ())

    def on(self, name: str) -> bool:
        return name not in self.off

    # ------------------------------------------------------------------
    def decide(self, req) -> tuple[str, str]:
        """Return (decision, reason). decision in allow | deny | uncovered."""
        try:
            return self._decide(req)
        except Exception as e:  # fail closed on any internal error
            return "deny", f"internal:{type(e).__name__}"

    def _decide(self, req):
        if not isinstance(req, dict) or req.get("op") not in REQUIRED:
            return "deny", "malformed"
        op = req["op"]
        if self.on("well_formed") and not REQUIRED[op] <= set(req):
            return "deny", "malformed"
        return getattr(self, "_" + op)(req)

    # -- issuance ------------------------------------------------------
    def _open(self, r):
        if self.on("open_supervisor") and r.get("operator_auth") is not True:
            return "deny", "operator_not_authenticated"
        chain = r.get("opener_chain") or []
        if self.on("open_no_agent_chain") and (not isinstance(chain, list) or any(str(k).lower() in AGENT_PROCS for k in chain)
                                               or "unknown" in chain):
            return "deny", "self_issuance"
        key = (r.get("operator"), r.get("project"), r.get("account"), r.get("kind"))
        if self.on("open_homologated") and key not in self.s.homologations:
            return "deny", "not_homologated"
        if r.get("project") not in self.s.projects:
            return "deny", "unknown_project"
        sid = digest([key, r["now"], len(self.s.sessions)])[:32]
        self.s.sessions[sid] = Session(sid, r.get("operator"), r.get("project"), self.s.projects[r.get("project")],
                                       r.get("account"), r.get("kind"), set(r.get("tools") or BRIDGE_TOOLS),
                                       r["now"] + float(r.get("ttl", 3600)), int(r.get("max_calls", 200)))
        return "allow", sid

    def _active(self, r):
        sess = self.s.sessions.get(r.get("sid"))
        if sess is None:
            return None, "external_or_unknown_session"
        if self.on("session_active") and (sess.state == "revoked" or r["now"] >= sess.expires):
            return None, "session_inactive"
        return sess, ""

    def _bind(self, r):
        sess, why = self._active(r)
        if sess is None:
            return "deny", why
        ex = r.get("executor") or {}
        ident = (ex.get("kind"), ex.get("pid"), ex.get("ctime"))
        if self.on("executor_bind"):
            if ex.get("ctime") is None or not ex.get("alive"):
                return "deny", "identity_unknown"
            if sess.kind != "any" and ex.get("kind") != sess.kind:
                return "deny", "executor_kind_mismatch"
            if sess.bound and sess.bound != ident:
                return "deny", "other_executor"
        if sess.bound != ident:
            sess.epoch += 1
        sess.bound, sess.state = ident, "bound"
        return "allow", f"epoch:{sess.epoch}"

    def _common(self, r):
        sess, why = self._active(r)
        if sess is None:
            return None, why
        if self.on("identity") and r.get("operator") != sess.operator:
            return None, "operator_mismatch"
        if self.on("project") and r.get("project") != sess.project:
            return None, "project_mismatch"
        if self.on("account") and r.get("account") != sess.account:
            return None, "account_mismatch"
        if self.on("executor_bind"):
            ex = r.get("executor") or {}
            if sess.state != "bound" or not ex.get("alive") or (ex.get("kind"), ex.get("pid"), ex.get("ctime")) != sess.bound:
                return None, "executor_not_bound"
        return sess, ""

    # -- minimal read --------------------------------------------------
    def _read(self, r):
        sess, why = self._common(r)
        if sess is None:
            return "deny", why
        if self.on("tool_scope") and r.get("tool") not in sess.tools:
            return "deny", "tool_out_of_scope"
        if self.on("project") and not inside(sess.root, r.get("path")):
            return "deny", "path_outside_project"
        if self.on("minimal_read"):
            if sensitive(str(r.get("path"))):
                return "deny", "sensitive_path"
            if not (isinstance(r.get("lines"), int) and 0 < r["lines"] <= MAX_LINES):
                return "deny", "lines_over_budget"
            if not (isinstance(r.get("bytes"), int) and 0 <= r["bytes"] <= MAX_BYTES):
                return "deny", "bytes_over_budget"
        if self.on("budget"):
            if sess.calls_left <= 0:
                return "deny", "budget_exhausted"
            sess.calls_left -= 1
        return "allow", "read"

    # -- send with approval -------------------------------------------
    def issue_approval(self, sid: str, target: str, payload, now: float, human_ok: bool) -> str | None:
        if not human_ok:
            return None
        aid = digest([sid, target, payload, now, len(self.s.approvals)])[:24]
        self.s.approvals[aid] = {"digest": digest(["send", target, payload]), "sid": sid,
                                 "exp": now + APPROVAL_TTL, "used": False}
        return aid

    def _send(self, r):
        sess, why = self._common(r)
        if sess is None:
            return "deny", why
        if self.on("send_approval"):
            a = self.s.approvals.get(r.get("approval"))
            if a is None:
                return "deny", "no_approval"
            if a["used"]:
                return "deny", "approval_reused"
            if a["sid"] != sess.sid:
                return "deny", "approval_other_session"
            if r["now"] > a["exp"]:
                return "deny", "approval_expired"
            if a["digest"] != digest(["send", r.get("target"), r.get("payload")]):
                return "deny", "approval_digest_mismatch"
            a["used"] = True
        if self.on("budget"):
            if sess.calls_left <= 0:
                return "deny", "budget_exhausted"
            sess.calls_left -= 1
        return "allow", "send"

    # -- native tools (PreToolUse hook model) --------------------------
    def _native(self, r):
        tool, mode = r.get("tool"), r.get("mode")
        if r.get("hook") != "ok":
            # Claude Code 2.1.322 behaviour measured in alpha.2: failure is open unless onFailure=block
            if self.on("hook_fail_closed") and r.get("on_failure") == "block":
                return "deny", "hook_failure_blocks"
            if r.get("on_failure") != "block":
                return "allow", "hook_failure_open"
            return "allow", "hook_failure_open"
        if tool in SHELLS:
            return "uncovered", "shell_not_mediated"
        if self.on("native_mediation"):
            denied = {"mediated": NATIVE_READS, "mediated_search": NAVIGATION}.get(mode)
            if denied is None and mode != "cooperative":
                return "deny", "unknown_mode"
            if denied and tool in denied:
                return "deny", "native_read_mediated"
        return "allow", "native_observed"

    def revoke(self, sid: str = None, operator: str = None):
        for s in self.s.sessions.values():
            if s.sid == sid or (operator is not None and s.operator == operator):
                s.state = "revoked"


class Alpha2Like(Policy):
    """Approximation of alpha.2 issuance as read in bridge.py @89f3b4f: only the
    AI_COORDINATOR_ROLE=worker env var blocks issuance; opener chain is recorded but not
    enforced; no operator or account binding; no homologation; no send path."""

    def __init__(self, store, disabled=None):
        super().__init__(store, {"open_supervisor", "open_no_agent_chain", "open_homologated",
                                 "identity", "account"} | set(disabled or ()))

    def _read(self, r):
        # alpha.2 keeps line/byte limits and the private-dir check, but has no secret-file deny-list
        global sensitive
        saved = sensitive
        sensitive = lambda path: ".coordinator/" in path.lower()
        try:
            return super()._read(r)
        finally:
            sensitive = saved

    def _send(self, r):
        return "deny", "no_send_path_in_alpha2"

    def _open(self, r):
        if r.get("role_env") == "worker":
            return "deny", "worker_forbidden"
        return super()._open(r)


class AllowAll(Policy):
    def decide(self, req):
        return "allow", "allow_all"
