"""Coordinator process budget (launch) vs worker budget (workers/exec) and job_process_limit diagnostics."""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import threading

import pytest

import ai_coordinator
from ai_coordinator import cli, process
from ai_coordinator.governor import (
    COORDINATOR_MAX_SUBPROCESSES_CEILING, GovernorConfig, ResourceGovernor, SystemSnapshot,
)
from ai_coordinator.process import JobProcessLimitError, current_process_in_job, query_job_process_info
from ai_coordinator.storage import Store

windows_only = pytest.mark.skipif(os.name != "nt", reason="Win32 Job Object behavior")

SRC = Path(ai_coordinator.__file__).resolve().parent.parent

# Schema of resource_governor_config as shipped before coordinator_max_subprocesses
# (what v0.6.1/v0.6.2 runtimes create and keep opening on the machine-shared DB).
OLD_CONFIG_DDL = """
CREATE TABLE resource_governor_config (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    min_free_cpu_pct REAL NOT NULL DEFAULT 10.0,
    min_free_ram_pct REAL NOT NULL DEFAULT 10.0,
    max_global_concurrent INTEGER NOT NULL DEFAULT 4,
    max_delegation_depth INTEGER NOT NULL DEFAULT 3,
    max_delegations_per_window INTEGER NOT NULL DEFAULT 12,
    rate_window_seconds REAL NOT NULL DEFAULT 60.0,
    lease_ttl_seconds REAL NOT NULL DEFAULT 300.0,
    worker_max_subprocesses INTEGER NOT NULL DEFAULT 16,
    worker_cpu_cap_pct REAL DEFAULT 75.0,
    hysteresis_margin_pct REAL NOT NULL DEFAULT 5.0,
    last_band TEXT NOT NULL DEFAULT 'normal',
    updated_at TEXT NOT NULL
);
"""

# Reads the ActiveProcessLimit of the caller's own (immediate) Job with explicit
# prototypes and writes it to job_probe.json in the working directory.
JOB_PROBE = r"""
import ctypes, ctypes.wintypes as w, json
k = ctypes.WinDLL("kernel32", use_last_error=True)
class BASIC(ctypes.Structure):
    _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", w.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", w.DWORD),
                ("Affinity", ctypes.c_size_t), ("PriorityClass", w.DWORD), ("SchedulingClass", w.DWORD)]
k.QueryInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD)]
k.QueryInformationJobObject.restype = w.BOOL
info, size = BASIC(), w.DWORD()
ok = k.QueryInformationJobObject(None, 2, ctypes.byref(info), ctypes.sizeof(info), ctypes.byref(size))
out = {"ok": bool(ok), "flags": info.LimitFlags, "limit": info.ActiveProcessLimit, "error": ctypes.get_last_error()}
open("job_probe.json", "w").write(json.dumps(out))
"""

# Tries to start grandchildren; exits 40 only when every attempt failed with winerror 1816.
SPAWN = (
    "import subprocess, sys, time\n"
    "attempts = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 1\n"
    "pause = float(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2][:1].isdigit() else 0.0\n"
    "codes = []\n"
    "for i in range(attempts):\n"
    "    try:\n"
    "        subprocess.run([sys.executable, '-c', 'pass'], check=True)\n"
    "        codes.append(0)\n"
    "    except OSError as exc:\n"
    "        codes.append(getattr(exc, 'winerror', None))\n"
    "    if i == 0 and pause:\n"
    "        time.sleep(pause)\n"
    "sys.exit(40 if all(c == 1816 for c in codes) else 41)\n"
)


def _snap() -> SystemSnapshot:
    return SystemSnapshot(
        cpu_used_pct=30.0, cpu_free_pct=70.0, ram_used_pct=40.0, ram_free_pct=60.0,
        ram_total_mb=16384, ram_avail_mb=9830, disk_free_gb=100.0, disk_used_pct=50.0,
        observed_at="2026-12-01T21:00:00.000000Z", probe_duration_ms=1.0,
    )


@pytest.fixture
def env(tmp_path):
    proj = tmp_path / "proj"
    proj.mkdir()
    store = Store(tmp_path / "coord")
    store.governor._probe_fn = _snap
    try:
        yield store, proj
    finally:
        store.governor.close()
        store.db.close()


