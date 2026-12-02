"""Widening guard: governed callers can tighten governor limits but never widen them."""
from dataclasses import fields
import datetime as dt
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time
import uuid

import pytest

import ai_coordinator
from ai_coordinator import cli, governor_guard, process_ancestry
from ai_coordinator.governor import GovernorConfig, GovernorWideningRefused, ResourceGovernor
from ai_coordinator.governor_guard import (
    NEUTRAL, REFUSAL_PREFIX, TIGHTENING, UNCHANGED, WIDENING, LeaseProcess,
    classify_config_update, classify_update, find_lease_ancestor,
)
from ai_coordinator.process import ProcessSupervisor
from ai_coordinator.process_ancestry import AncestorProcess, AncestryUnavailable, ProcessAncestry, _walk_chain

SRC = Path(ai_coordinator.__file__).resolve().parent.parent
# Never a live PID on Windows (multiples of 4 far above the PID space) nor on Linux (pid_max <= 2**22).
FAKE_PID = 2_147_483_644

# Child helper run as "python -I -B child.py SRC DB MODE OUT". It opens only the
# DB path it is given (never the machine governor) and writes its verdict to OUT.
CHILD = r'''
import json, os, sqlite3, subprocess, sys, time
from pathlib import Path

src, db_path, mode, out = sys.argv[1:5]
sys.path.insert(0, src)
from ai_coordinator.governor import GovernorWideningRefused, ResourceGovernor


def wait_for_go():
    deadline = time.monotonic() + 60
    while not os.path.exists(out + ".go"):
        if time.monotonic() > deadline:
            sys.exit(3)
        time.sleep(0.02)


def widen():
    mem = sqlite3.connect(":memory:")
    gov = ResourceGovernor(mem, Path(out).parent, shared_db_path=Path(db_path))
    mem.close()
    try:
        cfg = gov.update_config(max_global_concurrent=9)
        result = {"ok": True, "max_global_concurrent": cfg.max_global_concurrent, "pid": os.getpid()}
    except GovernorWideningRefused as exc:
        result = {"refused": True, "error": str(exc), "pid": os.getpid()}
    finally:
        gov.close()
    Path(out + ".tmp").write_text(json.dumps(result), encoding="utf-8")
    os.replace(out + ".tmp", out)  # a polling reader never sees a partial file


def spawn(child_mode, child_out):
    # Own log file: an orphan must not keep the parent's stderr pipe open.
    with open(child_out + ".err", "w", encoding="utf-8") as log:
        return subprocess.Popen([sys.executable, "-I", "-B", __file__, src, db_path, child_mode, child_out],
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=log)


if mode == "widen":
    widen()
elif mode == "wait_widen":
    wait_for_go()
    widen()
elif mode == "wait_spawn_widen":
    wait_for_go()
    sys.exit(spawn("widen", out).wait(timeout=60))
elif mode == "wait_spawn_orphan":
    wait_for_go()
    grandchild = spawn("wait_widen", out + ".orphan")
    Path(out).write_text(json.dumps({"grandchild_pid": grandchild.pid}), encoding="utf-8")
elif mode == "spawn_orphan":
    grandchild = spawn("wait_widen", out + ".orphan")
    Path(out + ".tmp").write_text(json.dumps({"grandchild_pid": grandchild.pid}), encoding="utf-8")
    os.replace(out + ".tmp", out)
elif mode == "wait_hold_orphan":
    # Stays alive (the live governed client) while an exited intermediate leaves an orphan.
    wait_for_go()
    middle = spawn("spawn_orphan", out + ".mid")
    rc = middle.wait(timeout=60)
    report = json.loads(Path(out + ".mid").read_text(encoding="utf-8"))
    report.update({"middle_pid": middle.pid, "middle_rc": rc, "pid": os.getpid()})
    Path(out + ".tmp").write_text(json.dumps(report), encoding="utf-8")
    os.replace(out + ".tmp", out)
    deadline = time.monotonic() + 120
    while not os.path.exists(out + ".stop") and time.monotonic() < deadline:
        time.sleep(0.05)
'''


