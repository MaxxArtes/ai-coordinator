"""Aplica o protótipo P-A46 (material privado) a uma cópia de tool_broker.py. Uso: apply_pa46.py ARQUIVO"""
import sys
p = sys.argv[1]; s = open(p).read()
def rep(old, new, count=1):
    global s
    assert s.count(old) == count, (old[:60], s.count(old)); s = s.replace(old, new)
rep('''class BrokerRateLimitExceededError(ToolBrokerError):
    """Raised when worker exceeds allowed tool call count or payload size."""
    pass
''', '''class BrokerRateLimitExceededError(ToolBrokerError):
    """Raised when worker exceeds allowed tool call count or payload size."""
    pass


class MailboxRequestTooLargeError(ToolBrokerError):
    """P-A46: a mailbox request file is larger than the broker reads."""
    pass


# P-A46: bounds for the mailbox and for human approvals
MAILBOX_REQUEST_MAX_BYTES = 1_048_576
APPROVAL_TTL_SECONDS = 3600.0
APPROVAL_PENDING_MAX_PER_TASK = 20


def _approval_digest(tool_name: str, parameters: Any) -> str:
    return hashlib.sha256(json.dumps([tool_name, parameters], sort_keys=True).encode("utf-8")).hexdigest()
''')
rep('''        if tool_def.policy_mode == ToolPolicyMode.REQUIRES_APPROVAL:
            duration_ms = (time.monotonic() - start_time) * 1000.0
            approval_id = uuid.uuid4().hex[:16]
            self.pending_approvals[approval_id] = {
                "approval_id": approval_id,
                "task_id": task_id,
                "run_id": run_id,
                "tool_name": tool_name,
                "parameters": parameters,
                "created_at": iso_time,
                "status": "pending",
            }
''', '''        # P-A46: an oversized payload falls through to the size check below instead of being
        # stored; an approved, unexpired, unused approval for this exact call is spent once.
        if (
            tool_def.policy_mode == ToolPolicyMode.REQUIRES_APPROVAL
            and len(json.dumps(parameters)) <= tool_def.max_payload_bytes
            and not self._consume_approval(task_id, run_id, tool_name, parameters)
        ):
            duration_ms = (time.monotonic() - start_time) * 1000.0
            with self._lock:
                self._prune_approvals()
                open_for_task = sum(
                    1 for a in self.pending_approvals.values() if a["task_id"] == task_id and a["status"] == "pending"
                )
                if open_for_task >= APPROVAL_PENDING_MAX_PER_TASK:
                    msg = f"Limite de aprovacoes pendentes da tarefa ({APPROVAL_PENDING_MAX_PER_TASK}) atingido"
                    self._record_audit(
                        correlation_id=correlation_id,
                        timestamp=iso_time,
                        task_id=task_id,
                        run_id=run_id,
                        caller_pid=caller_pid,
                        tool_name=tool_name,
                        decision="rate_limited",
                        duration_ms=duration_ms,
                        parameters_summary=param_summary,
                        error=msg,
                    )
                    raise BrokerRateLimitExceededError(msg)
                approval_id = uuid.uuid4().hex[:16]
                self.pending_approvals[approval_id] = {
                    "approval_id": approval_id,
                    "task_id": task_id,
                    "run_id": run_id,
                    "tool_name": tool_name,
                    "parameters": parameters,
                    "digest": _approval_digest(tool_name, parameters),
                    "created_at": iso_time,
                    "expires_monotonic": time.monotonic() + APPROVAL_TTL_SECONDS,
                    "status": "pending",
                }
''')
rep('''        req = self.pending_approvals.get(approval_id)
        if not req:
            return False
        req["status"] = "approved"
        req["approved_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        return True
''', '''        with self._lock:
            self._prune_approvals()
            req = self.pending_approvals.get(approval_id)
            # P-A46: only a pending, unexpired request can be approved, once
            if not req or req["status"] != "pending":
                return False
            req["status"] = "approved"
            req["approved_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            return True

    def _prune_approvals(self) -> None:
        """P-A46: drop expired and spent approvals so the table stays bounded."""
        now = time.monotonic()
        for key in [k for k, a in self.pending_approvals.items()
                    if a.get("status") == "consumed" or a.get("expires_monotonic", now + 1) <= now]:
            del self.pending_approvals[key]

    def _consume_approval(self, task_id: str, run_id: str, tool_name: str, parameters: Any) -> bool:
        """P-A46: spend one approved approval bound to this task, run, tool and exact parameters."""
        digest = _approval_digest(tool_name, parameters)
        with self._lock:
            self._prune_approvals()
            for req in self.pending_approvals.values():
                if (req["status"] == "approved" and req["task_id"] == task_id and req["run_id"] == run_id
                        and req["tool_name"] == tool_name and req.get("digest") == digest):
                    req["status"] = "consumed"
                    return True
        return False
''')
rep('''                        r_fd = os.open(req_name, req_open_flags, dir_fd=pinned_req.dir_fd)
                        try:
                            with os.fdopen(r_fd, "rb") as rf:
                                raw = rf.read().decode("utf-8")
''', '''                        r_fd = os.open(req_name, req_open_flags, dir_fd=pinned_req.dir_fd)
                        try:
                            with os.fdopen(r_fd, "rb") as rf:
                                # P-A46: never read more than the cap, whatever the file claims
                                data = rf.read(MAILBOX_REQUEST_MAX_BYTES + 1)
                                if len(data) > MAILBOX_REQUEST_MAX_BYTES:
                                    raise MailboxRequestTooLargeError(
                                        f"Requisicao da mailbox maior que {MAILBOX_REQUEST_MAX_BYTES} bytes"
                                    )
                                raw = data.decode("utf-8")
''')
rep('''                        raw = req_file.read_text(encoding="utf-8")
''', '''                        with req_file.open("rb") as rf:
                            data = rf.read(MAILBOX_REQUEST_MAX_BYTES + 1)
                        if len(data) > MAILBOX_REQUEST_MAX_BYTES:
                            raise MailboxRequestTooLargeError(
                                f"Requisicao da mailbox maior que {MAILBOX_REQUEST_MAX_BYTES} bytes"
                            )
                        raw = data.decode("utf-8")
''')
open(p, "w").write(s); print("ok", p)