def _events(store, event_type):
    rows = store.governor.db.execute(
        "SELECT detail FROM resource_governor_events WHERE event_type=? ORDER BY id", (event_type,)
    ).fetchall()
    return [json.loads(r[0]) for r in rows]


def _stderr_json(text):
    out = []
    for line in text.strip().splitlines():
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    return out


class _StderrTimeline:
    """Captured-stderr snapshots taken at hook points while _run_under_lease runs.

    Each mark() consumes what was written since the previous one, so a write is
    attributed to the first hook that follows it.
    """

    def __init__(self, capsys):
        self._capsys = capsys
        self.marks = []

    def mark(self, label):
        self.marks.append((label, self._capsys.readouterr().err))

    def written_during(self, label=None):
        return "".join(text for name, text in self.marks if label is None or name == label)

    def rest(self):
        return self._capsys.readouterr().err


def _spy_rebalance(monkeypatch, gov, timeline):
    """rebalance_active_job runs once per wait-loop iteration, only while the child is alive."""
    real = gov.rebalance_active_job

    def spy(*args, **kwargs):
        timeline.mark("rebalance")
        return real(*args, **kwargs)

    monkeypatch.setattr(gov, "rebalance_active_job", spy)


def _new_governor(db_path, root):
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return ResourceGovernor(None, root, shared_db_path=db_path, probe_fn=_snap)


def _old_schema_db(path, **values):
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    # Older runtimes always switched the shared DB to WAL on first open.
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(OLD_CONFIG_DDL)
    cols = ["id", "updated_at", *values]
    con.execute(
        f"INSERT INTO resource_governor_config ({', '.join(cols)}) VALUES ({', '.join('?' for _ in cols)})",
        [1, "2026-11-01T00:00:00.000000Z", *values.values()],
    )
    con.commit()
    con.close()


def _config_columns(path):
    con = sqlite3.connect(path)
    try:
        return [r[1] for r in con.execute("PRAGMA table_info(resource_governor_config)")]
    finally:
        con.close()


# --------------------------------------------------------------------------- config and schema


def test_default_coordinator_budget_is_64_and_is_exposed(env):
    store, _ = env
    gov = store.governor
    cfg, _ = gov.get_config()
    assert GovernorConfig().coordinator_max_subprocesses == 64
    assert cfg.coordinator_max_subprocesses == 64 and cfg.worker_max_subprocesses == 16
    lease = gov.acquire_lease(task_id="t", project="p")
    try:
        assert lease["coordinator_max_subprocesses"] == 64
        assert lease["worker_max_subprocesses"] == 16
    finally:
        gov.release_lease(lease["lease_id"])
    assert gov.status()["config"]["coordinator_max_subprocesses"] == 64


def test_old_schema_db_gains_the_column_with_default_and_keeps_values(tmp_path):
    db_path = tmp_path / "shared" / "governor.sqlite"
    _old_schema_db(db_path, worker_max_subprocesses=7, max_global_concurrent=3, worker_cpu_cap_pct=55.0)
    assert "coordinator_max_subprocesses" not in _config_columns(db_path)

    gov = _new_governor(db_path, tmp_path)
    try:
        cfg, _ = gov.get_config()
        assert cfg.coordinator_max_subprocesses == 64
        assert (cfg.worker_max_subprocesses, cfg.max_global_concurrent, cfg.worker_cpu_cap_pct) == (7, 3, 55.0)
    finally:
        gov.close()
    assert _config_columns(db_path).count("coordinator_max_subprocesses") == 1


def test_migration_twice_and_two_governors_on_the_same_db(tmp_path):
    db_path = tmp_path / "shared" / "governor.sqlite"
    _old_schema_db(db_path, worker_max_subprocesses=9)
    first = _new_governor(db_path, tmp_path)
    second = _new_governor(db_path, tmp_path)
    try:
        first._migrate_additive_config_columns()
        second._migrate_additive_config_columns()
        first.update_config(coordinator_max_subprocesses=80)
        assert second.get_config()[0].coordinator_max_subprocesses == 80
        assert second.get_config()[0].worker_max_subprocesses == 9
    finally:
        first.close()
        second.close()
    assert _config_columns(db_path).count("coordinator_max_subprocesses") == 1


