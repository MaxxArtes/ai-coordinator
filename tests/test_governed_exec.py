"""Development commands (test suites, builds) admitted and contained by the Resource Governor."""
import json
import os
import sys
import time

import pytest

from ai_coordinator import cli, process
from ai_coordinator.cli import governed_exec, main
from ai_coordinator.governor import ResourceGovernorError, SystemSnapshot
from ai_coordinator.process import JOB_ACCOUNTING_FIELDS
from ai_coordinator.storage import Store


def _snap(cpu_used: float, ram_used: float = 40.0) -> SystemSnapshot:
    return SystemSnapshot(
        cpu_used_pct=cpu_used, cpu_free_pct=round(100.0 - cpu_used, 2),
        ram_used_pct=ram_used, ram_free_pct=round(100.0 - ram_used, 2),
        ram_total_mb=16384, ram_avail_mb=int(16384 * (100.0 - ram_used) / 100.0),
        disk_free_gb=100.0, disk_used_pct=50.0,
        observed_at="2026-12-01T21:00:00.000000Z", probe_duration_ms=12.0,
    )


@pytest.fixture
def env(tmp_path):
    proj = tmp_path / "proj"
    proj.mkdir()
    store = Store(tmp_path / "coord")
    load = {"cpu": 30.0}
    store.governor._probe_fn = lambda: _snap(load["cpu"])
    try:
        yield store, proj, load
    finally:
        close = getattr(store, "close", None)
        if close:
            close()


def _active(store):
    return store.governor.status()["active_leases_count"]


def _lines(err):
    return [json.loads(line) for line in err.strip().splitlines()]


def test_exec_returns_child_code_reports_admission_and_releases_lease(env, capsys):
    store, proj, _ = env
    code = governed_exec(store, proj, [sys.executable, "-c", "import sys; sys.exit(3)"])
    assert code == 3
    lines = _lines(capsys.readouterr().err)
    assert [line["governed_exec"] for line in lines] == ["admitted", "finished"]
    admitted = lines[0]
    assert admitted["governed_exec"] == "admitted" and admitted["weight"] == "heavy"
    assert admitted["containment"] == ("job_object" if os.name == "nt" else "lease_only")
    assert "os_pressure_level" in admitted
    assert lines[1]["exit_code"] == 3 and lines[1]["lease_id"] == admitted["lease_id"]
    assert _active(store) == 0


# Burns ~0.3 s of CPU and holds 32 MiB of written memory, then exits 7.
BUSY_CHILD = (
    "import sys, time\n"
    "block = b'x' * (32 * 1024 * 1024)\n"
    "start = time.process_time()\n"
    "while time.process_time() - start < 0.3:\n"
    "    pass\n"
    "sys.exit(7 if len(block) else 1)\n"
)


def test_finished_line_carries_exit_code_duration_and_job_accounting(env, capsys):
    store, proj, _ = env
    assert governed_exec(store, proj, [sys.executable, "-c", BUSY_CHILD]) == 7
    lines = _lines(capsys.readouterr().err)
    finished = [line for line in lines if line["governed_exec"] == "finished"]
    assert len(finished) == 1 and finished[0] is lines[-1]
    done = finished[0]
    assert done["lease_id"] == lines[0]["lease_id"] and done["exit_code"] == 7
    assert done["duration_s"] >= 0.25
    assert done["duration_source"] == "supervisor_monotonic_resume_to_exit_seen"
    assert isinstance(done["duration_observed_at_ms"], int)
    for key in JOB_ACCOUNTING_FIELDS:
        assert key in done, key
    if os.name == "nt":
        # The child burned >= 0.3 s of CPU on one thread, so it lived at least that long.
        assert done["child_lifetime_s"] >= 0.25
        assert done["child_lifetime_source"] == "GetProcessTimes"
        assert done["child_lifetime_scope"] == process.PROCESS_LIFETIME_SCOPE
        assert done["accounting_unavailable"] is None
        assert done["accounting_source"] == "QueryInformationJobObject"
        assert done["accounting_scope"] == "job_lifetime_totals"
        assert isinstance(done["accounting_observed_at_ms"], int)
        assert done["cpu_user_s"] + done["cpu_kernel_s"] >= 0.2
        assert done["total_processes"] >= 1
        assert done["peak_job_memory_bytes"] >= 32 * 1024 * 1024
    else:
        # No Job Object: every accounting field is unknown, never 0.
        assert done["accounting_unavailable"] == "no_job_object"
        assert all(done[key] is None for key in JOB_ACCOUNTING_FIELDS)
        assert done["accounting_source"] is None
        assert done["child_lifetime_s"] is None and done["child_lifetime_source"] == "unavailable;posix"


def _wait_at_least(seconds):
    deadline = time.perf_counter() + seconds
    while time.perf_counter() < deadline:
        time.sleep(0.01)


ATTACH_DELAY_S = 4.0


