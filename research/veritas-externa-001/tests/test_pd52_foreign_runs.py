"""DUET-052 / P-D52: execuções de outro host ou namespace de PIDs. Rodar na árvore: PYTHONPATH=src pytest <arquivo>."""
import json, os, shutil, sqlite3, subprocess, sys, time
from unittest import mock
import pytest
import ai_coordinator.storage as st
from ai_coordinator.storage import Store, RunState
from ai_coordinator.process import ProcessSupervisor

def _store(tmp_path):
    proj = tmp_path / "proj"; proj.mkdir(exist_ok=True)
    s = Store(tmp_path / "root"); t = s.new(project=str(proj), goal="tarefa", mirror=False)
    return s, t["id"]

def _running(s, tid, pid, ctime):
    rid, _, _ = s.reserve(tid, "review", "x", 10)
    s.transition_run(rid, RunState.STARTING)
    s.transition_run(rid, RunState.RUNNING, pid=pid, process_create_time=ctime)
    return rid

def _dead_pid():
    p = subprocess.Popen(["true"]); ident = ProcessSupervisor.capture_identity(p.pid); p.wait()
    return p.pid, ident.create_time_ns

def _status(s, rid):
    return s.db.execute("SELECT status FROM runs WHERE id=?", (rid,)).fetchone()[0]

def test_reserve_records_host_identity(tmp_path):
    s, tid = _store(tmp_path)
    rid, _, _ = s.reserve(tid, "review", "x", 10)
    assert s.db.execute("SELECT owner_host FROM runs WHERE id=?", (rid,)).fetchone()[0] == st.host_identity()

def test_foreign_run_is_not_marked_interrupted_and_blocks_reserve(tmp_path):
    s, tid = _store(tmp_path)
    rid = _running(s, tid, *_dead_pid())
    s.db.execute("UPDATE runs SET owner_host=? WHERE id=?", ("outro-boot|pid:[1]", rid)); s.db.commit()
    s.resume(tid)
    assert _status(s, rid) == RunState.RUNNING
    with pytest.raises(ValueError, match="em execucao"):
        s.reserve(tid, "review", "y", 10)

def test_same_host_dead_run_still_interrupted(tmp_path):
    s, tid = _store(tmp_path)
    rid = _running(s, tid, *_dead_pid())
    s.resume(tid)
    assert _status(s, rid) == RunState.INTERRUPTED
    s.reserve(tid, "review", "y", 10)

def test_legacy_run_without_host_behaves_as_before(tmp_path):
    s, tid = _store(tmp_path)
    rid = _running(s, tid, *_dead_pid())
    s.db.execute("UPDATE runs SET owner_host=NULL WHERE id=?", (rid,)); s.db.commit()
    s.resume(tid)
    assert _status(s, rid) == RunState.INTERRUPTED

def test_recover_foreign_requires_explicit_flag(tmp_path):
    s, tid = _store(tmp_path)
    rid = _running(s, tid, *_dead_pid())
    s.db.execute("UPDATE runs SET owner_host=? WHERE id=?", ("outro-boot|pid:[1]", rid)); s.db.commit()
    with pytest.raises(ValueError, match="--foreign"):
        s.recover(tid, rid)
    assert _status(s, rid) == RunState.RUNNING
    s.recover(tid, rid, allow_foreign=True)
    assert _status(s, rid) == RunState.INTERRUPTED

def test_identity_unknown_blocks_reserve_and_recover_clears_it(tmp_path):
    s, tid = _store(tmp_path)
    w = subprocess.Popen(["sleep", "30"]); ident = ProcessSupervisor.capture_identity(w.pid)
    try:
        rid = _running(s, tid, w.pid, ident.create_time_ns)
        real = st.safe_process_alive
        def fake(pid, expected_create_time_ns=None, **kw):
            if pid == w.pid: raise PermissionError("simulado")
            return real(pid, expected_create_time_ns, **kw)
        with mock.patch.object(st, "safe_process_alive", fake):
            s.resume(tid)
        assert _status(s, rid) == RunState.IDENTITY_UNKNOWN
        with pytest.raises(ValueError, match="identidade incerta"):
            s.reserve(tid, "review", "y", 10)
    finally:
        w.terminate(); w.wait()
    dpid, dct = _dead_pid()  # o dono da reserva é este próprio processo de teste; simula dono encerrado
    s.db.execute("UPDATE runs SET owner_pid=?, owner_create_time=? WHERE id=?", (dpid, dct, rid)); s.db.commit()
    s.recover(tid, rid)
    assert _status(s, rid) == RunState.INTERRUPTED
    s.reserve(tid, "review", "z", 10)

def test_cli_recover_foreign_flag(tmp_path):
    s, tid = _store(tmp_path)
    rid = _running(s, tid, *_dead_pid())
    s.db.execute("UPDATE runs SET owner_host=? WHERE id=?", ("outro-boot|pid:[1]", rid)); s.db.commit()
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(os.path.abspath(p) for p in os.environ.get("PYTHONPATH", "src").split(os.pathsep)))
    base = [sys.executable, "-m", "ai_coordinator", "--root", str(tmp_path / "root"), "recover", "--task", tid, "--run", rid]
    r1 = subprocess.run(base, env=env, capture_output=True, text=True, timeout=60)
    assert r1.returncode != 0 and "--foreign" in (r1.stdout + r1.stderr)
    r2 = subprocess.run(base + ["--foreign"], env=env, capture_output=True, text=True, timeout=60)
    assert r2.returncode == 0, r2.stderr
    assert json.loads(r2.stdout)["status"] == RunState.INTERRUPTED

def test_migration_adds_owner_host_column(tmp_path):
    s, tid = _store(tmp_path); s.db.close()
    db = sqlite3.connect(tmp_path / "root" / "coordination.sqlite")
    db.execute("ALTER TABLE runs DROP COLUMN owner_host"); db.commit(); db.close()
    s2 = Store(tmp_path / "root")
    cols = [r[1] for r in s2.db.execute("PRAGMA table_info(runs)")]
    assert "owner_host" in cols
    s2.reserve(tid, "review", "x", 10)

@pytest.mark.skipif(os.geteuid() != 0 or not shutil.which("unshare"), reason="precisa de root e unshare")
def test_physical_peer_in_other_pid_namespace(tmp_path):
    s, tid = _store(tmp_path)
    w = subprocess.Popen(["sleep", "30"]); ident = ProcessSupervisor.capture_identity(w.pid)
    try:
        rid = _running(s, tid, w.pid, ident.create_time_ns)
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(os.path.abspath(p) for p in os.environ.get("PYTHONPATH", "src").split(os.pathsep)))
        code = ("import sys,json;from ai_coordinator.storage import Store;s=Store(sys.argv[1]);s.resume(sys.argv[2]);"
                "print(s.db.execute('SELECT status FROM runs WHERE id=?',(sys.argv[3],)).fetchone()[0])")
        r = subprocess.run(["unshare", "--pid", "--fork", "--mount-proc", sys.executable, "-c", code, str(tmp_path / "root"), tid, rid],
                           env=env, capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, r.stderr
        assert r.stdout.strip() == RunState.RUNNING
    finally:
        w.terminate(); w.wait()
    s.transition_run(rid, RunState.COMPLETE, exit_code=0)
