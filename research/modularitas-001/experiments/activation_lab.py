"""Fault injection for tool-independent local activation; never operates on product."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from prototypes.activation import ApprovedBuild, activate, digest


def approved_fixtures():
    import hashlib
    return {
        name:ApprovedBuild("0.7.0a3-fixture",hashlib.sha256(payload).hexdigest(),schema,contract)
        for name,payload,schema,contract in (
            ("old", b"fixture A",(1,2),1), ("new", b"fixture B",(1,2),1),
            ("schema-only",b"fixture C",(2,),1), ("contract-v2",b"fixture D",(1,2),2)
        )
    }


def child(root,name,boundary):
    activate(root,name,approved_fixtures(),1,1,boundary=boundary)


def run():
    rows = []
    with TemporaryDirectory(prefix="modularitas-activation-") as scratch:
        cases = ("normal", "before_exchange", "after_exchange", "schema-only", "contract-v2", "changed_payload")
        approved = approved_fixtures()
        for repetition in range(6):
            for case in cases:
                root = Path(scratch) / f"{repetition}-{case}"
                root.mkdir()
                for name,content in zip(approved, (b"fixture A", b"fixture B", b"fixture C", b"fixture D")):
                    (root/f"{name}.payload").write_bytes(content)
                activate(root,"old",approved,1,1)
                target = case if case in ("schema-only","contract-v2") else "new"
                if case == "changed_payload":
                    (root/"new.payload").write_bytes(b"unverified benign variant")
                status = subprocess.run([sys.executable,"-m","experiments.activation_lab","--child",
                                         root,target,case], capture_output=True, text=True, timeout=5)
                observed = json.loads((root/"active.json").read_bytes())
                expected = "new" if case in ("normal","after_exchange") else "old"
                assert observed["name"] == expected
                assert observed["artifact_sha256"] == digest(root/f"{expected}.payload")
                assert status.returncode == {"normal":0,"before_exchange":33,"after_exchange":34}.get(case,1)
                activate(root,"old",approved,1,1)
                assert json.loads((root/"active.json").read_bytes())["name"] == "old"
                # A failed process can leave an inert staging file; never interpret it as authority.
                rows.append(dict(rep=repetition,case=case,process_exit=status.returncode,
                                 active=expected, rollback=True, abandoned_candidates=len(list(root.glob("pending-*")))))
    return rows


if __name__ == "__main__":
    if len(sys.argv) > 1:
        child(Path(sys.argv[2]),sys.argv[3],sys.argv[4])
    else:
        print(json.dumps(run(),indent=2))
