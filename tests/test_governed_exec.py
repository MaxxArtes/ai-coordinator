"""Development commands (test suites, builds) admitted and contained by the Resource Governor."""
import json
import os
import sys

import pytest

from ai_coordinator.cli import governed_exec, main
from ai_coordinator.governor import ResourceGovernorError, SystemSnapshot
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


def test_exec_returns_child_code_reports_admission_and_releases_lease(env, capsys):
    store, proj, _ = env
    code = governed_exec(store, proj, [sys.executable, "-c", "import sys; sys.exit(3)"])
    assert code == 3
    admitted = json.loads(capsys.readouterr().err.strip().splitlines()[-1])
    assert admitted["governed_exec"] == "admitted" and admitted["weight"] == "heavy"
    assert admitted["containment"] == ("job_object" if os.name == "nt" else "lease_only")
    assert "os_pressure_level" in admitted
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
    # The snapshot double carries no cpu_source ("unknown"), so the wait is labelled as not measured.
    assert events[0] == {"governed_exec": "waiting", "reason": "heavy_activity_blocked", "retry_in_s": 2.0,
                         "cpu_source": "unknown", "cpu_medida": "nao", "ram_medida": "sim"}
    assert events[-1]["governed_exec"] == "admitted"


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