class _StaleSchemaView:
    """Connection view whose PRAGMA table_info predates a concurrent ALTER TABLE."""

    def __init__(self, db, alter_error=None):
        self._db = db
        self._alter_error = alter_error

    def execute(self, sql, *args):
        if sql.startswith("PRAGMA table_info"):
            return self._db.execute("SELECT 0, 'id'")
        if sql.startswith("ALTER TABLE") and self._alter_error:
            raise self._alter_error
        return self._db.execute(sql, *args)

    def __getattr__(self, name):
        return getattr(self._db, name)


def test_migration_tolerates_losing_the_race_but_not_other_errors(tmp_path):
    gov = _new_governor(tmp_path / "shared" / "governor.sqlite", tmp_path)
    real = gov.db
    try:
        # Another process added the column between our PRAGMA and our ALTER.
        gov.db = _StaleSchemaView(real)
        gov._migrate_additive_config_columns()
        gov.db = _StaleSchemaView(real, sqlite3.OperationalError("database is locked"))
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            gov._migrate_additive_config_columns()
    finally:
        gov.db = real
        gov.close()


def test_concurrent_first_open_of_an_old_db(tmp_path):
    db_path = tmp_path / "shared" / "governor.sqlite"
    _old_schema_db(db_path, worker_max_subprocesses=5)
    barrier = threading.Barrier(4)
    errors, govs = [], []

    def open_governor():
        try:
            barrier.wait(timeout=10)
            govs.append(_new_governor(db_path, tmp_path))
        except Exception as exc:  # pragma: no cover - reported below
            errors.append(exc)

    threads = [threading.Thread(target=open_governor) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    try:
        assert errors == []
        assert len(govs) == 4
        assert {g.get_config()[0].coordinator_max_subprocesses for g in govs} == {64}
        assert {g.get_config()[0].worker_max_subprocesses for g in govs} == {5}
    finally:
        for g in govs:
            g.close()
    assert _config_columns(db_path).count("coordinator_max_subprocesses") == 1


def test_older_runtime_access_patterns_keep_working(tmp_path):
    db_path = tmp_path / "shared" / "governor.sqlite"
    _new_governor(db_path, tmp_path).close()
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    try:
        # An older runtime re-creating the row only names (id, updated_at).
        con.execute("DELETE FROM resource_governor_config")
        con.execute("INSERT INTO resource_governor_config (id, updated_at) VALUES (1, 'x')")
        row = con.execute("SELECT * FROM resource_governor_config WHERE id=1").fetchone()
        assert row["worker_max_subprocesses"] == 16 and row["last_band"] == "normal"
        assert row["coordinator_max_subprocesses"] == 64
        con.commit()
    finally:
        con.close()


@pytest.mark.parametrize("bad", [0, -1, True, False, COORDINATOR_MAX_SUBPROCESSES_CEILING + 1, 10**9, 64.0, "64", None])
def test_update_config_rejects_invalid_coordinator_budget(env, bad):
    store, _ = env
    with pytest.raises(ValueError, match="coordinator_max_subprocesses"):
        store.governor.update_config(coordinator_max_subprocesses=bad)
    assert store.governor.get_config()[0].coordinator_max_subprocesses == 64


@pytest.mark.parametrize("good", [1, 64, 200, COORDINATOR_MAX_SUBPROCESSES_CEILING])
def test_update_config_accepts_valid_coordinator_budget(env, good):
    store, _ = env
    cfg = store.governor.update_config(coordinator_max_subprocesses=good)
    assert cfg.coordinator_max_subprocesses == good
    assert cfg.worker_max_subprocesses == 16


def test_cli_flag_round_trip(env, monkeypatch, capsys):
    store, _ = env
    base = ["ai-coordinator", "--root", str(store.root), "governor"]
    monkeypatch.setattr("sys.argv", base + ["config", "--coordinator-max-subprocesses", "96"])
    assert cli.main() == 0
    written = json.loads(capsys.readouterr().out)
    assert written["coordinator_max_subprocesses"] == 96 and written["worker_max_subprocesses"] == 16
    monkeypatch.setattr("sys.argv", base + ["config"])
    assert cli.main() == 0
    assert json.loads(capsys.readouterr().out)["coordinator_max_subprocesses"] == 96
    monkeypatch.setattr("sys.argv", base + ["status"])
    assert cli.main() == 0
    assert json.loads(capsys.readouterr().out)["config"]["coordinator_max_subprocesses"] == 96
    monkeypatch.setattr("sys.argv", base + ["config", "--coordinator-max-subprocesses", "0"])
    with pytest.raises(ValueError, match="coordinator_max_subprocesses"):
        cli.main()


def test_diagnostic_events_cannot_forge_admission_rows(env):
    store, _ = env
    with pytest.raises(ValueError):
        store.governor.record_diagnostic_event("acquired", {"lease_id": "x"})
    event_id = store.governor.record_diagnostic_event("job_process_limit", {"lease_id": "x", "hits": 1})
    store.governor.update_diagnostic_event(event_id, {"lease_id": "x", "hits": 5})
    assert _events(store, "job_process_limit") == [{"lease_id": "x", "hits": 5}]


# --------------------------------------------------------------------------- budget selection


@pytest.mark.parametrize("lease,role,max_processes,expected", [
    ({"worker_max_subprocesses": 16, "coordinator_max_subprocesses": 64}, "coordinator", None, 64),
    ({"worker_max_subprocesses": 16, "coordinator_max_subprocesses": 64}, "exec", None, 16),
    ({"worker_max_subprocesses": 16, "coordinator_max_subprocesses": 64}, "worker", None, 16),
    ({"worker_max_subprocesses": 16, "coordinator_max_subprocesses": 64}, "exec", 4, 4),
    ({"worker_max_subprocesses": 16, "coordinator_max_subprocesses": 64}, "exec", 100, 16),
    ({"worker_max_subprocesses": 16, "coordinator_max_subprocesses": 64}, "coordinator", 8, 8),
    ({"worker_max_subprocesses": 16, "coordinator_max_subprocesses": 64}, "coordinator", 500, 64),
    # Older lease without the coordinator key: worker budget, never unlimited.
    ({"worker_max_subprocesses": 4}, "coordinator", None, 4),
    # No lease budget at all: a caller limit still applies.
    ({}, "exec", 3, 3),
])
def test_budget_selection(lease, role, max_processes, expected):
    assert cli._lease_process_budget(lease, role, max_processes) == expected


def _read_probe(proj):
    path = proj / "job_probe.json"
    data = json.loads(path.read_text())
    path.unlink()
    assert data["ok"], data
    assert data["flags"] & 0x8, data  # JOB_OBJECT_LIMIT_ACTIVE_PROCESS
    return data["limit"]


def _launch(monkeypatch, store, proj, argv):
    monkeypatch.setattr(cli, "scope", lambda *_, **__: {})
    monkeypatch.setattr(cli, "launcher", lambda *_: list(argv))
    return cli.launch(store, {}, "codex", str(proj))


@windows_only
def test_launch_job_gets_the_coordinator_budget(env, monkeypatch):
    store, proj = env
    assert _launch(monkeypatch, store, proj, [sys.executable, "-I", "-c", JOB_PROBE]) == 0
    assert _read_probe(proj) == 64
    store.governor.update_config(coordinator_max_subprocesses=40)
    assert _launch(monkeypatch, store, proj, [sys.executable, "-I", "-c", JOB_PROBE]) == 0
    assert _read_probe(proj) == 40
    assert store.governor.status()["active_leases_count"] == 0


@windows_only
def test_exec_keeps_the_worker_budget_and_max_processes_only_tightens(env):
    store, proj = env
    store.governor.update_config(coordinator_max_subprocesses=200)
    probe = [sys.executable, "-I", "-c", JOB_PROBE]
    assert cli.governed_exec(store, proj, probe) == 0
    assert _read_probe(proj) == 16
    assert cli.governed_exec(store, proj, probe, max_processes=5) == 0
    assert _read_probe(proj) == 5
    assert cli.governed_exec(store, proj, probe, max_processes=100) == 0
    assert _read_probe(proj) == 16
    assert store.governor.status()["active_leases_count"] == 0


@windows_only
def test_job_query_helper_reads_the_enclosing_job_from_inside(env, monkeypatch):
    store, proj = env
    monkeypatch.setenv("PYTHONPATH", str(SRC))
    code = ("import json; from ai_coordinator.process import query_job_process_info as q, "
            "current_process_in_job as in_job; "
            "open('self_job.json', 'w').write(json.dumps({'info': q(None), 'in_job': in_job()}))")
    assert cli.governed_exec(store, proj, [sys.executable, "-c", code], max_processes=6) == 0
    data = json.loads((proj / "self_job.json").read_text())
    assert data["in_job"] is True
    assert data["info"]["active_process_limit"] == 6
    assert data["info"]["active_processes"] >= 1


def test_job_query_helpers_never_raise():
    for handle in (None, 0x7FFFFFFC):  # own job (if any) and a handle that is not a job
        info = query_job_process_info(handle)
        assert info is None or isinstance(info, dict)
    in_job = current_process_in_job()
    if os.name == "nt":
        assert in_job in (True, False)  # IsProcessInJob answers for the current process
    else:
        assert in_job is None


# --------------------------------------------------------------------------- job_process_limit diagnostics


@windows_only
def test_exec_limit_hit_records_event_reports_stderr_and_keeps_exit_code(env, capsys):
    store, proj = env
    code = cli.governed_exec(store, proj, [sys.executable, "-c", SPAWN], max_processes=1)
    assert code == 40  # grandchild creation failed with 1816 and the child's code came back unchanged
    lines = _stderr_json(capsys.readouterr().err)
    lease_id = next(line["lease_id"] for line in lines if line.get("governed_exec") == "admitted")
    hits = [line for line in lines if line.get("governed_exec") == "job_process_limit"]
    assert len(hits) == 1
    assert hits[0]["lease_id"] == lease_id and hits[0]["limit"] == 1 and hits[0]["role"] == "exec"
    events = [e for e in _events(store, "job_process_limit") if e["lease_id"] == lease_id]
    assert len(events) == 1
    assert events[0]["limit"] == 1 and events[0]["role"] == "exec" and events[0]["hits"] >= 1
    assert _events(store, "job_process_limit_degraded") == []
    assert store.governor.status()["active_leases_count"] == 0


@windows_only
def test_repeated_hits_are_one_event_per_lease_with_final_count(env, monkeypatch, capsys):
    store, proj = env
    timeline = _StderrTimeline(capsys)
    _spy_rebalance(monkeypatch, store.governor, timeline)
    # First hit, then a pause longer than one poll interval, then two more hits.
    argv = [sys.executable, "-c", SPAWN, "3", "2.0"]
    assert cli.governed_exec(store, proj, argv, max_processes=1) == 40
    events = _events(store, "job_process_limit")
    assert len(events) == 1 and events[0]["hits"] == 3

    # The hit line was already on stderr while the child was still running, with
    # the count seen at that first poll (not a deferred final count).
    during = _stderr_json(timeline.written_during("rebalance"))
    immediate = [line for line in during if line.get("governed_exec") == "job_process_limit"]
    assert len(immediate) == 1 and immediate[0]["hits"] == 1

    after = _stderr_json(timeline.rest())
    assert [line for line in after if line.get("governed_exec") == "job_process_limit"] == []
    summaries = [line for line in after if line.get("governed_exec") == "job_process_limit_summary"]
    assert len(summaries) == 1 and summaries[0]["hits"] == 3


@windows_only
def test_exec_hit_line_precedes_the_db_write_and_a_failed_insert_is_retried(env, monkeypatch, capsys):
    store, proj = env
    timeline = _StderrTimeline(capsys)
    record = store.governor.record_diagnostic_event
    calls = []

    def locked_once(event_type, detail):
        timeline.mark("record")
        calls.append(dict(detail))
        if len(calls) == 1:
            raise sqlite3.OperationalError("database is locked")
        return record(event_type, detail)

    monkeypatch.setattr(store.governor, "record_diagnostic_event", locked_once)
    assert cli.governed_exec(store, proj, [sys.executable, "-c", SPAWN, "1", "2.0"], max_processes=1) == 40
    # The operator line was already written when the (locked) DB write started.
    first_write = _stderr_json(timeline.marks[0][1])
    assert [line["hits"] for line in first_write if line.get("governed_exec") == "job_process_limit"] == [1]
    # The failed insert was retried once at the end, so the lease still has its row.
    assert len(calls) == 2
    events = _events(store, "job_process_limit")
    assert len(events) == 1 and events[0]["hits"] == 1 and events[0]["scope"] == "governed_job"
    assert store.governor.status()["active_leases_count"] == 0


@windows_only
def test_launch_limit_hit_is_silent_while_the_client_runs(env, monkeypatch, capsys):
    store, proj = env
    store.governor.update_config(coordinator_max_subprocesses=1)
    timeline = _StderrTimeline(capsys)
    _spy_rebalance(monkeypatch, store.governor, timeline)
    record = store.governor.record_diagnostic_event

    def spy_record(event_type, detail):
        timeline.mark("record:" + event_type)
        return record(event_type, detail)

    class SpyMonitor(process.JobProcessLimitMonitor):
        def poll(self, *args, **kwargs):
            timeline.mark("poll")
            return super().poll(*args, **kwargs)

    monkeypatch.setattr(store.governor, "record_diagnostic_event", spy_record)
    monkeypatch.setattr(process, "JobProcessLimitMonitor", SpyMonitor)
    # The client hits the limit, then keeps running long enough for in-loop polls.
    code = _launch(monkeypatch, store, proj, [sys.executable, "-c", SPAWN, "1", "2.5"])
    assert code == 40

    labels = [name for name, _ in timeline.marks]
    assert labels.count("record:job_process_limit") == 1
    # At least one loop iteration ran after the hit was recorded, while the client
    # was alive, so a mid-session write would have been caught by a later mark.
    assert "rebalance" in labels[labels.index("record:job_process_limit") + 1:]
    assert [(name, text) for name, text in timeline.marks if text] == []  # raw: nothing at all, not only JSON

    after = timeline.rest().strip().splitlines()
    assert len(after) == 1  # exactly one raw line, printed after the client exited
    summary = json.loads(after[0])
    assert summary["governed_launch"] == "job_process_limit"
    assert summary["role"] == "coordinator" and summary["limit"] == 1 and summary["hits"] == 1
    event = _events(store, "job_process_limit")
    assert len(event) == 1 and event[0]["role"] == "coordinator"


def _quota_error():
    if os.name == "nt":
        return OSError(None, "Not enough quota", None, 1816)
    exc = OSError(12, "Not enough quota")
    exc.winerror = 1816
    return exc


QUOTA_MARKER = "synthetic-client-at-job-cap"


def _popen_quota_error_for_marker(monkeypatch):
    real_popen = subprocess.Popen

    def popen(cmd, *args, **kwargs):
        if cmd and cmd[0] == QUOTA_MARKER:
            raise _quota_error()
        return real_popen(cmd, *args, **kwargs)

    monkeypatch.setattr(cli.subprocess, "Popen", popen)


def _enclosing_job(monkeypatch, in_job, info):
    # Both helpers are imported by cli at call time, so patching the module works.
    monkeypatch.setattr(process, "current_process_in_job", lambda: in_job)
    monkeypatch.setattr(process, "query_job_process_info", lambda job_handle=None: info)


@pytest.mark.parametrize("path", ["exec", "launch"])
def test_popen_quota_error_names_job_process_limit_and_releases_lease(env, monkeypatch, path):
    store, proj = env
    _popen_quota_error_for_marker(monkeypatch)
    _enclosing_job(monkeypatch, True, {"active_process_limit": 64, "active_processes": 64, "limit_flags": 0x8})
    with pytest.raises(JobProcessLimitError) as exc:
        if path == "exec":
            cli.governed_exec(store, proj, [QUOTA_MARKER])
        else:
            _launch(monkeypatch, store, proj, [QUOTA_MARKER])
    message = str(exc.value)
    assert message.startswith("job_process_limit")
    assert "ActiveProcessLimit=64, ActiveProcesses=64" in message
    assert exc.value.job_info["active_process_limit"] == 64
    assert isinstance(exc.value, OSError)
    assert exc.value.__cause__ is not None and exc.value.__cause__.winerror == 1816
    assert store.governor.status()["active_leases_count"] == 0
    events = _events(store, "job_process_limit")
    assert len(events) == 1 and events[0]["scope"] == "enclosing_job"
    assert events[0]["limit"] == 64 and events[0]["active"] == 64
    assert events[0]["role"] == ("exec" if path == "exec" else "coordinator")


@pytest.mark.parametrize("info,expected", [
    (None, "limites do Job atual nao consultaveis"),
    # Immediate Job without an active-process limit: the cap is an outer Job's.
    ({"active_process_limit": None, "active_processes": 3, "limit_flags": 0},
     "Job externo (aninhado) que contem este ai-coordinator (Job imediato: ActiveProcessLimit=sem limite, "
     "ActiveProcesses=3)"),
    # Immediate Job well below its limit.
    ({"active_process_limit": 64, "active_processes": 12, "limit_flags": 0x8},
     "Job externo (aninhado) que contem este ai-coordinator (Job imediato: ActiveProcessLimit=64, "
     "ActiveProcesses=12)"),
])
def test_popen_quota_error_wording_follows_what_the_job_query_shows(env, monkeypatch, info, expected):
    store, proj = env
    _popen_quota_error_for_marker(monkeypatch)
    _enclosing_job(monkeypatch, True, info)
    with pytest.raises(JobProcessLimitError) as exc:
        cli.governed_exec(store, proj, [QUOTA_MARKER])
    assert str(exc.value).startswith("job_process_limit")
    assert expected in str(exc.value)
    assert store.governor.status()["active_leases_count"] == 0
    events = _events(store, "job_process_limit")
    assert len(events) == 1 and events[0]["scope"] == "enclosing_job"
    assert events[0]["limit"] == (info or {}).get("active_process_limit")


@pytest.mark.parametrize("path", ["exec", "launch"])
def test_popen_quota_error_outside_any_job_is_not_relabelled(env, monkeypatch, path):
    store, proj = env
    _popen_quota_error_for_marker(monkeypatch)
    _enclosing_job(monkeypatch, False, None)
    with pytest.raises(OSError) as exc:
        if path == "exec":
            cli.governed_exec(store, proj, [QUOTA_MARKER])
        else:
            _launch(monkeypatch, store, proj, [QUOTA_MARKER])
    assert not isinstance(exc.value, JobProcessLimitError)
    assert exc.value.winerror == 1816 and "job_process_limit" not in str(exc.value)
    assert _events(store, "job_process_limit") == []
    assert store.governor.status()["active_leases_count"] == 0


def test_other_spawn_errors_are_not_relabelled(env, monkeypatch):
    store, proj = env
    real_popen = subprocess.Popen

    def popen(cmd, *args, **kwargs):
        if cmd and cmd[0] == "missing-tool":
            raise FileNotFoundError(2, "not found")
        return real_popen(cmd, *args, **kwargs)

    monkeypatch.setattr(cli.subprocess, "Popen", popen)
    with pytest.raises(FileNotFoundError):
        cli.governed_exec(store, proj, ["missing-tool"])
    assert _events(store, "job_process_limit") == []
    assert store.governor.status()["active_leases_count"] == 0


@windows_only
def test_second_port_association_is_degraded_without_touching_limits():
    from ai_coordinator.process import JobProcessLimitMonitor, ResourceLimits, WindowsProcessController

    job = WindowsProcessController.create_job_object(resource_limits=ResourceLimits(max_processes=3))
    assert job
    first = JobProcessLimitMonitor(job)
    second = JobProcessLimitMonitor(job)
    try:
        assert first.active and first.degraded is None
        assert not second.active and second.degraded.startswith("associate_port_failed")
        assert second.poll() == 0
        assert query_job_process_info(job)["active_process_limit"] == 3
    finally:
        first.close()
        second.close()
        second.close()  # idempotent
        WindowsProcessController.close_handle(job)


@windows_only
def test_degraded_monitor_keeps_full_containment(env, monkeypatch, capsys):
    store, proj = env

    class BrokenMonitor(process.JobProcessLimitMonitor):
        def __init__(self, job_handle):
            self.hits = 0
            self.degraded = "associate_port_failed:5"
            self._port = None

    monkeypatch.setattr(process, "JobProcessLimitMonitor", BrokenMonitor)
    assert cli.governed_exec(store, proj, [sys.executable, "-c", SPAWN], max_processes=1) == 40
    degraded = _events(store, "job_process_limit_degraded")
    assert len(degraded) == 1 and degraded[0]["reason"] == "associate_port_failed:5"
    assert _events(store, "job_process_limit") == []
    lines = _stderr_json(capsys.readouterr().err)
    # No limit line in between: only the admission and the post-exit summary.
    assert [line["governed_exec"] for line in lines][-2:] == ["admitted", "finished"]
    assert lines[-1]["exit_code"] == 40
    assert store.governor.status()["active_leases_count"] == 0