def _no_os_pressure():
    raise OSError("os pressure probe disabled in this test")


@pytest.fixture(autouse=True)
def _no_inherited_role(monkeypatch):
    monkeypatch.delenv("AI_COORDINATOR_ROLE", raising=False)


@pytest.fixture
def gov(tmp_path):
    db_path = tmp_path / "gov" / "governor.sqlite"
    db_path.parent.mkdir(parents=True)
    mem = sqlite3.connect(":memory:")
    governor = ResourceGovernor(mem, tmp_path, shared_db_path=db_path, os_pressure_fn=_no_os_pressure)
    mem.close()
    governor.db_path = db_path
    try:
        yield governor
    finally:
        governor.close()


def _own_ct():
    return ProcessSupervisor.capture_identity(os.getpid()).create_time_ns


def _insert_lease(gov, owner=(FAKE_PID, 1), worker=None):
    """Active lease row; the default owner is a process that cannot be anyone's ancestor."""
    lease_id = uuid.uuid4().hex[:16]
    now = time.time()
    gov.db.execute(
        "INSERT INTO resource_governor_leases(lease_id, task_id, project, owner_pid, owner_create_time, "
        "worker_pid, worker_create_time, status, acquired_at, expires_at) VALUES (?,?,?,?,?,?,?,'active',?,?)",
        (lease_id, "widening-guard", "lab", owner[0], owner[1],
         worker[0] if worker else None, worker[1] if worker else None, now, now + 300.0),
    )
    gov.db.commit()
    return lease_id


def _attach(gov, lease_id, pid):
    gov.attach_worker(lease_id, pid, ProcessSupervisor.capture_identity(pid).create_time_ns)
    gov.db.commit()


class _Children:
    def __init__(self, tmp_path, db_path):
        self.tmp_path = tmp_path
        self.db_path = db_path
        self.script = tmp_path / "widen_child.py"
        self.script.write_text(CHILD, encoding="utf-8")
        self.env = {k: v for k, v in os.environ.items() if k != "AI_COORDINATOR_ROLE"}
        self.procs = []

    def spawn(self, mode):
        out = self.tmp_path / f"out_{uuid.uuid4().hex[:8]}.json"
        proc = subprocess.Popen(
            [sys.executable, "-I", "-B", str(self.script), str(SRC), str(self.db_path), mode, str(out)],
            env=self.env, stderr=subprocess.PIPE, text=True,
        )
        self.procs.append(proc)
        return proc, out

    @staticmethod
    def go(out):
        Path(str(out) + ".go").write_text("go", encoding="utf-8")

    @staticmethod
    def finish(proc, out, expected_rc=0):
        _, err = proc.communicate(timeout=90)
        assert proc.returncode == expected_rc, err
        return json.loads(Path(out).read_text(encoding="utf-8"))

    def close(self):
        for proc in self.procs:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=30)


@pytest.fixture
def children(tmp_path, gov):
    helper = _Children(tmp_path, gov.db_path)
    try:
        yield helper
    finally:
        helper.close()


# -- classification ---------------------------------------------------------

