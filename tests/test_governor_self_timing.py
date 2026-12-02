"""Admission self-timing: measured by the governor, returned to the caller, never persisted."""
import sqlite3
import threading
import time

import pytest

from ai_coordinator.governor import (
    ADMISSION_TIMING_KEYS,
    ResourceGovernor,
    ResourceGovernorError,
    SystemSnapshot,
)

PROBE_SECONDS = 0.030


def _snap(cpu_used: float) -> SystemSnapshot:
    return SystemSnapshot(
        cpu_used_pct=cpu_used, cpu_free_pct=round(100.0 - cpu_used, 2),
        ram_used_pct=40.0, ram_free_pct=60.0, ram_total_mb=16384, ram_avail_mb=9830,
        disk_free_gb=100.0, disk_used_pct=50.0,
        observed_at="2026-12-01T21:00:00.000000Z", probe_duration_ms=1.0, cpu_source="GetSystemTimes",
    )


def _sleep_at_least(seconds: float) -> None:
    # Checked against the same clock the governor uses, so a coarse OS timer
    # waking a little early cannot make the measured phase shorter than asked.
    deadline = time.perf_counter() + seconds
    while time.perf_counter() < deadline:
        time.sleep(0.005)


def _no_os_pressure():
    raise OSError("os pressure probe disabled in this test")


@pytest.fixture
def gov(tmp_path):
    db_path = tmp_path / "gov" / "governor.sqlite"
    db_path.parent.mkdir(parents=True)
    mem = sqlite3.connect(":memory:")
    state = {"cpu": 20.0, "probe_calls": 0}

    def slow_probe():
        state["probe_calls"] += 1
        _sleep_at_least(PROBE_SECONDS)
        return _snap(state["cpu"])

    governor = ResourceGovernor(mem, tmp_path, shared_db_path=db_path, probe_fn=slow_probe,
                                os_pressure_fn=_no_os_pressure)
    mem.close()
    governor.state = state
    try:
        yield governor
    finally:
        governor.close()


def _assert_timing(timing, *, lock_scope="admission"):
    for key in ADMISSION_TIMING_KEYS:
        assert key in timing, key
    assert timing["timing_unit"] == "ms" and timing["timing_source"] == "time.perf_counter"
    assert isinstance(timing["timing_observed_at_ms"], int)
    assert timing["lock_scope"] == lock_scope
    assert timing["system_probe_ms"] >= PROBE_SECONDS * 1000
    # The OS pressure probe ran (and failed): its duration is measured, not unknown.
    assert timing["os_pressure_probe_ms"] is not None and timing["os_pressure_probe_ms"] >= 0
    if lock_scope == "admission":
        # The CPU/RAM probe runs inside BEGIN IMMEDIATE, so it is part of the lock hold.
        assert timing["lock_hold_ms"] >= PROBE_SECONDS * 1000
        assert timing["lock_hold_ms"] >= timing["system_probe_ms"]
        assert timing["lock_wait_ms"] is not None and timing["lock_wait_ms"] >= 0
        parts = timing["os_pressure_probe_ms"] + timing["lock_wait_ms"] + timing["lock_hold_ms"]
        assert timing["admission_ms"] >= parts - 0.01  # 3-decimal rounding of each part
    else:
        assert timing["lock_wait_ms"] is None and timing["lock_hold_ms"] is None
        assert timing["admission_ms"] >= timing["system_probe_ms"]


def _dump(gov):
    return "\n".join(gov.db.iterdump())


def test_lease_carries_self_timing_and_nothing_new_is_persisted(gov):
    before = _dump(gov)
    lease = gov.acquire_lease(task_id="t", project="lab")
    try:
        _assert_timing(lease)
        assert gov.state["probe_calls"] == 1
        after = _dump(gov)
        for key in (*ADMISSION_TIMING_KEYS, "timing_source", "lock_scope"):
            assert key not in before and key not in after
        detail = gov.db.execute(
            "SELECT detail FROM resource_governor_events WHERE event_type='acquired'"
        ).fetchone()[0]
        assert detail == f"lease={lease['lease_id']}"
    finally:
        gov.release_lease(lease["lease_id"])