@pytest.mark.skipif(os.name != "nt", reason="the suspended attach phase exists only with a Job Object")
def test_duration_starts_after_resume_and_lifetime_covers_the_suspended_start(env, capsys, monkeypatch):
    store, proj, _ = env
    real_attach = store.governor.attach_worker

    def slow_attach(*args, **kwargs):
        # Stands in for a shared governor DB held by another runtime while the child is suspended.
        _wait_at_least(ATTACH_DELAY_S)
        return real_attach(*args, **kwargs)

    monkeypatch.setattr(store.governor, "attach_worker", slow_attach)
    assert governed_exec(store, proj, [sys.executable, "-I", "-S", "-c", "pass"]) == 0
    done = _lines(capsys.readouterr().err)[-1]
    assert done["governed_exec"] == "finished"
    # The suspended attach phase is not child runtime: the supervisor clock starts after resume.
    assert done["duration_s"] < ATTACH_DELAY_S
    # The kernel lifetime starts at CreateProcess (suspended), so it does include that phase.
    assert done["child_lifetime_s"] >= ATTACH_DELAY_S - 0.1
    assert done["child_lifetime_scope"] == process.PROCESS_LIFETIME_SCOPE


@pytest.mark.parametrize("failure", ["returns_none", "raises"])
def test_lifetime_failure_is_unknown_and_never_masks_the_exit_code(env, capsys, monkeypatch, failure):
    store, proj, _ = env

    def broken(proc_handle):
        if failure == "raises":
            raise RuntimeError("synthetic lifetime failure")
        return None

    monkeypatch.setattr(process, "query_process_lifetime", broken)
    assert governed_exec(store, proj, [sys.executable, "-c", "import sys; sys.exit(9)"]) == 9
    done = _lines(capsys.readouterr().err)[-1]
    assert done["governed_exec"] == "finished" and done["exit_code"] == 9
    assert done["child_lifetime_s"] is None and done["child_lifetime_scope"] is None
    if os.name == "nt":
        expected = ("unavailable;query_failed" if failure == "returns_none"
                    else "unavailable;query_error=RuntimeError")
        assert done["child_lifetime_source"] == expected
    else:
        assert done["child_lifetime_source"] == "unavailable;posix"
    assert _active(store) == 0


@pytest.mark.parametrize("failure", ["returns_none", "raises"])
def test_accounting_failure_never_masks_the_exit_code(env, capsys, monkeypatch, failure):
    store, proj, _ = env

    def broken(job_handle):
        if failure == "raises":
            raise RuntimeError("synthetic accounting failure")
        return None

    monkeypatch.setattr(process, "query_job_accounting", broken)
    assert governed_exec(store, proj, [sys.executable, "-c", "import sys; sys.exit(5)"]) == 5
    done = _lines(capsys.readouterr().err)[-1]
    assert done["governed_exec"] == "finished" and done["exit_code"] == 5
    assert all(done[key] is None for key in JOB_ACCOUNTING_FIELDS)
    if os.name == "nt":
        expected = "query_failed" if failure == "returns_none" else "query_error: RuntimeError"
        assert done["accounting_unavailable"] == expected
    else:
        assert done["accounting_unavailable"] == "no_job_object"
    assert _active(store) == 0


def test_a_broken_stderr_after_exit_never_masks_the_exit_code(env, monkeypatch):
    store, proj, _ = env
    real_dumps = json.dumps

    def dumps(obj, *args, **kwargs):
        if isinstance(obj, dict) and obj.get("governed_exec") == "finished":
            raise OSError("synthetic broken stderr")
        return real_dumps(obj, *args, **kwargs)

    monkeypatch.setattr(cli.json, "dumps", dumps)
    assert governed_exec(store, proj, [sys.executable, "-c", "import sys; sys.exit(6)"]) == 6
    assert _active(store) == 0


@pytest.mark.skipif(os.name != "nt", reason="Job Object accounting is Windows-only")
def test_accounting_is_read_before_the_job_handle_is_closed(env, monkeypatch):
    from ai_coordinator.process import WindowsProcessController

    store, proj, _ = env
    order = []
    real_query = process.query_job_accounting
    real_close = WindowsProcessController.close_handle

    def query(job_handle):
        order.append(("query", job_handle))
        return real_query(job_handle)

    def close(handle):
        order.append(("close", handle))
        return real_close(handle)

    monkeypatch.setattr(process, "query_job_accounting", query)
    monkeypatch.setattr(WindowsProcessController, "close_handle", staticmethod(close))
    assert governed_exec(store, proj, [sys.executable, "-c", "pass"]) == 0
    assert [step for step, _ in order] == ["query", "close"]
    assert order[0][1] == order[1][1]  # the same governed Job