@pytest.mark.parametrize("key,current,new,expected", [
    ("max_global_concurrent", 4, 5, WIDENING),
    ("max_global_concurrent", 4, 4, UNCHANGED),
    ("max_global_concurrent", 4, 3, TIGHTENING),
    ("max_delegation_depth", 3, 4, WIDENING),
    ("max_delegation_depth", 3, 0, TIGHTENING),
    ("max_delegations_per_window", 12, 13, WIDENING),
    ("worker_max_subprocesses", 16, 32, WIDENING),
    ("worker_max_subprocesses", 16, 8, TIGHTENING),
    # 0 or less leaves the Job without ActiveProcessLimit: uncapped, the widest value.
    ("worker_max_subprocesses", 16, 0, WIDENING),
    ("worker_max_subprocesses", 16, -1, WIDENING),
    ("worker_max_subprocesses", 0, 16, TIGHTENING),
    ("worker_max_subprocesses", -1, 1, TIGHTENING),
    ("worker_max_subprocesses", 0, -5, UNCHANGED),
    ("coordinator_max_subprocesses", 64, 65, WIDENING),
    ("coordinator_max_subprocesses", 64, 8, TIGHTENING),
    ("worker_cpu_cap_pct", 75.0, 80.0, WIDENING),
    ("worker_cpu_cap_pct", 75.0, None, WIDENING),
    ("worker_cpu_cap_pct", 75.0, 50.0, TIGHTENING),
    ("worker_cpu_cap_pct", None, 50.0, TIGHTENING),
    ("worker_cpu_cap_pct", None, None, UNCHANGED),
    ("min_free_cpu_pct", 10.0, 5.0, WIDENING),
    ("min_free_cpu_pct", 10.0, 20.0, TIGHTENING),
    ("min_free_ram_pct", 10.0, 0.0, WIDENING),
    ("min_free_ram_pct", 10.0, 10, UNCHANGED),
    ("rate_window_seconds", 60.0, 30.0, WIDENING),
    ("rate_window_seconds", 60.0, 120.0, TIGHTENING),
    ("hysteresis_margin_pct", 5.0, 1.0, WIDENING),
    ("hysteresis_margin_pct", 5.0, 9.0, TIGHTENING),
    ("lease_ttl_seconds", 300.0, 1.0, NEUTRAL),
    ("lease_ttl_seconds", 300.0, 9999.0, NEUTRAL),
    # Values that cannot be compared fail closed.
    ("max_global_concurrent", 4, "abc", WIDENING),
    ("worker_max_subprocesses", 16, float("nan"), WIDENING),
    ("worker_cpu_cap_pct", 75.0, float("nan"), WIDENING),
])
def test_classification_table(key, current, new, expected):
    assert classify_update(key, current, new) == expected


def test_every_protective_config_field_is_classified():
    names = {f.name for f in fields(GovernorConfig)}
    guarded = governor_guard.HIGHER_IS_WIDER | governor_guard.LOWER_IS_WIDER
    assert guarded == names - {"lease_ttl_seconds"}
    assert not governor_guard.HIGHER_IS_WIDER & governor_guard.LOWER_IS_WIDER
    verdicts = classify_config_update(GovernorConfig(), {"max_global_concurrent": 8, "min_free_cpu_pct": 20.0})
    assert verdicts == {"max_global_concurrent": WIDENING, "min_free_cpu_pct": TIGHTENING}


# -- in-process callers -----------------------------------------------------

def test_current_process_attached_as_worker_is_refused_until_release(gov):
    lease_id = _insert_lease(gov)
    # An active lease of some other process does not govern this caller.
    assert gov.update_config(max_global_concurrent=5).max_global_concurrent == 5

    _attach(gov, lease_id, os.getpid())
    with pytest.raises(GovernorWideningRefused) as refused:
        gov.update_config(max_global_concurrent=6)
    message = str(refused.value)
    assert isinstance(refused.value, PermissionError)
    assert message.startswith(REFUSAL_PREFIX)
    assert "max_global_concurrent" in message
    assert f"worker pid {os.getpid()}" in message and lease_id in message
    assert gov.get_config()[0].max_global_concurrent == 5
    assert not gov.db.in_transaction

    gov.release_lease(lease_id)
    assert gov.update_config(max_global_concurrent=6).max_global_concurrent == 6


def test_owner_of_an_active_lease_is_refused(gov):
    lease = gov.acquire_lease(task_id="owner", project="lab")
    with pytest.raises(GovernorWideningRefused, match=f"owner pid {os.getpid()}"):
        gov.update_config(worker_max_subprocesses=32)
    assert gov.get_config()[0].worker_max_subprocesses == 16
    gov.release_lease(lease["lease_id"])
    assert gov.update_config(worker_max_subprocesses=32).worker_max_subprocesses == 32


