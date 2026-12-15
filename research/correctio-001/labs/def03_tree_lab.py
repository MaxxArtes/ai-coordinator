"""DEF-03 lab (POSIX/Linux): do descendants survive SupervisedProcess.terminate()?

Worker spawns three grandchildren: same group, setsid() escapee, double-fork daemon. After terminate we count
survivors. Prototype: a subreaper shim (prctl PR_SET_CHILD_SUBREAPER) that keeps ancestry of escapees and
kills the whole tree on SIGTERM.
python def03_tree_lab.py --json OUT
"""
from __future__ import annotations
import argparse, ctypes, json, os, signal, subprocess, sys, tempfile, time
import ai_coordinator
from ai_coordinator.process import ProcessSupervisor

WORKER = r'''
import os, sys, time, subprocess
pidfile = sys.argv[1]
def spawn(code):
    return subprocess.Popen([sys.executable, "-c", code])
same = spawn("import time; time.sleep(120)")
esc = spawn("import os,time; os.setsid(); time.sleep(120)")
# double fork daemon
r, w = os.pipe()
if os.fork() == 0:
    os.setsid()
    if os.fork() == 0:
        os.write(w, str(os.getpid()).encode()); time.sleep(120); os._exit(0)
    os._exit(0)
os.wait()
daemon = int(os.read(r, 32))
time.sleep(0.3)
open(pidfile, "w").write(" ".join(map(str, [same.pid, esc.pid, daemon])))
time.sleep(120)
'''

SHIM = r'''
import ctypes, os, signal, sys, time
libc = ctypes.CDLL(None, use_errno=True)
PR_SET_CHILD_SUBREAPER = 36
assert libc.prctl(PR_SET_CHILD_SUBREAPER, 1, 0, 0, 0) == 0
child = os.fork()
if child == 0:
    os.execvp(sys.argv[1], sys.argv[1:])
def descendants():
    me, out, frontier = os.getpid(), set(), [os.getpid()]
    while frontier:
        p = frontier.pop()
        try:
            kids = open(f"/proc/{p}/task/{p}/children").read().split()
        except OSError:
            kids = []
        for k in map(int, kids):
            if k not in out:
                out.add(k); frontier.append(k)
    return out
def stop(*_):
    for _round in range(20):
        ds = descendants()
        if not ds: break
        for p in ds:
            try: os.kill(p, signal.SIGSTOP)
            except OSError: pass
        for p in ds:
            try: os.kill(p, signal.SIGKILL)
            except OSError: pass
        deadline = time.monotonic() + 0.5
        while time.monotonic() < deadline:
            try:
                if os.waitpid(-1, os.WNOHANG) == (0, 0): time.sleep(0.01)
            except ChildProcessError:
                break
    os._exit(0)
signal.signal(signal.SIGTERM, stop)
while True:
    try:
        os.waitpid(-1, 0)
    except ChildProcessError:
        time.sleep(0.05)
'''


def alive(pid):
    try:
        st = open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()[0]
        return st not in ("Z", "X")
    except OSError:
        return False


def trial(use_shim: bool, workdir: str, timeout: float = 4.0) -> dict:
    pidfile = os.path.join(workdir, f"pids_{int(use_shim)}_{time.monotonic_ns()}.txt")
    wpath = os.path.join(workdir, "worker.py"); open(wpath, "w").write(WORKER)
    spath = os.path.join(workdir, "shim.py"); open(spath, "w").write(SHIM)
    cmd = [sys.executable, wpath, pidfile]
    if use_shim:
        cmd = [sys.executable, spath, *cmd]
    sp = ProcessSupervisor.spawn(cmd, cwd=workdir, role="worker", allowed_roots=[workdir],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(100):
        if os.path.exists(pidfile) and open(pidfile).read().strip(): break
        time.sleep(0.05)
    pids = list(map(int, open(pidfile).read().split()))
    t0 = time.monotonic(); res = sp.terminate(timeout_seconds=timeout); dt = time.monotonic() - t0
    time.sleep(0.5)
    names = ["same_group", "setsid_escapee", "double_fork_daemon"]
    surv = {n: alive(p) for n, p in zip(names, pids)}
    for p in pids:  # cleanup whatever survived (lab hygiene)
        try: os.kill(p, signal.SIGKILL)
        except OSError: pass
    return {"shim": use_shim, "terminate_reason": getattr(res, "reason", None), "terminate_s": round(dt, 3), "survivors": surv}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--json"); a = ap.parse_args()
    out = {"ai_coordinator_file": ai_coordinator.__file__, "platform": sys.platform, "kernel": os.uname().release, "trials": []}
    with tempfile.TemporaryDirectory(prefix="cx_def03_") as d:
        for shim in (False, True, False, True, False, True):
            out["trials"].append(trial(shim, d))
        for to in (1.0, 2.0, 8.0):
            out["trials"].append({"timeout": to, **trial(False, d, to)})
    txt = json.dumps(out, indent=1)
    if a.json: open(a.json, "w").write(txt)
    print(txt)
