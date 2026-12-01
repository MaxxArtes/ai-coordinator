"""Consultative OS-pressure (L2) integration with the Resource Governor admission path."""
import pytest

from ai_coordinator.governor import ResourceGovernorError, SystemSnapshot
from ai_coordinator.os_pressure import OsPressureSnapshot
from ai_coordinator.storage import Store

GIB = 1 << 30


def _snap(cpu_used: float, ram_used: float = 40.0) -> SystemSnapshot:
    return SystemSnapshot(
        cpu_used_pct=cpu_used, cpu_free_pct=round(100.0 - cpu_used, 2),
        ram_used_pct=ram_used, ram_free_pct=round(100.0 - ram_used, 2),
        ram_total_mb=16384, ram_avail_mb=int(16384 * (100.0 - ram_used) / 100.0),
        disk_free_gb=100.0, disk_used_pct=50.0,
        observed_at="2026-12-01T21:00:00.000000Z", probe_duration_ms=12.0,
    )


def _critical_commit() -> OsPressureSnapshot:
    return OsPressureSnapshot(
        platform="windows", observed_at_ms=1, probe_duration_ms=3.0,
        commit_used_bytes=97 * GIB, commit_limit_bytes=100 * GIB, commit_limit_enforced=True,
        handles=180_000, threads=4_800, processes=360, console_hosts=18,
        sources={"commit_used_bytes": "test", "commit_limit_bytes": "test"},
    )


@pytest.fixture
def governed(tmp_path):
    proj = tmp_path / "proj"
    proj.mkdir()
    store = Store(tmp_path / "coord")
    store.governor._probe_fn = lambda: _snap(30.0)
    try:
        yield store.governor, str(proj)
    finally:
        close = getattr(store, "close", None)
        if close:
            close()


def _advisory_events(gov):
    return [row[0] for row in gov.db.execute(
        "SELECT detail FROM resource_governor_events WHERE event_type='os_pressure_advisory'")]


def test_critical_os_pressure_is_reported_and_recorded_but_never_denies(governed):
    gov, proj = governed
    gov._os_pressure_fn = _critical_commit
    lease = gov.acquire_lease(task_id="t-critical", project=proj)
    advisory = lease["os_pressure"]
    assert advisory["advisory_only"] is True and advisory["level"] == "critical"
    assert advisory["signals"][0]["dimension"] == "commit"
    assert set(advisory["observed_only"]) == {"handles", "threads", "processes", "console_hosts"}
    assert "commit_used_bytes" in advisory["measured"]
    [detail] = _advisory_events(gov)
    assert detail.endswith("level=critical dims=commit") and lease["lease_id"] in detail
    gov.release_lease(lease["lease_id"])


def test_probe_failure_is_labelled_unknown_and_admission_is_unchanged(governed):
    gov, proj = governed

    def broken():
        raise OSError("GetPerformanceInfo winerror=5")

    gov._os_pressure_fn = broken
    lease = gov.acquire_lease(task_id="t-broken", project=proj)
    advisory = lease["os_pressure"]
    assert advisory["level"] == "unknown" and advisory["unknown"] == ["os_pressure_probe"]
    assert "GetPerformanceInfo winerror=5" in advisory["error"] and advisory["measured"] == []
    [detail] = _advisory_events(gov)
    assert detail.endswith("level=unknown dims=probe")
    gov.release_lease(lease["lease_id"])


def test_normal_pressure_adds_no_event_and_status_exposes_advisory(governed):
    gov, proj = governed
    gov._os_pressure_fn = lambda: OsPressureSnapshot(
        platform="windows", observed_at_ms=1, probe_duration_ms=2.0,
        commit_used_bytes=60 * GIB, commit_limit_bytes=100 * GIB, commit_limit_enforced=True,
    )
    lease = gov.acquire_lease(task_id="t-normal", project=proj)
    assert lease["os_pressure"]["level"] == "normal" and _advisory_events(gov) == []
    gov._os_pressure_fn = _critical_commit
    status = gov.status()
    # Advisory only: a critical L2 reading does not change the admission verdict.
    assert status["os_pressure"]["level"] == "critical" and status["admitting"] is True
    gov.release_lease(lease["lease_id"])


def test_denial_payload_carries_the_os_pressure_context(governed):
    gov, proj = governed
    gov._probe_fn = lambda: _snap(99.0)
    gov._os_pressure_fn = _critical_commit
    with pytest.raises(ResourceGovernorError) as exc:
        gov.acquire_lease(task_id="t-denied", project=proj)
    assert exc.value.reason == "saturation_emergency"
    assert exc.value.snapshot["os_pressure"]["level"] == "critical"
