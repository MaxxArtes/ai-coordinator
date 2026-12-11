"""Experimentally attach a full-result digest to a trusted Gateway response."""
from hashlib import sha256
import hmac
import json
from pathlib import Path
import sqlite3

from prototypes.receipt_memory import CacheDecision, encode


def seal(entry, signing_key):
    """Call only at the trusted response boundary after Core completion."""
    if sha256(encode(entry["result"])).hexdigest()!=entry["result_sha256"]:
        raise CacheDecision("producer_digest_mismatch")
    binding={key:value for key,value in entry.items() if key!="result"}
    return {**entry,"signature":hmac.new(signing_key,encode(binding),sha256).hexdigest()}


def consume(entry,grant,principal,snapshot,now,database,signing_key):
    if not grant.active or grant.principal!=principal or now>=grant.expires_at:
        raise CacheDecision("current_reader_unauthorized")
    if (grant.project,grant.scope,grant.resource,snapshot)!=(
            entry["project"],entry["scope"],entry["resource"],entry["version"]):
        raise CacheDecision("different_project_scope_resource_or_version")
    if not entry["observed_at"]<=now<entry["valid_to"]:
        raise CacheDecision("evidence_outside_window")
    signature=entry.get("signature","")
    binding={key:value for key,value in entry.items() if key not in ("result","signature")}
    expected=hmac.new(signing_key,encode(binding),sha256).hexdigest()
    if not hmac.compare_digest(signature,expected):
        raise CacheDecision("signature_invalid")
    if sha256(encode(entry["result"])).hexdigest()!=entry["result_sha256"]:
        raise CacheDecision("stored_result_changed")
    with sqlite3.connect(Path(database).resolve().as_uri()+"?mode=ro",uri=True) as conn:
        rows=conn.execute("""SELECT task_id, run_id, caller_pid, tool_name, decision,
                                   result_summary
                            FROM tool_broker_audit WHERE correlation_id=? ORDER BY id""",
                          (entry["correlation_id"],)).fetchall()
    expected_identity=(entry["task"],entry["session"],entry["executor_pid"],"workspace_read_file")
    if len(rows)!=2 or [r[4] for r in rows]!=["allowed","completed"] or any(
            r[:4]!=expected_identity for r in rows):
        raise CacheDecision("broker_receipt_missing_or_mismatch")
    if rows[-1][5]!=json.dumps(entry["result"],default=str)[:500]:
        raise CacheDecision("broker_prefix_mismatch")
    return entry["result"]
