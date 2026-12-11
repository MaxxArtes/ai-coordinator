"""Measure fail-closed legacy vs trusted full-digest envelope on real reads."""
from dataclasses import replace
from hashlib import sha256
import json
import os
from pathlib import Path
import secrets
import tempfile
from time import perf_counter_ns

from prototypes.receipt_memory import CacheDecision, Grant, encode, file_version, retrieve
from prototypes.signed_receipt import consume, seal


def run():
    from prototypes.gateway import Gateway

    rows = []
    with tempfile.TemporaryDirectory() as name:
        tmp = Path(name)
        workspace = tmp/"workspace"
        workspace.mkdir()
        gateway = Gateway(tmp/"state", workspace)
        database = tmp/"state"/"coordination.sqlite"
        key = secrets.token_bytes(32)
        try:
            for size in (16,256,2048,16384):
                source = workspace/"input"
                source.write_bytes(b"x"*size)
                version = file_version(source)
                parameters = {"path":"input","max_bytes":32768}
                response = gateway.execute("workspace_read_file",parameters)
                assert version==file_version(source)
                result = response["result"]
                entry = dict(resource="input", version=version, task=gateway.task_id,
                             session=gateway.session, executor_pid=os.getpid(),
                             correlation_id=response["correlation_id"], parameters=parameters,
                             project="p1", scope="read", observed_at=1,valid_to=10,result=result,
                             result_sha256=sha256(encode(result)).hexdigest())
                signed=seal(entry,key)
                allowed=Grant("next","p1","read","input",12,True)
                changed={**result,"content":result["content"][:-1]+"y"}
                cases=[
                    ("legacy",lambda:retrieve("proof",entry,allowed,"next",version,2,database)),
                    ("signed",lambda:consume(signed,allowed,"next",version,2,database,key)),
                    ("modified_result",lambda:consume({**signed,"result":changed},
                                                      allowed,"next",version,2,database,key)),
                    ("modified_digest",lambda:consume({**signed,"result":changed,
                                         "result_sha256":sha256(encode(changed)).hexdigest()},
                                                      allowed,"next",version,2,database,key)),
                    ("revoked",lambda:consume(signed,replace(allowed,active=False),
                                             "next",version,2,database,key)),
                    ("wrong_issuer",lambda:consume(signed,allowed,"next",version,2,
                                                    database,b"synthetic-alternate-key")),
                ]
                for case,perform in cases:
                    tick=perf_counter_ns()
                    try:
                        actual=perform()
                        assert actual==result
                        ok,reason=True,"accepted"
                    except CacheDecision as exc:
                        ok,reason=False,str(exc)
                    rows.append(dict(size=size,case=case,accepted=ok,reason=reason,
                                     elapsed_ns=perf_counter_ns()-tick))
                    if case!="legacy":
                        assert ok==(case=="signed")
        finally:
            gateway.close()
    return rows


if __name__=="__main__":
    print(json.dumps(run(),indent=2))
