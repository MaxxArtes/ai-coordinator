"""Tests for Desktop ConPTY / TerminalManager integration with Global ResourceGovernor."""

from __future__ import annotations

import ctypes
import json
import os
import sys
import time
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from ai_coordinator.governor import ResourceGovernor, SystemSnapshot
if sys.platform == "win32":
    from ai_coordinator.process import (
        JOBOBJECT_CPU_RATE_CONTROL_INFORMATION,
        JOBOBJECT_EXTENDED_LIMIT_INFORMATION,
        JobObjectCpuRateControlInformation,
        JobObjectExtendedLimitInformation,
    )
from ai_coordinator.storage import Store
from desktop.auth.authorizer import DesktopAuthorizer
from desktop.auth.profile import DesktopProfileManager
from desktop.ipc.server import BaseTransport, SecureIPCServer
from desktop.terminal.manager import TerminalManager, TerminalStartError
from desktop.terminal.session import SessionKind


def _wait_until(predicate, timeout: float = 15.0, interval: float = 0.05) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return bool(predicate())


def _snap(cpu_used: float = 20.0, ram_used: float = 40.0) -> SystemSnapshot:
    return SystemSnapshot(
        cpu_used_pct=cpu_used,
        cpu_free_pct=round(100.0 - cpu_used, 2),
        ram_used_pct=ram_used,
        ram_free_pct=round(100.0 - ram_used, 2),
        ram_total_mb=16384,
        ram_avail_mb=int(16384 * (100.0 - ram_used) / 100.0),
        disk_free_gb=100.0,
        disk_used_pct=40.0,
        observed_at="2026-11-30T16:00:00Z",
        probe_duration_ms=1.0,
    )


def _query_job_cpu_rate_pct(job_handle: int) -> float:
    k32 = ctypes.windll.kernel32
    info = JOBOBJECT_CPU_RATE_CONTROL_INFORMATION()
    ret_len = ctypes.c_ulong(0)
    ok = k32.QueryInformationJobObject(
        ctypes.c_void_p(job_handle),
        JobObjectCpuRateControlInformation,
        ctypes.byref(info),
        ctypes.sizeof(info),
        ctypes.byref(ret_len),
    )
    assert ok, f"QueryInformationJobObject CPU failed: {ctypes.GetLastError()}"
    return round(info.CpuRate / 100.0, 2)


def _query_job_memory_limit(job_handle: int) -> int:
    k32 = ctypes.windll.kernel32
    info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
    ret_len = ctypes.c_ulong(0)
    ok = k32.QueryInformationJobObject(
        ctypes.c_void_p(job_handle),
        JobObjectExtendedLimitInformation,
        ctypes.byref(info),
        ctypes.sizeof(info),
        ctypes.byref(ret_len),
    )
    assert ok, f"QueryInformationJobObject Extended failed: {ctypes.GetLastError()}"
    return int(info.JobMemoryLimit)


@pytest.fixture
def desktop_gov_env(tmp_path, monkeypatch):
    gov_dir = tmp_path / "shared_governor"
    gov_dir.mkdir(parents=True, exist_ok=True)
    from ai_coordinator import governor
    monkeypatch.setattr(governor, "resolve_global_governor_db", lambda root: gov_dir / "governor.sqlite")

    profiles = DesktopProfileManager(root_dir=tmp_path / "profiles")
    authorizer = DesktopAuthorizer(profile_manager=profiles)
    token = authorizer.issue_session("default")
    project = tmp_path / "repo"
    project.mkdir(parents=True, exist_ok=True)
    profiles.authorize_project("default", project)

    state = {"cpu": 20.0, "ram": 40.0}
    gov = ResourceGovernor(
        None,
        tmp_path / "gov_root",
        probe_fn=lambda: _snap(state["cpu"], state["ram"]),
    )
    mgr = TerminalManager(authorizer=authorizer, governor=gov, governor_root=tmp_path / "gov_root")
    mgr.create_tab(token=token, tab_id="tab-gov", title="Governor Tab", project_path=project)

    yield {
        "mgr": mgr,
        "gov": gov,
        "state": state,
        "token": token,
        "project": project,
        "tmp_path": tmp_path,
        "authorizer": authorizer,
    }

    mgr.terminate_all()
    mgr.close_governor()
    gov.close()