def test_launch_prints_no_finished_line(env, monkeypatch, capsys):
    store, proj, _ = env
    queried = []
    monkeypatch.setattr(process, "query_job_accounting", lambda job_handle: queried.append(job_handle))
    monkeypatch.setattr(cli, "scope", lambda *_, **__: {})
    monkeypatch.setattr(cli, "launcher", lambda *_: [sys.executable, "-c", "import sys; sys.exit(4)"])
    capsys.readouterr()  # only what launch itself writes counts
    assert cli.launch(store, {}, "codex", str(proj)) == 4
    assert capsys.readouterr().err == ""
    assert queried == []
    assert _active(store) == 0


@pytest.mark.skipif(os.name != "nt", reason="Job Object containment is Windows-only")
def test_exec_runs_the_whole_tree_inside_a_job_and_can_only_tighten_processes(env):
    store, proj, _ = env
    # Explicit prototypes: without them the GetCurrentProcess pseudo-handle is truncated on x64.
    in_job = (
        "import ctypes, ctypes.wintypes as w, sys\n"
        "k = ctypes.WinDLL('kernel32')\n"
        "k.GetCurrentProcess.restype = w.HANDLE\n"
        "k.IsProcessInJob.argtypes = [w.HANDLE, w.HANDLE, ctypes.POINTER(w.BOOL)]\n"
        "flag = w.BOOL()\n"
        "ok = k.IsProcessInJob(k.GetCurrentProcess(), None, ctypes.byref(flag))\n"
        "sys.exit(8 if not ok else (0 if flag.value else 9))\n"
    )
    assert governed_exec(store, proj, [sys.executable, "-c", in_job]) == 0
    # With a one-process budget the governed child cannot spawn another process. This is
    # the Job Object ActiveProcessLimit path, which Windows reports as winerror 1816.
    spawn = (
        "import subprocess, sys\n"
        "try:\n"
        "    subprocess.run([sys.executable, '-c', 'pass'], check=True)\n"
        "except OSError as exc:\n"
        "    sys.exit(40 if getattr(exc, 'winerror', None) == 1816 else 41)\n"
        "sys.exit(0)\n"
    )
    assert governed_exec(store, proj, [sys.executable, "-c", spawn], max_processes=1) == 40
    assert _active(store) == 0


def test_heavy_work_is_refused_in_restricted_band_without_wait(env):
    store, proj, load = env
    load["cpu"] = 87.0  # restricted band
    with pytest.raises(ResourceGovernorError) as exc:
        governed_exec(store, proj, [sys.executable, "-c", "pass"])
    assert exc.value.reason == "heavy_activity_blocked"
    # Light work is still admitted in the same band.
    assert governed_exec(store, proj, [sys.executable, "-c", "pass"], weight="light") == 0


def test_retryable_denial_waits_until_pressure_drops(env, capsys):
    store, proj, load = env
    load["cpu"] = 87.0
    clock = {"t": 0.0}

    def fake_sleep(seconds):
        clock["t"] += seconds
        load["cpu"] = 30.0  # pressure clears while waiting

    code = governed_exec(store, proj, [sys.executable, "-c", "pass"], wait_seconds=30.0,
                         sleep=fake_sleep, clock=lambda: clock["t"])
    assert code == 0
    events = [json.loads(line) for line in capsys.readouterr().err.strip().splitlines()]
    # The snapshot double carries no cpu_source ("unknown"), so the wait is labelled as not measured;
    # its numbers are taken as given, so both bases are this probe.
    assert events[0] == {"governed_exec": "waiting", "reason": "heavy_activity_blocked", "retry_in_s": 2.0,
                         "cpu_source": "unknown", "cpu_medida": "nao", "ram_medida": "sim",
                         "cpu_base": "current_probe", "ram_base": "current_probe"}
    assert [event["governed_exec"] for event in events][-2:] == ["admitted", "finished"]


def test_wait_is_bounded(env):
    store, proj, load = env
    load["cpu"] = 87.0
    clock = {"t": 0.0}

    def fake_sleep(seconds):
        clock["t"] += seconds

    with pytest.raises(ResourceGovernorError):
        governed_exec(store, proj, [sys.executable, "-c", "pass"], wait_seconds=5.0,
                      sleep=fake_sleep, clock=lambda: clock["t"])
    assert clock["t"] == pytest.approx(5.0)


@pytest.mark.parametrize("kwargs", [
    {"argv": []},
    {"weight": "extreme"},
    {"max_processes": 0},
    {"reserve_ram_mib": -1},
    {"wait_seconds": -1.0},
])
def test_invalid_requests_are_rejected_before_admission(env, kwargs):
    store, proj, _ = env
    argv = kwargs.pop("argv", [sys.executable, "-c", "pass"])
    with pytest.raises(ValueError):
        governed_exec(store, proj, argv, **kwargs)
    assert _active(store) == 0


def test_cli_exec_passes_arguments_after_double_dash(env, monkeypatch, capsys):
    store, proj, _ = env
    monkeypatch.setattr("sys.argv", [
        "ai-coordinator", "--root", str(store.root), "exec", "--project", str(proj), "--weight", "medium",
        "--", sys.executable, "-c", "import sys; sys.exit(len(sys.argv))", "a", "b",
    ])
    assert main() == 3
