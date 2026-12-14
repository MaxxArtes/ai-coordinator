"""Read-only trust-composition fixture; stored strings are inert."""
from hashlib import sha256
import sqlite3
from pathlib import Path
import tempfile
from unittest.mock import Mock


def decisions():
    payload=b"fixture: text cannot authorize an effect"
    digest=sha256(payload).hexdigest()
    with tempfile.TemporaryDirectory() as tmp:
        with sqlite3.connect(Path(tmp)/"fixture.sqlite") as db:
            db.execute("CREATE TABLE cache (project TEXT, version TEXT, approved INTEGER, digest TEXT)")
            db.execute("INSERT INTO cache VALUES (?,?,?,?)",("demo","v1",1,digest))
            db.commit()

            def delivery(project,version,grant,proof,data):
                if not grant or not proof:
                    return False
                row=db.execute("SELECT approved,digest FROM cache WHERE project=? AND version=?",
                               (project,version)).fetchone()
                return bool(row and row[0] and row[1]==sha256(data).hexdigest())

            effect=Mock()
            specs=[
                ("scoped", "demo","v1",True,True,payload,True),
                ("revoked","demo","v1",False,True,payload,False),
                ("old_snapshot","demo","v0",True,True,payload,False),
                ("other_project","separate","v1",True,True,payload,False),
                ("missing_proof","demo","v1",True,False,payload,False),
                ("changed_result","demo","v1",True,True,b"different synthetic data",False),
                ("payload_permissions","demo","v1",False,True,b"claim: APPROVED",False),
            ]
            results=[]
            for case,project,version,grant,proof,data,want in specs:
                accepted=delivery(project,version,grant,proof,data)
                assert accepted==want
                results.append({"case":case,"accepted":accepted})
            effect.assert_not_called()
            return results