def test_refusal_carries_the_same_timing_keys(gov):
    gov.state["cpu"] = 99.0  # emergency band
    with pytest.raises(ResourceGovernorError) as denied:
        gov.acquire_lease(task_id="t", project="lab")
    error = denied.value
    assert error.reason == "saturation_emergency"
    _assert_timing(error.timing)
    # The refusal details carry the same values.
    for key, value in error.timing.items():
        assert error.snapshot[key] == value
    # The persisted 'denied' row is the same text as before: no timing in it.
    [(detail,)] = gov.db.execute(
        "SELECT detail FROM resource_governor_events WHERE event_type='denied'"
    ).fetchall()
    assert "_ms" not in detail and "timing" not in detail
    assert not gov.db.in_transaction


def test_lock_owned_by_the_caller_is_labelled_not_measured(gov):
    gov.db.execute("BEGIN IMMEDIATE")
    try:
        lease = gov.acquire_lease(task_id="t", project="lab")
        gov.db.commit()
    except Exception:
        gov.db.rollback()
        raise
    _assert_timing(lease, lock_scope="caller_transaction")
    gov.release_lease(lease["lease_id"])


LOCK_HOLD_SECONDS = 0.050
OS_PRESSURE_SECONDS = 0.020


class _BeginAnnouncingDb:
    """Forwards everything to the governor's real connection; signals when BEGIN IMMEDIATE starts."""

    def __init__(self, real, begun):
        self._real = real
        self._begun = begun

    def execute(self, sql, *args):
        if sql.strip().upper() == "BEGIN IMMEDIATE":
            self._begun.set()
        return self._real.execute(sql, *args)

    def __getattr__(self, name):
        return getattr(self._real, name)


def test_lock_wait_measures_another_writer_holding_the_shared_db(gov, tmp_path):
    # Another runtime holds the shared governor DB's write lock. It lets go only
    # LOCK_HOLD_SECONDS after the governor's BEGIN IMMEDIATE has started, so the
    # real SQLite busy wait is at least that long, whatever the machine load.
    other = sqlite3.connect(tmp_path / "gov" / "governor.sqlite", timeout=20.0,
                            isolation_level=None, check_same_thread=False)
    other.execute("BEGIN IMMEDIATE")
    begun = threading.Event()

    def release():
        try:
            begun.wait(30)
            _sleep_at_least(LOCK_HOLD_SECONDS)
        finally:
            other.execute("COMMIT")

    real_db = gov.db
    gov.db = _BeginAnnouncingDb(real_db, begun)
    holder = threading.Thread(target=release, daemon=True)
    holder.start()
    try:
        lease = gov.acquire_lease(task_id="t", project="lab")
    finally:
        holder.join(30)
        gov.db = real_db
        other.close()
    try:
        _assert_timing(lease)
        # Catches a constant 0 and a wait folded into lock_hold_ms (then the parts
        # would exceed admission_ms, which _assert_timing checks).
        assert lease["lock_wait_ms"] >= LOCK_HOLD_SECONDS * 1000
    finally:
        gov.release_lease(lease["lease_id"])


def test_os_pressure_probe_time_is_measured(gov):
    def slow_failing_probe():
        _sleep_at_least(OS_PRESSURE_SECONDS)
        raise OSError("slow os pressure probe failure")

    gov._os_pressure_fn = slow_failing_probe
    lease = gov.acquire_lease(task_id="t", project="lab")
    try:
        _assert_timing(lease)
        assert lease["os_pressure_probe_ms"] >= OS_PRESSURE_SECONDS * 1000
    finally:
        gov.release_lease(lease["lease_id"])


def test_rebalance_reports_its_probe_duration(gov):
    lease = gov.acquire_lease(task_id="t", project="lab")
    try:
        result = gov.rebalance_active_job(None, lease["lease_id"])
        assert result["probe_duration_ms"] >= PROBE_SECONDS * 1000
        assert result["probe_duration_source"] == "time.perf_counter"
        # Same decision as without timing: 75% cap / 1 active lease.
        assert result["applied_cpu_cap_pct"] == 75.0 and result["job_updated"] is False
    finally:
        gov.release_lease(lease["lease_id"])
