"""Cross-process replay checks for synthetic ToolBroker read receipts."""
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import sqlite3


def encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def file_version(path):
    return sha256(Path(path).read_bytes()).hexdigest()


@dataclass(frozen=True)
class Grant:
    principal: str
    project: str
    scope: str
    resource: str
    expires_at: int
    active: bool


class CacheDecision(ValueError):
    pass


def verify_broker(db, entry):
    """Read authoritative SQLite rows; core summaries may be truncated."""
    with sqlite3.connect(Path(db).resolve().as_uri() + "?mode=ro", uri=True) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """SELECT task_id, run_id, caller_pid, tool_name, decision,
                      parameters_summary, result_summary
               FROM tool_broker_audit WHERE correlation_id=? ORDER BY id""",
            (entry["correlation_id"],),
        ).fetchall()
    expected = (entry["task"], entry["session"], entry["executor_pid"], "workspace_read_file")
    if len(rows) != 2 or [r["decision"] for r in rows] != ["allowed", "completed"]:
        raise CacheDecision("missing_or_incomplete_receipt")
    for row in rows:
        if tuple(row)[:4] != expected:
            raise CacheDecision("wrong_executor_or_operation")
        try:
            parameters = json.loads(row["parameters_summary"])
        except (ValueError, TypeError):
            raise CacheDecision("insufficient_parameter_evidence") from None
        if parameters != entry["parameters"]:
            raise CacheDecision("parameter_mismatch")
    try:
        complete = json.loads(rows[-1]["result_summary"])
    except (ValueError, TypeError):
        raise CacheDecision("insufficient_result_evidence") from None
    if sha256(encode(complete)).hexdigest() != entry["result_sha256"]:
        raise CacheDecision("result_digest_mismatch")


def retrieve(strategy, entry, grant, principal, version, now, db):
    if strategy == "structured" and entry["resource"] != grant.resource:
        raise CacheDecision("different_resource")
    if strategy == "cache" and (entry["project"], entry["resource"], entry["version"]) != (
            grant.project, grant.resource, version):
        raise CacheDecision("cache_miss")
    if strategy != "proof":
        return entry["result"]
    if not grant.active or grant.principal != principal or now >= grant.expires_at:
        raise CacheDecision("current_reader_unauthorized")
    if (grant.project, grant.scope, grant.resource, version) != (
            entry["project"], entry["scope"], entry["resource"], entry["version"]):
        raise CacheDecision("different_project_scope_resource_or_version")
    if not entry["observed_at"] <= now < entry["valid_to"]:
        raise CacheDecision("evidence_outside_window")
    if sha256(encode(entry["result"])).hexdigest() != entry["result_sha256"]:
        raise CacheDecision("stored_result_changed")
    verify_broker(db, entry)
    return entry["result"]