def test_desktop_terminal_acquires_attaches_and_releases_global_lease(desktop_gov_env, monkeypatch):
    monkeypatch.setenv("COORDINATOR_PTY_BACKEND", "pipe")
    mgr, gov, token = desktop_gov_env["mgr"], desktop_gov_env["gov"], desktop_gov_env["token"]

    cmd = [sys.executable, "-u", "-c", "import time; print('ALIVE'); time.sleep(5)"]
    sess = mgr.create_terminal(token=token, tab_id="tab-gov", pane_id=0, command=cmd)
    assert sess.lease_id is not None

    st = gov.status()
    assert st["active_leases_count"] == 1
    assert st["active_leases"][0]["lease_id"] == sess.lease_id
    assert st["active_leases"][0]["worker_pid"] == sess.pid
    assert st["active_leases"][0]["worker_create_time"] == sess.identity.create_time_ns

    assert mgr.close_terminal(sess.session_id) is True
    assert gov.status()["active_leases_count"] == 0


def test_desktop_terminal_natural_exit_releases_lease_before_tab_close(desktop_gov_env, monkeypatch):
    monkeypatch.setenv("COORDINATOR_PTY_BACKEND", "pipe")
    mgr, gov, token = desktop_gov_env["mgr"], desktop_gov_env["gov"], desktop_gov_env["token"]

    cmd = [sys.executable, "-u", "-c", "print('QUICK_EXIT')"]
    sess = mgr.create_terminal(token=token, tab_id="tab-gov", pane_id=0, command=cmd)
    assert _wait_until(lambda: not sess.is_alive)
    assert _wait_until(lambda: gov.status()["active_leases_count"] == 0)


@pytest.mark.skipif(sys.platform != "win32", reason="Requires Windows Job Object accounting")
def test_desktop_keeps_lease_until_remaining_job_process_exits(desktop_gov_env, monkeypatch):
    monkeypatch.setenv("COORDINATOR_PTY_BACKEND", "pipe")
    mgr, gov, token = desktop_gov_env["mgr"], desktop_gov_env["gov"], desktop_gov_env["token"]
    cmd = [
        sys.executable, "-u", "-c",
        "import subprocess, sys, time; "
        "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(3)'], "
        "stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); "
        "time.sleep(0.4)",
    ]
    sess = mgr.create_terminal(token=token, tab_id="tab-gov", pane_id=0, command=cmd)
    assert _wait_until(lambda: not sess.is_alive, timeout=2)
    mgr.rebalance_governed_terminals()
    assert gov.status()["active_leases_count"] == 1
    assert _wait_until(lambda: gov.status()["active_leases_count"] == 0, timeout=5)


@pytest.mark.skipif(sys.platform != "win32", reason="Win32 Job Object CPU rate control requires Windows ConPTY")
def test_conpty_human_terminal_keeps_no_ram_cap_and_dynamically_rebalances_cpu(desktop_gov_env, monkeypatch):
    monkeypatch.setenv("COORDINATOR_PTY_BACKEND", "conpty")
    mgr, gov, token = desktop_gov_env["mgr"], desktop_gov_env["gov"], desktop_gov_env["token"]

    cmd = [sys.executable, "-u", "-c", "import time; print('CONPTY_GOV'); time.sleep(10)"]
    s1 = mgr.create_terminal(
        token=token, tab_id="tab-gov", pane_id=0, kind=SessionKind.HUMAN_TERMINAL, command=cmd
    )
    assert s1.job_handle is not None
    assert _query_job_memory_limit(s1.job_handle) == 0
    assert _query_job_cpu_rate_pct(s1.job_handle) == 75.0

    s2 = mgr.create_terminal(
        token=token, tab_id="tab-gov", pane_id=1, kind=SessionKind.HUMAN_TERMINAL, command=cmd
    )
    assert s2.job_handle is not None
    assert gov.status()["active_leases_count"] == 2
    assert _query_job_cpu_rate_pct(s1.job_handle) == 37.5
    assert _query_job_cpu_rate_pct(s2.job_handle) == 37.5

    assert mgr.close_terminal(s2.session_id) is True
    assert gov.status()["active_leases_count"] == 1
    assert _query_job_cpu_rate_pct(s1.job_handle) == 75.0


