"""CORRECTIO DEF-16/DEF-17: shared sqlite3 connection used by several threads.

Fails on alpha.2 (readers get API-misuse errors / false 'task not found'; close() racing
calls can segfault the interpreter). Passes with patches/def16_17_guarded_connection.patch.
Each scenario runs in a child process so a segfault is reported as a failure, not a crash."""
import json
import subprocess
import sys
import textwrap

CHILD = textwrap.dedent('''
    import json, sys, tempfile, threading, time, collections
    from pathlib import Path
    from ai_coordinator import storage as st
    close = sys.argv[1] == "close"
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "d"; proj = Path(tmp) / "p"; proj.mkdir()
        s = st.Store(root); tasks = [s.new(proj, f"t{i}") for i in range(4)]
        errs = collections.Counter(); stop = threading.Event()
        def w(t):
            rev = t["revision"]
            while not stop.is_set():
                try:
                    rev = s.checkpoint(t["id"], rev, {"summary": "x"})["revision"]
                except Exception as e:
                    errs[type(e).__name__ + ":" + str(e)[:60]] += 1; return
        def r(t):
            while not stop.is_set():
                try:
                    s.task(t["id"])
                except Exception as e:
                    errs[type(e).__name__ + ":" + str(e)[:60]] += 1; return
        th = [threading.Thread(target=w, args=(t,)) for t in tasks] + [threading.Thread(target=r, args=(t,)) for t in tasks]
        [x.start() for x in th]; time.sleep(0.6)
        if close:
            s.db.close()
        stop.set(); [x.join(10) for x in th]
        print(json.dumps(dict(errs)))
''')


def _run(mode):
    proc = subprocess.run([sys.executable, "-c", CHILD, mode], capture_output=True, text=True, timeout=120)
    return proc.returncode, proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else "", proc.stderr[-400:]


def test_concurrent_reads_and_checkpoints_never_misbehave():
    for _ in range(3):
        rc, out, err = _run("noclose")
        assert rc == 0, err
        assert json.loads(out) == {}, out


def test_close_racing_calls_fails_closed_without_crash():
    for _ in range(3):
        rc, out, err = _run("close")
        assert rc == 0, f"interpreter crashed rc={rc}: {err}"
        errors = json.loads(out)
        assert set(k.split(":")[0] for k in errors) <= {"ProgrammingError"}, errors
