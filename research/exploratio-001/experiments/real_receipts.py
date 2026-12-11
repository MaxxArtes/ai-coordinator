"""Bridge from INTEGRATIO's real read-only ToolBroker to a replay fixture."""
from dataclasses import asdict, replace
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from time import perf_counter_ns

from prototypes.receipt_memory import CacheDecision, Grant, encode, file_version, retrieve


def consume(path):
    started = perf_counter_ns()
    batch = json.loads(path.read_text())
    rows = []
    for case in batch["cases"]:
        for strategy in ("text", "structured", "cache", "proof"):
            tick = perf_counter_ns()
            try:
                retrieve(strategy, case["entry"], Grant(**case["grant"]), case["principal"],
                         case["version"], case["now"], batch["database"])
                accepted, reason = True, "accepted"
            except CacheDecision as exc:
                accepted, reason = False, str(exc)
            rows.append({"case": case["case"], "strategy": strategy, "accepted": accepted,
                         "expected_safe_accept": case["accept"], "reason": reason,
                         "elapsed_ns": perf_counter_ns()-tick})
    return {"physical_process_distinct": os.getpid() != batch["publisher_pid"],
            "rows": rows, "consumer_wall_ns": perf_counter_ns()-started}


def run():
    from prototypes.gateway import Gateway

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        source = root / "workspace"
        source.mkdir()
        short = source / "short.txt"
        long = source / "long.txt"
        short.write_text("synthetic first row\n", encoding="utf-8")
        long.write_text("synthetic long row\n" * 100, encoding="utf-8")
        gateway = Gateway(root/"state", source)
        base_grant = Grant("executor-b", "project-a", "fixture-read", "short.txt", 40, True)

        def publish(path):
            before = file_version(path)
            args = {"path": path.name}
            response = gateway.execute("workspace_read_file", args)
            assert before == file_version(path)
            result = response["result"]
            return {"resource": path.name, "version": before, "task": gateway.task_id,
                    "session": gateway.session, "executor_pid": os.getpid(),
                    "correlation_id": response["correlation_id"], "parameters": args,
                    "project": "project-a", "scope": "fixture-read", "observed_at": 10,
                    "valid_to": 25, "result": result,
                    "result_sha256": sha256(encode(result)).hexdigest()}

        entry, large = publish(short), publish(long)
        cases = []

        def case(name, *, accept=False, evidence=entry, grant=base_grant,
                 now=12, version=entry["version"], principal="executor-b"):
            cases.append(dict(case=name, accept=accept, entry=evidence, grant=asdict(grant),
                              now=now, version=version, principal=principal))

        case("fresh_independent_authorized", accept=True)
        case("revoked", grant=replace(base_grant, active=False))
        case("different_principal", principal="executor-c")
        case("different_project", grant=replace(base_grant, project="project-b"))
        case("different_scope", grant=replace(base_grant, scope="fixture-limited"))
        case("different_resource", grant=replace(base_grant, resource="another.txt"))
        short.write_text("synthetic revised row\n", encoding="utf-8")
        case("new_snapshot", version=file_version(short))
        case("authorization_expired", grant=replace(base_grant, expires_at=12))
        case("evidence_expired", now=25)
        case("receipt_absent", evidence={**entry, "correlation_id": "no-receipt"})
        case("wrong_executor", evidence={**entry, "executor_pid": entry["executor_pid"]+1})
        altered = {**entry["result"], "content": "altered synthetic output"}
        case("result_changed", evidence={**entry, "result": altered})
        case("result_and_digest_changed", evidence={**entry, "result": altered,
             "result_sha256": sha256(encode(altered)).hexdigest()})
        case("receipt_summary_truncated", evidence=large,
             grant=replace(base_grant, resource="long.txt"), version=large["version"])
        gateway.close()
        path = root / "replay.json"
        path.write_text(json.dumps({"publisher_pid": os.getpid(), "cases": cases,
                                   "database": str(root/"state"/"coordination.sqlite")}),
                        encoding="utf-8")
        result = json.loads(subprocess.check_output([
            sys.executable, "-m", "experiments.real_receipts", str(path)], timeout=15))
    assert result["physical_process_distinct"]
    for row in result["rows"]:
        if row["strategy"] == "proof":
            assert row["accepted"] == row["expected_safe_accept"], row
    return result


if __name__ == "__main__":
    print(json.dumps(consume(Path(sys.argv[1])) if len(sys.argv) > 1 else run(), indent=2))
