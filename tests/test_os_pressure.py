import os
import sys

import pytest

from ai_coordinator.os_pressure import (
    COUNT_FIELDS, OsPressureSnapshot, PressureThresholds, assess_os_pressure, probe_os_pressure,
)


def snap(**values):
    base = dict(platform="windows", observed_at_ms=1, probe_duration_ms=1.0)
    return OsPressureSnapshot(**{**base, **values})


def test_real_probe_reports_sources_coverage_and_stays_cheap():
    first = probe_os_pressure()
    assert first.probe_duration_ms < 250.0, first
    for name, covered in first.coverage().items():
        assert covered == (first.sources[name] != "unavailable"), (name, first.sources)
    if os.name == "nt":
        assert all(first.coverage().values()), first.sources
        assert first.commit_limit_enforced is True
        assert 0 < first.commit_used_bytes <= first.commit_limit_bytes
        assert first.processes >= 1 and first.threads >= first.processes and first.handles > 0
        assert first.sources["console_hosts"].startswith("Toolhelp32")
    elif sys.platform.startswith("linux"):
        assert first.processes >= 1 and first.threads >= 1
        assert first.commit_limit_enforced in (True, False, None)
    else:
        # Unsupported dimensions stay unknown; they are never reported as zero.
        assert first.handles is None and first.sources["handles"] == "unavailable"
    data = first.to_dict()
    assert set(data["coverage"]) == {"commit_used_bytes", "commit_limit_bytes", *COUNT_FIELDS}


def test_commit_bands_only_when_the_limit_is_enforced():
    gib = 1 << 30
    assert assess_os_pressure(snap(commit_used_bytes=80 * gib, commit_limit_bytes=100 * gib,
                                   commit_limit_enforced=True))["level"] == "normal"
    warn = assess_os_pressure(snap(commit_used_bytes=90 * gib, commit_limit_bytes=100 * gib,
                                   commit_limit_enforced=True))
    assert warn["level"] == "warn" and warn["signals"][0]["dimension"] == "commit"
    critical = assess_os_pressure(snap(commit_used_bytes=96 * gib, commit_limit_bytes=100 * gib,
                                       commit_limit_enforced=True))
    assert critical["level"] == "critical" and critical["advisory_only"] is True
    # Linux heuristic overcommit: CommitLimit is not enforced, so it is observed, not assessed.
    relaxed = assess_os_pressure(snap(commit_used_bytes=99 * gib, commit_limit_bytes=100 * gib,
                                      commit_limit_enforced=False))
    assert relaxed["level"] == "normal" and "commit" in relaxed["observed_only"]


def test_unknown_dimensions_are_never_treated_as_zero_or_healthy():
    result = assess_os_pressure(snap())
    assert set(result["unknown"]) == {"commit", *COUNT_FIELDS}
    assert result["signals"] == [] and result["level"] == "normal"


def test_counts_without_os_limit_are_observed_unless_threshold_is_explicit():
    values = dict(handles=180_000, threads=4_700, processes=350, console_hosts=40)
    observed = assess_os_pressure(snap(**values))
    assert set(observed["observed_only"]) == set(COUNT_FIELDS) and observed["signals"] == []
    flagged = assess_os_pressure(snap(**values), PressureThresholds(console_hosts_warn=32))
    assert flagged["level"] == "warn"
    assert flagged["signals"] == [{"dimension": "console_hosts", "level": "warn", "value": 40, "threshold": 32}]


@pytest.mark.parametrize("kwargs", [
    {"commit_warn_pct": 96.0, "commit_critical_pct": 95.0},
    {"commit_warn_pct": 0.0},
    {"handles_warn": 0},
    {"threads_warn": 1.5},
])
def test_invalid_thresholds_are_rejected(kwargs):
    with pytest.raises(ValueError):
        PressureThresholds(**kwargs)
