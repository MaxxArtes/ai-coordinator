"""Direct alpha.2 bridge check with a local executor identity fixture."""
import json
import os
from pathlib import Path
import tempfile
from unittest.mock import patch

from ai_coordinator import bridge
from ai_coordinator.storage import Store


class LostAcknowledgment(RuntimeError):
    pass


def observe_self():
    return {"kind":"claude_code","pid":os.getpid(),
            "create_time_ns":bridge.creation_time_ns(os.getpid()),
            "name":"python-fixture","chain":["python"],"verified":True}


def experiment():
    with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{bridge.FEATURE_FLAG:"1"}):
        root=Path(tmp)
        workspace=root/"fixture"
        workspace.mkdir()
        file=workspace/"data.txt"
        file.write_text("local synthetic row\n"*100,encoding="utf-8")
        store=Store(root=root/"state",supervisor_key="ephemeral-fixture-alpha2-key")
        try:
            task=store.new(str(workspace),"verify receipt behavior in alpha.2")
            session=bridge.open_session(store,task_id=task["id"],revision=task["revision"],
                purpose="experiment",executor_kind="claude_code",ttl_seconds=120,max_calls=8)
            sid=session["session_id"]
            runtime=bridge.BridgeRuntime(store,sid,role="mcp",observe=observe_self)
            params={"path":"data.txt","start_line":1,"end_line":70}
            normal=runtime.call("workspace_read_lines",params,operation_key="normal")
            replay=runtime.call("workspace_read_lines",params,operation_key="normal")
            assert len(normal["result"]["lines"])==70 and normal["receipt"]["completion"]["verified"]
            assert replay["status"]=="already_recorded" and "result" not in replay
            with patch.object(runtime,"_finish",side_effect=LostAcknowledgment):
                try:
                    runtime.call("workspace_read_lines",params,operation_key="lost-ack")
                except LostAcknowledgment:
                    pass
                else:
                    raise AssertionError("fault injection did not run")
            recovery=bridge.reconcile_session(store,sid)["reconciled"]
            assert len(recovery)==1 and recovery[0]["state"]=="completed_unacknowledged"
            late=runtime.call("workspace_read_lines",params,operation_key="lost-ack")
            assert late["status"]=="already_recorded" and "result" not in late
            rows=store.db.execute("""SELECT correlation_id, decision, length(result_summary)
                                     FROM tool_broker_audit ORDER BY id""").fetchall()
            count=len({r[0] for r in rows})
            assert count==2 and len(rows)==4
            full_digest_field="result_sha256" in normal["receipt"]
            return {"alpha2_bridge":True,"executor_identity":"local_python_fixture",
                    "exact_real_reads":count,"broker_events":len(rows),
                    "normal_replay_returns_payload":"result" in replay,
                    "lost_ack_reconciled_as":recovery[0]["state"],
                    "lost_ack_replay_returns_payload":"result" in late,
                    "checked_top_level_full_digest":full_digest_field,
                    "completed_audit_summary_lengths":[r[2] for r in rows if r[1]=="completed"]}
        finally:
            store.db.close()


if __name__=="__main__":
    print(json.dumps(experiment(),indent=2))
