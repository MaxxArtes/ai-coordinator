"""Physical lifecycle probe using only subprocesses owned by this fixture."""
from hashlib import sha256
import json
from pathlib import Path
import selectors
import subprocess
import sys
import tempfile
from time import perf_counter_ns


CASES=("normal","lost_ack","cancel","unexpected_exit","partial")


def digest(operation, value):
    return sha256(f"{operation}:{value}".encode()).hexdigest()


def worker(path,operation,scenario):
    print("ready",flush=True)
    if scenario=="cancel":
        # Wait for the parent to cancel this known child; EOF exits cleanly.
        sys.stdin.readline()
        return
    if scenario=="unexpected_exit":
        raise SystemExit(3)
    if scenario=="partial":
        path.write_text('{"value":',encoding="utf-8")
        raise SystemExit(4)
    computed=sum(range(32))
    record={"operation":operation,"value":computed,"digest":digest(operation,computed)}
    temporary=path.with_suffix(".pending")
    temporary.write_text(json.dumps(record),encoding="utf-8")
    temporary.replace(path)
    if scenario!="lost_ack":
        print("ack",flush=True)


def execute(path,operation,scenario):
    args=[sys.executable,"-m","experiments.local_worker_recovery","--worker",
          str(path),operation,scenario]
    with subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL,bufsize=0) as child:
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(child.stdout,selectors.EVENT_READ)
                if not selector.select(timeout=3) or child.stdout.readline()!=b"ready\n":
                    raise RuntimeError("fixture child did not become ready")
            if scenario=="cancel":
                child.terminate()
                child.wait(timeout=3)
                output=child.stdout.read()
            else:
                output,_=child.communicate(timeout=3)
        finally:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=3)
        return child.returncode,b"ack" in output


def recover(path,operation):
    try:
        result=json.loads(path.read_text(encoding="utf-8"))
        if (result["operation"]==operation and result["digest"]==digest(operation,result["value"])):
            return result["value"]
    except (FileNotFoundError,ValueError,TypeError,KeyError):
        pass
    return None


def run():
    rows=[]
    with tempfile.TemporaryDirectory() as tmp:
        directory=Path(tmp)
        for repeat in range(8):
            for scenario in CASES:
                operation=f"{repeat}-{scenario}"
                target=directory/(operation+".json")
                start=perf_counter_ns()
                code,ack=execute(target,operation,scenario)
                assert ack == (scenario=="normal")
                first=recover(target,operation)
                executions=1
                if first is None:
                    # All fixture children have been reaped at this point.
                    assert code!=0
                    retry_code,retry_ack=execute(target,operation,"normal")
                    assert retry_code==0 and retry_ack
                    executions+=1
                answer=recover(target,operation)
                assert answer==496
                rows.append(dict(case=scenario,repeat=repeat,original_ack=ack,
                                 original_exit=code,executions=executions,
                                 recovered_prior_receipt=first is not None and not ack,
                                 elapsed_ns=perf_counter_ns()-start,child_reaped=True))
    return rows


if __name__=="__main__":
    if len(sys.argv)>1:
        worker(Path(sys.argv[2]),sys.argv[3],sys.argv[4])
    else:
        print(json.dumps(run(),separators=(",",":")))
