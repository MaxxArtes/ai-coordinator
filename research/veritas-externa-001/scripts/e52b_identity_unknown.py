"""DUET-052b (simulação): run em identity_unknown bloqueia nova reserva? A consulta ao SO é forçada a falhar
com PermissionError (o que o código trata como identidade desconhecida). Uso: PYTHONPATH=TREE/src e52b... OUT"""
import json, os, subprocess, sys, tempfile
from pathlib import Path
from unittest import mock
import ai_coordinator.storage as st
from ai_coordinator.storage import Store, RunState
from ai_coordinator.process import ProcessSupervisor
s = Store(tempfile.mkdtemp(prefix="vx52b-")); proj = tempfile.mkdtemp()
t = s.new(project=proj, goal="x", mirror=False); tid = t["id"]
rid, _, _ = s.reserve(tid, "review", "x", 10)
w = subprocess.Popen(["sleep", "20"]); ident = ProcessSupervisor.capture_identity(w.pid)
s.transition_run(rid, RunState.STARTING); s.transition_run(rid, RunState.RUNNING, pid=w.pid, process_create_time=ident.create_time_ns)
real = st.safe_process_alive
def fake(pid, expected_create_time_ns=None, **kw):
    if pid == w.pid: raise PermissionError("simulado: sem permissão para consultar o processo")
    return real(pid, expected_create_time_ns, **kw)
with mock.patch.object(st, "safe_process_alive", fake):
    s.resume(tid)
status = s.db.execute("SELECT status FROM runs WHERE id=?", (rid,)).fetchone()[0]
try:
    r2, _, _ = s.reserve(tid, "review", "y", 10); second = r2; err = None
except Exception as e:
    second = None; err = str(e)[:150]
out = {"status_after_resume": status, "worker_alive": w.poll() is None, "second_reserve_accepted": second is not None, "error": err}
w.terminate(); w.wait()
print(json.dumps(out, ensure_ascii=False)); json.dump(out, open(sys.argv[1], "w"), indent=1, ensure_ascii=False)
