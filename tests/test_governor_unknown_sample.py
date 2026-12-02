"""Diagnostic events never record an unknown CPU/RAM reading as 0."""
from dataclasses import replace
import json
import sqlite3

import pytest

from ai_coordinator.governor import UNKNOWN_SAMPLE_PCT, ResourceGovernor, SystemSnapshot


def _snap(cpu_used=25.0, ram_used=40.0, cpu_source="GetSystemTimes", ram_total_mb=16384):
    return SystemSnapshot(
        cpu_used_pct=cpu_used,
        cpu_free_pct=round(100.0 - cpu_used, 2),
        ram_used_pct=ram_used,
        ram_free_pct=round(100.0 - ram_used, 2),
        ram_total_mb=ram_total_mb,
        ram_avail_mb=int(ram_total_mb * (100.0 - ram_used) / 100.0),
        disk_free_gb=100.0,
        disk_used_pct=50.0,
        observed_at="2026-12-01T21:00:00.000000Z",
        probe_duration_ms=120.0,
        cpu_source=cpu_source,
    )


@pytest.fixture
def gov(tmp_path):
    db_path = tmp_path / "gov" / "governor.sqlite"
    db_path.parent.mkdir(parents=True)
    mem = sqlite3.connect(":memory:")
    probe = {"fn": _snap}
    governor = ResourceGovernor(mem, tmp_path, shared_db_path=db_path, probe_fn=lambda: probe["fn"]())
    mem.close()
    governor.probe = probe
    try:
        yield governor
    finally:
        governor.close()


def _row(gov, event_id):
    cpu, ram, detail = gov.db.execute(
        "SELECT cpu_used_pct, ram_used_pct, detail FROM resource_governor_events WHERE id=?", (event_id,)
    ).fetchone()
    return cpu, ram, json.loads(detail)


def test_sentinel_is_never_a_valid_percentage():
    assert UNKNOWN_SAMPLE_PCT < 0.0


def test_probe_failure_stores_the_sentinel_and_null_markers(gov):
    def broken():
        raise OSError("GetSystemTimes winerror=5")

    gov.probe["fn"] = broken
    event_id = gov.record_diagnostic_event("job_process_limit", {"lease_id": "x", "hits": 1})
    cpu, ram, detail = _row(gov, event_id)
    assert (cpu, ram) == (UNKNOWN_SAMPLE_PCT, UNKNOWN_SAMPLE_PCT)
    assert detail == {"lease_id": "x", "hits": 1, "cpu_used_pct": None, "ram_used_pct": None, "probe_error": "OSError"}

    # Rewriting the hit count keeps the explanation of the sentinel.
    gov.update_diagnostic_event(event_id, {"lease_id": "x", "hits": 5})
    cpu, ram, detail = _row(gov, event_id)
    assert (cpu, ram) == (UNKNOWN_SAMPLE_PCT, UNKNOWN_SAMPLE_PCT)
    assert detail == {"lease_id": "x", "hits": 5, "cpu_used_pct": None, "ram_used_pct": None, "probe_error": "OSError"}


def test_labelled_unavailable_readings_are_unknown_too(gov):
    gov.probe["fn"] = lambda: _snap(cpu_used=0.0, cpu_source="unavailable;GetSystemTimes_failed")
    event_id = gov.record_diagnostic_event("job_process_limit_degraded", {"lease_id": "y"})
    cpu, ram, detail = _row(gov, event_id)
    assert (cpu, ram) == (UNKNOWN_SAMPLE_PCT, 40.0)
    assert detail == {"lease_id": "y", "cpu_used_pct": None,
                      "probe_error": "cpu_source=unavailable;GetSystemTimes_failed"}

    gov.probe["fn"] = lambda: _snap(ram_used=0.0, ram_total_mb=0)
    event_id = gov.record_diagnostic_event("job_process_limit", {"lease_id": "z"})
    cpu, ram, detail = _row(gov, event_id)
    assert (cpu, ram) == (25.0, UNKNOWN_SAMPLE_PCT)
    assert detail == {"lease_id": "z", "ram_used_pct": None, "probe_error": "ram_total_mb=0"}


def test_none_readings_of_a_failed_probe_store_the_sentinel(gov):
    # What probe_system_snapshot returns when GetSystemTimes and GlobalMemoryStatusEx fail.
    gov.probe["fn"] = lambda: replace(
        _snap(cpu_source="unavailable;GetSystemTimes_failed"),
        cpu_used_pct=None, cpu_free_pct=None, ram_used_pct=None, ram_free_pct=None,
        ram_total_mb=None, ram_avail_mb=None, ram_source="unavailable;GlobalMemoryStatusEx_failed;winerror=5",
    )
    event_id = gov.record_diagnostic_event("job_process_limit", {"lease_id": "n"})
    cpu, ram, detail = _row(gov, event_id)
    assert (cpu, ram) == (UNKNOWN_SAMPLE_PCT, UNKNOWN_SAMPLE_PCT)
    assert detail == {"lease_id": "n", "cpu_used_pct": None, "ram_used_pct": None,
                      "probe_error": "cpu_source=unavailable;GetSystemTimes_failed; "
                                     "ram_source=unavailable;GlobalMemoryStatusEx_failed;winerror=5"}


def test_a_real_reading_is_stored_as_is_with_an_untouched_detail(gov):
    gov.probe["fn"] = lambda: _snap(cpu_used=0.0, ram_used=12.5)
    event_id = gov.record_diagnostic_event("job_process_limit", {"lease_id": "w", "hits": 2})
    cpu, ram, detail = _row(gov, event_id)
    # A measured 0% CPU is a valid reading, distinct from the sentinel.
    assert (cpu, ram) == (0.0, 12.5)
    assert detail == {"lease_id": "w", "hits": 2}
    gov.update_diagnostic_event(event_id, {"lease_id": "w", "hits": 3})
    assert _row(gov, event_id)[2] == {"lease_id": "w", "hits": 3}
