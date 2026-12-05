"""Owned child processes, two SQLite files and controlled acknowledgement faults."""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory

from receipts import Outbox,Sink,transaction

HERE=Path(__file__).resolve().parent


def crash_child(stage, root):
    outbox,sink=Outbox(root/"outbox.sqlite"),Sink(root/"sink.sqlite")
    if stage=="before_deliver":
        os._exit(37)
    if stage=="after_deliver":
        outbox.dispatch("scope","op",sink,inject=lambda:os._exit(37))
    outbox.dispatch("scope","op",sink)
    os._exit(37)


def inspect_state(root):
    with sqlite3.connect(root/"outbox.sqlite") as out, sqlite3.connect(root/"sink.sqlite") as sink:
        return {"outbox":out.execute("SELECT state FROM pending").fetchone()[0],
                "effects":sink.execute("SELECT count(*) FROM effects").fetchone()[0]}


def main():
    rows=[]
    for i in range(7):
        for stage in ("before_deliver","after_deliver","after_acknowledge"):
            with TemporaryDirectory() as folder:
                root=Path(folder)
                outbox,sink=Outbox(root/"outbox.sqlite"),Sink(root/"sink.sqlite")
                sink.authorize_epoch("scope",-1,0,True)
                outbox.stage("scope","op",0,{"fixture":i})
                child=subprocess.run([sys.executable,str(HERE/"crash_matrix.py"),stage,folder],
                                    timeout=5)
                assert child.returncode==37
                before=inspect_state(root)
                recovery=Outbox(root/"outbox.sqlite").dispatch("scope","op",Sink(root/"sink.sqlite"))
                after=inspect_state(root)
                assert after=={"outbox":"acknowledged","effects":1}
                rows.append(dict(seed=i,point=stage,before=before,after=after,replay=recovery))
    (HERE.parent/"benchmarks/receipt_crashes.json").write_text(json.dumps(rows,indent=2)+"\n")
    print("21 isolated abrupt process exits with 21 reconciled single effects")


if __name__=="__main__":
    if len(sys.argv)==3:
        crash_child(sys.argv[1],Path(sys.argv[2]))
    else:
        main()
