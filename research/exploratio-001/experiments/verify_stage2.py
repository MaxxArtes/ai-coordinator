"""Recount and check the stage-2 evidence independently of simulator output code."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path


ROOT=Path("stage2")


def read(name):
    path=ROOT/name
    raw=path.read_bytes()
    return json.loads(gzip.decompress(raw) if name.endswith(".gz") else raw)


def verify():
    r=read("recovery.json.gz")
    assert len(r)==32*14*3
    assert all(x["delivered"]+x["cancelled"]+x["expired"]<=x["requested"] for x in r)
    a=read("adaptive-s2.json.gz")["rows"]
    assert len(a)==1280
    assert all(x["work"]<=x["budget"] and x["correct"]+x["wrong"]+
               x["withheld_high_risk"]+x["budget_exhausted"]==x["count"] for x in a)
    forecasts=[read(p)["rows"] for p in ("prefetch.json.gz","forecast-holdout.json.gz")]
    assert sum(map(len,forecasts))==1024
    physical=Counter({
        "autonomy":len(read("autonomy.json.gz")["rows"]),
        "partition":len(read("partition.json.gz")["rows"]),
        "subprocess":len(read("local-recovery.json.gz")),
        "threads":len(read("concurrent_consumers.json")),
        "sqlite":len(read("atomic_publication.json")),
    })
    assert physical=={"autonomy":180,"partition":36,"subprocess":40,"threads":48,"sqlite":96}
    receipt_rows=read("real_receipts.json")["rows"]
    signed_rows=read("signed_receipts.json")
    assert len(receipt_rows)+len(signed_rows)==80
    assert all(r["accepted"]==r["expected_safe_accept"] for r in receipt_rows if r["strategy"]=="proof")
    assert all(r["accepted"]==(r["case"]=="signed") for r in signed_rows if r["case"]!="legacy")
    manifest=json.loads(Path("MANIFEST.json").read_bytes())
    for path,digest in manifest["files"].items():
        assert hashlib.sha256(Path(path).read_bytes()).hexdigest()==digest,path
    return {"simulated":len(r)+len(a)+sum(map(len,forecasts)),"physical":sum(physical.values()),
            "receipt_decisions":len(receipt_rows)+len(signed_rows),"hashed":len(manifest["files"])}


if __name__=="__main__":
    print(json.dumps(verify()))