def test_worker_role_refuses_widening_and_allows_tightening(gov, monkeypatch):
    monkeypatch.setenv("AI_COORDINATOR_ROLE", "worker")
    with pytest.raises(GovernorWideningRefused, match="AI_COORDINATOR_ROLE=worker") as refused:
        gov.update_config(coordinator_max_subprocesses=128)
    assert str(refused.value).startswith(REFUSAL_PREFIX)
    assert refused.value.keys == ("coordinator_max_subprocesses",)
    cfg = gov.update_config(max_global_concurrent=2, min_free_cpu_pct=20.0, worker_cpu_cap_pct=50.0)
    assert (cfg.max_global_concurrent, cfg.min_free_cpu_pct, cfg.worker_cpu_cap_pct) == (2, 20.0, 50.0)


def test_tightening_is_always_allowed_even_when_fully_governed(gov, monkeypatch):
    monkeypatch.setenv("AI_COORDINATOR_ROLE", "worker")
    lease_id = _insert_lease(gov)
    _attach(gov, lease_id, os.getpid())

    def broken_walk(*_args, **_kwargs):
        raise AncestryUnavailable("tabela de processos indisponivel (teste)")

    monkeypatch.setattr(process_ancestry, "walk_process_ancestry", broken_walk)
    tighter = dict(
        min_free_cpu_pct=20.0, min_free_ram_pct=25.0, max_global_concurrent=2, max_delegation_depth=1,
        max_delegations_per_window=6, rate_window_seconds=120.0, worker_max_subprocesses=8,
        coordinator_max_subprocesses=32, worker_cpu_cap_pct=50.0, hysteresis_margin_pct=10.0,
        lease_ttl_seconds=60.0,
    )
    cfg = gov.update_config(**tighter)
    assert {k: getattr(cfg, k) for k in tighter} == tighter
    # Re-applying the same values is "unchanged", not widening.
    assert gov.update_config(**tighter).to_dict() == cfg.to_dict()


def test_mixed_update_is_refused_atomically(gov, monkeypatch):
    monkeypatch.setenv("AI_COORDINATOR_ROLE", "worker")
    before = gov.get_config()[0]
    updated_at = gov.db.execute("SELECT updated_at FROM resource_governor_config WHERE id=1").fetchone()[0]
    with pytest.raises(GovernorWideningRefused) as refused:
        gov.update_config(max_global_concurrent=2, coordinator_max_subprocesses=128, min_free_ram_pct=5.0)
    assert refused.value.keys == ("coordinator_max_subprocesses", "min_free_ram_pct")
    assert "coordinator_max_subprocesses, min_free_ram_pct;" in str(refused.value)
    assert "max_global_concurrent" not in str(refused.value)
    assert gov.get_config()[0] == before
    assert gov.db.execute("SELECT updated_at FROM resource_governor_config WHERE id=1").fetchone()[0] == updated_at
    assert not gov.db.in_transaction


def test_pid_reuse_never_matches_and_unverifiable_identity_fails_closed(gov):
    own_ct = _own_ct()
    parent_ct = ProcessSupervisor.capture_identity(os.getppid()).create_time_ns
    # Same PIDs as this process and its parent, but other creation times: reused PIDs.
    _insert_lease(gov, owner=(os.getpid(), own_ct + 1_000_000), worker=(os.getppid(), (parent_ct or own_ct) + 7))
    assert gov.update_config(max_global_concurrent=7).max_global_concurrent == 7

    _insert_lease(gov, owner=(os.getpid(), None))
    with pytest.raises(GovernorWideningRefused, match="ancestralidade indeterminada"):
        gov.update_config(max_global_concurrent=8)
    assert gov.get_config()[0].max_global_concurrent == 7


@pytest.mark.parametrize("value", [0, -1, True, 8.0, "16", None])
def test_worker_process_budget_must_be_a_positive_int_for_everyone(gov, value):
    # Not even the operator may store a budget that removes the Job process cap.
    with pytest.raises(ValueError, match="worker_max_subprocesses deve ser um inteiro >= 1"):
        gov.update_config(worker_max_subprocesses=value)
    assert gov.get_config()[0].worker_max_subprocesses == 16