def test_desktop_terminal_emergency_saturation_refused_fail_closed(desktop_gov_env, monkeypatch):
    monkeypatch.setenv("COORDINATOR_PTY_BACKEND", "pipe")
    mgr, gov, state, token = (
        desktop_gov_env["mgr"],
        desktop_gov_env["gov"],
        desktop_gov_env["state"],
        desktop_gov_env["token"],
    )
    state["cpu"] = 97.0  # Emergency band (>= 95% / reserve breached)

    class _DummyTransport(BaseTransport):
        def __init__(self):
            self.diags = []

        def read_message(self):
            return None

        def write_message(self, message: str) -> bool:
            return True

        def log_diagnostic(self, text: str) -> None:
            self.diags.append(text)

    transport = _DummyTransport()
    server = SecureIPCServer(transport=transport, session_token=token, terminal_manager=mgr)

    payload = {
        "jsonrpc": "2.0",
        "id": 99,
        "method": "terminal.create_session",
        "session_token": token,
        "params": {"tab_id": "tab-gov", "pane_id": 0, "command": [sys.executable, "-c", "print(1)"]},
    }
    resp = server.handle_raw_payload(json.dumps(payload))
    assert resp.error is not None
    assert resp.error["data"] == {
        "field": "terminal",
        "reason": "start_failed",
        "stage": "governor",
        "exception_type": "ResourceGovernorError",
        "error_code": None,
    }
    assert str(desktop_gov_env["project"]) not in json.dumps(resp.error)
    assert gov.status()["active_leases_count"] == 0
    assert any("stage=governor" in d for d in transport.diags)


def test_desktop_and_core_store_share_global_concurrency_authority(desktop_gov_env, monkeypatch):
    monkeypatch.setenv("COORDINATOR_PTY_BACKEND", "pipe")
    mgr, gov, token, tmp_path = (
        desktop_gov_env["mgr"],
        desktop_gov_env["gov"],
        desktop_gov_env["token"],
        desktop_gov_env["tmp_path"],
    )

    store = Store(tmp_path / "core_root")
    try:
        task_id = store.new(desktop_gov_env["project"], "Shared cap test")["id"]
        # Fill 3 of 4 global slots from Core Store
        acquired = [
            store.governor.acquire_lease(task_id=task_id, project=str(desktop_gov_env["project"]), profile="codex")
            for _ in range(3)
        ]
        assert gov.status()["active_leases_count"] == 3

        # 4th slot succeeds via Desktop TerminalManager
        cmd = [sys.executable, "-u", "-c", "import time; time.sleep(5)"]
        s1 = mgr.create_terminal(token=token, tab_id="tab-gov", pane_id=0, command=cmd)
        assert s1.lease_id is not None
        assert gov.status()["active_leases_count"] == 4

        # 5th slot must be denied fail-closed by the shared global authority
        with pytest.raises(TerminalStartError) as exc_info:
            mgr.create_terminal(token=token, tab_id="tab-gov", pane_id=1, command=cmd)
        assert exc_info.value.stage == "governor"
        assert exc_info.value.exception_type == "ResourceGovernorError"

        for item in acquired:
            store.governor.release_lease(item["lease_id"])
    finally:
        store.governor.close()
        store.db.close()


@pytest.mark.skipif(sys.platform != "win32", reason="Win32 Job Object CPU rate control requires Windows ConPTY")
def test_desktop_rebalances_on_external_pressure_without_ipc_requests(desktop_gov_env, monkeypatch):
    monkeypatch.setenv("COORDINATOR_PTY_BACKEND", "conpty")
    mgr, state, token = desktop_gov_env["mgr"], desktop_gov_env["state"], desktop_gov_env["token"]

    cmd = [sys.executable, "-u", "-c", "import time; print('MON'); time.sleep(10)"]
    sess = mgr.create_terminal(token=token, tab_id="tab-gov", pane_id=0, command=cmd)
    assert _query_job_cpu_rate_pct(sess.job_handle) == 75.0

    # 92% usage violates the default 10% reserve and enters EMERGENCY.
    state["cpu"] = 92.0
    assert _wait_until(lambda: _query_job_cpu_rate_pct(sess.job_handle) == 15.0, timeout=4)

def test_worker_attachment_failure_stops_terminal_and_releases_lease(desktop_gov_env, monkeypatch):
    monkeypatch.setenv("COORDINATOR_PTY_BACKEND", "pipe")
    mgr, gov, token = desktop_gov_env["mgr"], desktop_gov_env["gov"], desktop_gov_env["token"]

    def fail_attach(*args):
        raise RuntimeError("attachment failed")

    monkeypatch.setattr(gov, "attach_worker", fail_attach)
    cmd = [sys.executable, "-c", "import time; time.sleep(5)"]
    with pytest.raises(TerminalStartError):
        mgr.create_terminal(token=token, tab_id="tab-gov", pane_id=0, command=cmd)
    assert gov.status()["active_leases_count"] == 0
    assert not mgr.sessions
