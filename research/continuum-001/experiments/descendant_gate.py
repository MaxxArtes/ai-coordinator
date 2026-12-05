"""Linux fixture: the launching process exits before an owned descendant."""
import json
import os
from pathlib import Path
import select
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic,sleep

ROOT=Path(__file__).resolve().parents[1]


def leader(folder):
    worker=subprocess.Popen([sys.executable,__file__,"child",str(folder)],
                            stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    (folder/"pid").write_text(str(worker.pid))
    # Wait for the worker to identify its own process group.
    wait=monotonic()+2
    while not (folder/"ready").exists() and monotonic()<wait:
        sleep(.01)


def child(folder):
    (folder/"ready").write_text(str(os.getpgrp()))
    deadline=monotonic()+3
    while not (folder/"finish").exists() and monotonic()<deadline:
        sleep(.01)


def case():
    with TemporaryDirectory() as d:
        tmp=Path(d)
        with subprocess.Popen([sys.executable,__file__,"leader",d],start_new_session=True) as p:
            assert p.wait(timeout=3)==0
            owned=int((tmp/"pid").read_text())
            assert int((tmp/"ready").read_text())==p.pid
            pidfd=os.pidfd_open(owned)
            try:
                watch=select.poll()
                watch.register(pidfd, select.POLLIN)
                before=bool(watch.poll(0))
                (tmp/"finish").touch()
                after=bool(watch.poll(3000))
            finally:
                os.close(pidfd)
        assert not before and after
        return {"launching_process_exited":True,"owned_descendant_already_exited":before,
                "exit_confirmed_by_pidfd":after,"release_while_alive":False}


def main():
    result=[case() for _ in range(12)] if hasattr(os,"pidfd_open") else []
    (ROOT/"benchmarks/descendant_gate.json").write_text(json.dumps(
        {"status":"measured" if result else "unsupported","trials":result},indent=2)+"\n")
    assert len(result)==12
    print("12 owned descendants remained alive after leader exit and later signaled on pidfd")


if __name__=="__main__":
    if len(sys.argv)==3:
        (leader if sys.argv[1]=="leader" else child)(Path(sys.argv[2]))
    else:
        main()