def test_governed_caller_may_put_back_a_cap_left_at_zero_by_an_older_runtime(gov, monkeypatch):
    # An unguarded runtime sharing the DB stored 0 (no cap); restoring one is a tightening.
    gov.db.execute("UPDATE resource_governor_config SET worker_max_subprocesses=0 WHERE id=1")
    gov.db.commit()
    monkeypatch.setenv("AI_COORDINATOR_ROLE", "worker")
    assert gov.update_config(worker_max_subprocesses=16).worker_max_subprocesses == 16


def test_ancestry_failure_refuses_widening_and_keeps_tightening(gov, monkeypatch):
    def broken_walk(*_args, **_kwargs):
        raise AncestryUnavailable("CreateToolhelp32Snapshot falhou (teste)")

    monkeypatch.setattr(process_ancestry, "walk_process_ancestry", broken_walk)
    # Without active leases there is nothing to descend from: the walk is not needed.
    assert gov.update_config(max_global_concurrent=5).max_global_concurrent == 5

    _insert_lease(gov)
    with pytest.raises(GovernorWideningRefused) as refused:
        gov.update_config(max_global_concurrent=6)
    assert "ancestralidade do processo nao determinada" in str(refused.value)
    assert "CreateToolhelp32Snapshot falhou (teste)" in str(refused.value)
    assert gov.update_config(max_global_concurrent=3).max_global_concurrent == 3


def test_cli_exits_non_zero_with_the_refusal(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("AI_COORDINATOR_ROLE", "worker")
    base = ["ai-coordinator", "--root", str(tmp_path / "root"), "governor", "config"]
    monkeypatch.setattr("sys.argv", base + ["--max-concurrent", "9", "--min-free-cpu", "20"])
    assert cli.main() == 2
    captured = capsys.readouterr()
    error = json.loads(captured.err)
    assert error["error"].startswith(REFUSAL_PREFIX)
    assert error["refused_keys"] == ["max_global_concurrent"]
    assert captured.out == ""
    monkeypatch.setattr("sys.argv", base + ["--max-concurrent", "2"])
    assert cli.main() == 0
    assert json.loads(capsys.readouterr().out)["max_global_concurrent"] == 2


# -- real child processes ---------------------------------------------------

def test_real_child_attached_as_worker_and_its_grandchild_are_refused(gov, children):
    child, out = children.spawn("wait_widen")
    lease_id = _insert_lease(gov)  # owner unrelated: only the worker attachment governs the child
    _attach(gov, lease_id, child.pid)
    children.go(out)
    result = children.finish(child, out)
    assert result["refused"], result
    assert result["error"].startswith(REFUSAL_PREFIX)
    assert f"e o worker pid {child.pid} do lease ativo {lease_id}" in result["error"]

    parent, out2 = children.spawn("wait_spawn_widen")
    lease2 = _insert_lease(gov)
    _attach(gov, lease2, parent.pid)
    children.go(out2)
    result2 = children.finish(parent, out2)
    assert result2["refused"], result2
    assert result2["pid"] != parent.pid
    assert f"descende (1 nivel(is)) do worker pid {parent.pid} do lease ativo {lease2}" in result2["error"]
    assert gov.get_config()[0].max_global_concurrent == 4

    gov.release_lease(lease_id)
    gov.release_lease(lease2)
    free, out3 = children.spawn("widen")
    assert children.finish(free, out3) == {"ok": True, "max_global_concurrent": 9, "pid": free.pid}


def test_real_child_of_a_lease_owner_is_refused(gov, children):
    lease = gov.acquire_lease(task_id="owner", project="lab")
    child, out = children.spawn("widen")
    result = children.finish(child, out)
    assert result["refused"], result
    assert f"descende (1 nivel(is)) do owner pid {os.getpid()}" in result["error"]
    gov.release_lease(lease["lease_id"])


@pytest.mark.skipif(os.name != "nt", reason="POSIX reparents orphans to init; Windows keeps the dead parent PID")
def test_orphaned_grandchild_of_an_exited_worker_is_refused(gov, children):
    child, out = children.spawn("wait_spawn_orphan")
    lease_id = _insert_lease(gov)
    _attach(gov, lease_id, child.pid)
    children.go(out)
    grandchild_pid = children.finish(child, out)["grandchild_pid"]
    del child
    children.procs.clear()
    orphan_out = Path(str(out) + ".orphan")
    children.go(orphan_out)
    deadline = time.monotonic() + 60
    while not orphan_out.exists() and time.monotonic() < deadline:
        time.sleep(0.05)
    log = Path(str(orphan_out) + ".err")
    assert orphan_out.exists(), log.read_text(encoding="utf-8") if log.exists() else "no grandchild log"
    result = json.loads(orphan_out.read_text(encoding="utf-8"))
    assert result["pid"] == grandchild_pid
    assert result["refused"], result
    assert lease_id in result["error"]


def _wait_json(path, timeout=60):
    path = Path(path)
    deadline = time.monotonic() + timeout
    while not path.exists() and time.monotonic() < deadline:
        time.sleep(0.05)
    if not path.exists():
        logs = sorted(path.parent.glob("*.err"))
        pytest.fail(f"{path.name} not written; logs: " + " | ".join(p.read_text(encoding="utf-8") for p in logs))
    # The writer publishes with os.replace, but on Windows a freshly renamed file
    # can still be held without read sharing for a moment (for example by an
    # antivirus scan), which surfaces as PermissionError. Retry for a bounded time.
    read_deadline = max(deadline, time.monotonic() + 5.0)
    while True:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except PermissionError:
            if time.monotonic() >= read_deadline:
                raise
            time.sleep(0.05)


@pytest.mark.skipif(os.name != "nt", reason="Job Objects are Windows-only")
def test_orphan_of_an_exited_intermediate_inside_a_live_workers_job_is_refused(gov, children):
    """Reviewer case: `cmd /c start ...` from a live governed client. The intermediate
    exits at once, so the orphan's parent chain no longer reaches the worker, but the
    orphan still runs in the worker's Job."""
    from ai_coordinator.process import WindowsProcessController

    worker, out = children.spawn("wait_hold_orphan")
    job = WindowsProcessController.create_job_object(kill_on_close=True)
    assert job
    try:
        # Assigned before it spawns anything: the intermediate and the orphan inherit the Job.
        assert WindowsProcessController.assign_to_job(job, worker.pid)
        lease_id = _insert_lease(gov)  # unrelated owner: only the live worker in the Job governs
        _attach(gov, lease_id, worker.pid)
        children.go(out)
        report = _wait_json(out)
        assert report["pid"] == worker.pid and report["middle_rc"] == 0
        orphan_out = Path(str(out) + ".mid.orphan")
        children.go(orphan_out)
        result = _wait_json(orphan_out)
        assert result["pid"] == report["grandchild_pid"]
        assert worker.poll() is None  # the governed worker stayed alive throughout
        assert result["refused"], result
        assert "o Job Object do processo chamador contem um processo governado" in result["error"]
        assert f"o processo pid {worker.pid} e o worker pid {worker.pid} do lease ativo {lease_id}" in result["error"]
        assert gov.get_config()[0].max_global_concurrent == 4
    finally:
        Path(str(out) + ".stop").write_text("stop", encoding="utf-8")
        try:
            worker.communicate(timeout=30)
        finally:
            WindowsProcessController.close_handle(job)  # KILL_ON_JOB_CLOSE ends any leftover


def _member(pid, create_time_ns):
    return ProcessAncestry((AncestorProcess(pid, create_time_ns),))


def test_job_member_attached_to_a_lease_refuses_widening(gov, monkeypatch):
    governed = FAKE_PID - 4
    lease_id = _insert_lease(gov, worker=(governed, 777))
    monkeypatch.setattr(process_ancestry, "walk_caller_job_members",
                        lambda: [_member(FAKE_PID - 8, 5), _member(governed, 777)])
    with pytest.raises(GovernorWideningRefused) as refused:
        gov.update_config(max_global_concurrent=9)
    assert (f"o Job Object do processo chamador contem um processo governado: o processo pid {governed} "
            f"e o worker pid {governed} do lease ativo {lease_id}") in str(refused.value)
    assert gov.update_config(max_global_concurrent=3).max_global_concurrent == 3  # tightening still allowed


def test_job_without_governed_members_or_no_job_allows_widening(gov, monkeypatch):
    _insert_lease(gov, worker=(FAKE_PID - 4, 777))
    # Same PID, other creation time: a reused PID, not the lease's worker.
    monkeypatch.setattr(process_ancestry, "walk_caller_job_members", lambda: [_member(FAKE_PID - 4, 778)])
    assert gov.update_config(max_global_concurrent=5).max_global_concurrent == 5
    monkeypatch.setattr(process_ancestry, "walk_caller_job_members", lambda: None)
    assert gov.update_config(max_global_concurrent=6).max_global_concurrent == 6


def test_unreadable_job_member_or_job_fails_closed(gov, monkeypatch):
    _insert_lease(gov, worker=(FAKE_PID - 4, 777))
    monkeypatch.setattr(process_ancestry, "walk_caller_job_members", lambda: [_member(FAKE_PID - 4, None)])
    with pytest.raises(GovernorWideningRefused, match="ancestralidade indeterminada"):
        gov.update_config(max_global_concurrent=9)

    def broken():
        raise AncestryUnavailable("QueryInformationJobObject(lista de processos) falhou (winerror=5)")

    monkeypatch.setattr(process_ancestry, "walk_caller_job_members", broken)
    with pytest.raises(GovernorWideningRefused, match="membros do Job Object do processo chamador nao determinados"):
        gov.update_config(max_global_concurrent=9)
    assert gov.get_config()[0].max_global_concurrent == 4
    assert gov.update_config(max_global_concurrent=2).max_global_concurrent == 2


# -- ancestry walk ----------------------------------------------------------

def test_real_walk_reports_this_process_and_a_child(children):
    own = process_ancestry.walk_process_ancestry()
    assert own.chain[0] == AncestorProcess(os.getpid(), _own_ct())
    child, out = children.spawn("wait_widen")
    try:
        walked = process_ancestry.walk_process_ancestry(child.pid)
        assert walked.chain[0].pid == child.pid
        assert walked.chain[1] == AncestorProcess(os.getpid(), _own_ct())
    finally:
        child.kill()
        child.wait(timeout=30)


def _table(parents, cts, alive=None):
    alive = set(parents) if alive is None else alive
    return dict(parent_of=parents.get, exists=lambda pid: pid in alive, creation_time=cts.get)


def test_walk_stops_at_a_reused_parent_pid():
    walked = _walk_chain(100, **_table({100: 50, 50: 1}, {100: 1000, 50: 2000}))
    assert walked.chain == (AncestorProcess(100, 1000),)
    assert (walked.dangling_parent_pid, walked.dangling_child_create_time_ns) == (50, 1000)


def test_walk_crosses_unreadable_hops_with_the_known_bound():
    readable = _walk_chain(100, **_table({100: 60, 60: 40, 40: 0}, {100: 1000, 40: 500}))
    assert readable.chain == (AncestorProcess(100, 1000), AncestorProcess(60, None), AncestorProcess(40, 500))
    reused = _walk_chain(100, **_table({100: 60, 60: 40, 40: 0}, {100: 1000, 40: 1500}))
    assert [m.pid for m in reused.chain] == [100, 60]
    assert reused.dangling_parent_pid == 40


def test_walk_reports_a_dead_parent_and_stops_on_cycles():
    dead = _walk_chain(100, **_table({100: 77}, {100: 1000}))
    assert dead.dangling_parent_pid == 77 and dead.dangling_child_create_time_ns == 1000
    cycle = _walk_chain(100, **_table({100: 60, 60: 100}, {100: 1000}))
    assert [m.pid for m in cycle.chain] == [100, 60] and cycle.dangling_parent_pid is None


def test_walk_fails_closed():
    long_chain = {pid: pid - 1 for pid in range(2, 200)}
    with pytest.raises(AncestryUnavailable, match="excede 64"):
        _walk_chain(199, **_table(long_chain, {pid: pid for pid in range(1, 200)}))
    with pytest.raises(AncestryUnavailable, match="horario de criacao"):
        _walk_chain(100, **_table({100: 1}, {}))
    with pytest.raises(AncestryUnavailable, match="saiu da tabela"):
        _walk_chain(100, **_table({100: 60}, {100: 1000, 60: 900}, alive={100, 60}))


def test_posix_walk_treats_a_younger_parent_as_indeterminate_not_as_reuse():
    table = _table({100: 50, 50: 1}, {100: 1000, 50: 2000})
    assert _walk_chain(100, **table).dangling_parent_pid == 50  # Windows: reused PID
    with pytest.raises(AncestryUnavailable, match="processo pai 50 parece mais novo que o descendente 100"):
        _walk_chain(100, newer_parent_is_reuse=False, **table)
    # Same second (1 s lstart resolution) is not "younger": the walk goes on.
    same = _walk_chain(100, newer_parent_is_reuse=False, **_table({100: 50, 50: 0}, {100: 1000, 50: 1000}))
    assert [m.pid for m in same.chain] == [100, 50]


def test_macos_dst_fold_fails_closed_instead_of_open(monkeypatch):
    """Reviewer case: lease worker created 01:50 EDT (05:50Z), descendant 01:10 EST
    (06:10Z). Naive lstart with fold=0 puts the descendant at 05:10Z, 40 min before its
    parent; treated as a reused PID, the walk ended and widening was allowed."""
    minute = 60 * 1_000_000_000
    child_ct, parent_ct = 1_000 * minute, 1_040 * minute
    monkeypatch.setattr(process_ancestry, "os", type("FakeOs", (), {"name": "posix", "getpid": staticmethod(lambda: 4100)}))
    monkeypatch.setattr(process_ancestry, "_posix_parent_of", {4100: 4000, 4000: 1}.get)
    monkeypatch.setattr(process_ancestry, "_posix_exists", lambda pid: pid in (4100, 4000, 1))
    monkeypatch.setattr(process_ancestry.PosixProcessController, "get_creation_time",
                        staticmethod({4100: child_ct, 4000: parent_ct}.get))
    with pytest.raises(AncestryUnavailable, match="parece mais novo"):
        process_ancestry.walk_process_ancestry()


def test_ps_lstart_is_read_in_the_c_locale(monkeypatch):
    """Apple's ps prints lstart with strftime("%c") in the session locale."""
    from ai_coordinator import process as process_module

    seen = []

    def fake_check_output(cmd, **kwargs):
        seen.append((cmd, kwargs.get("env", {}).get("LC_ALL")))
        if kwargs.get("env", {}).get("LC_ALL") == "C":
            return "Tue Dec  1 21:28:59 2026\n"
        return "ter  1 dez 21:28:59 2026\n"  # what a pt_BR session prints

    monkeypatch.setattr(process_module.subprocess, "check_output", fake_check_output)
    expected = int(dt.datetime(2026, 12, 1, 21, 28, 59).timestamp() * 1_000_000_000)
    assert process_module._ps_lstart_ns(4242) == expected
    assert seen == [(["ps", "-p", "4242", "-o", "lstart="], "C")]
    with pytest.raises(ValueError):
        dt.datetime.strptime("ter  1 dez 21:28:59 2026", process_module._PS_LSTART_FORMAT)
    monkeypatch.setattr(process_module.subprocess, "check_output", lambda cmd, **kwargs: "\n")
    assert process_module._ps_lstart_ns(4242) is None


def test_dead_parent_matching_an_older_lease_process_is_refused():
    ancestry = ProcessAncestry((AncestorProcess(100, 5000),), dangling_parent_pid=77, dangling_child_create_time_ns=5000)
    older = LeaseProcess("lease-older", "worker", 77, 4000)
    younger = LeaseProcess("lease-younger", "worker", 77, 9000)
    assert "lease-older" in find_lease_ancestor(ancestry, [older])
    assert find_lease_ancestor(ancestry, [younger]) is None
    assert "indeterminada" in find_lease_ancestor(ancestry, [LeaseProcess("lease-null", "owner", 77, None)])
