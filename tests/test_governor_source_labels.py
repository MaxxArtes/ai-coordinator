"""RAM and disk figures of the system probe name their source; provenance derives from it.

A reading the probe could not take is None (unknown), never 0.
"""
from dataclasses import replace
import os
import sqlite3
import sys

import pytest

from ai_coordinator import governor
from ai_coordinator.governor import (
    GovernorConfig,
    ResourceGovernor,
    SystemSnapshot,
    classify_saturation_band,
    provenance_of,
    snapshot_provenance,
)
from ai_coordinator.telemetry import MetricProvenance

# Bound at collection time, before conftest replaces governor.probe_system_snapshot
# with a deterministic double for every test outside test_resource_governor.py.
from ai_coordinator.governor import probe_system_snapshot as real_probe_system_snapshot


def _snap(cpu_used=30.0, ram_used=40.0, ram_total_mb=16384, **labels):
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
        probe_duration_ms=1.0,
        **labels,
    )


@pytest.fixture
def gov(tmp_path):
    db_path = tmp_path / "gov" / "governor.sqlite"
    db_path.parent.mkdir(parents=True)
    mem = sqlite3.connect(":memory:")
    current = {"snap": _snap()}
    instance = ResourceGovernor(mem, tmp_path, shared_db_path=db_path, probe_fn=lambda: current["snap"])
    mem.close()
    instance.current = current
    try:
        yield instance
    finally:
        instance.close()


@pytest.mark.parametrize("source,expected", [
    ("GetSystemTimes", MetricProvenance.MEASURED),
    ("proc_stat", MetricProvenance.MEASURED),
    ("host_processor_info", MetricProvenance.MEASURED),
    ("GlobalMemoryStatusEx", MetricProvenance.MEASURED),
    ("/proc/meminfo", MetricProvenance.MEASURED),
    ("vm_stat", MetricProvenance.MEASURED),
    ("shutil.disk_usage", MetricProvenance.MEASURED),
    ("loadavg_estimate", MetricProvenance.ESTIMATED),
    ("loadavg_estimate;host_processor_info_error=OSError: kern_return=5", MetricProvenance.ESTIMATED),
    ("/proc/meminfo;MemFree_estimate", MetricProvenance.ESTIMATED),
    ("unavailable;GetSystemTimes_failed", MetricProvenance.UNKNOWN),
    ("unavailable;GlobalMemoryStatusEx_failed;winerror=5", MetricProvenance.UNKNOWN),
    ("unavailable", MetricProvenance.UNKNOWN),
    ("unknown", MetricProvenance.UNKNOWN),
    ("", MetricProvenance.UNKNOWN),
    (None, MetricProvenance.UNKNOWN),
    ("some_future_probe", MetricProvenance.UNKNOWN),  # never promoted to measured
])
def test_provenance_of_maps_onto_the_existing_metric_provenance_values(source, expected):
    assert provenance_of(source) == expected
    assert provenance_of(source) in MetricProvenance.ALL


def test_snapshot_built_without_a_probe_has_unknown_ram_and_disk_sources():
    snap = _snap()
    assert (snap.ram_source, snap.disk_source) == ("unknown", "unknown")
    assert snapshot_provenance(snap) == {"cpu_provenance": "unknown", "ram_provenance": "unknown",
                                         "disk_provenance": "unknown"}
    assert snapshot_provenance(object())["ram_provenance"] == "unknown"


def test_real_probe_labels_ram_and_disk_with_native_sources():
    snap = real_probe_system_snapshot(cpu_sample_seconds=0.05)
    if sys.platform == "win32":
        assert snap.ram_source == "GlobalMemoryStatusEx", snap
    elif sys.platform == "darwin":
        assert snap.ram_source == "vm_stat", snap
    elif os.path.isfile("/proc/meminfo"):
        assert snap.ram_source in ("/proc/meminfo", "/proc/meminfo;MemFree_estimate"), snap
    else:
        pytest.skip(f"no native RAM source declared for {sys.platform}")
    assert snap.disk_source == "shutil.disk_usage", snap
    assert snap.ram_total_mb > 0
    assert provenance_of(snap.disk_source) == MetricProvenance.MEASURED


def _break_every_memory_source(monkeypatch, tmp_path):
    def windows_failed():
        raise OSError("GlobalMemoryStatusEx_failed;winerror=5")

    def darwin_failed():
        raise TimeoutError("vm_stat timed out")

    monkeypatch.setattr(governor, "_sample_windows_memory", windows_failed)
    monkeypatch.setattr(governor, "_sample_darwin_memory", darwin_failed)
    monkeypatch.setattr(governor, "_MEMINFO_PATH", tmp_path / "no-meminfo")


def test_memory_probe_failure_is_labelled_unavailable_and_unknown(monkeypatch, tmp_path):
    _break_every_memory_source(monkeypatch, tmp_path)
    total_mb, avail_mb, used_pct, source = governor._sample_memory_detailed()
    assert (total_mb, avail_mb, used_pct) == (None, None, None)  # unknown, never 0
    assert governor._sample_memory() == (None, None, None)
    assert source.startswith("unavailable;"), source
    if os.name == "nt":
        assert "GlobalMemoryStatusEx_failed;winerror=5" in source
    if sys.platform == "darwin":
        assert "vm_stat_error=TimeoutError" in source
    assert provenance_of(source) == MetricProvenance.UNKNOWN

    snap = real_probe_system_snapshot(tmp_path, cpu_sample_seconds=0.05)
    assert snap.ram_source == source
    assert (snap.ram_total_mb, snap.ram_avail_mb, snap.ram_used_pct, snap.ram_free_pct) == (None, None, None, None)
    assert snapshot_provenance(snap)["ram_provenance"] == MetricProvenance.UNKNOWN


def _failed_ram(cpu_used):
    return replace(_snap(cpu_used=cpu_used, cpu_source="GetSystemTimes",
                         ram_source="unavailable;GlobalMemoryStatusEx_failed;winerror=5"),
                   ram_used_pct=None, ram_free_pct=None, ram_total_mb=None, ram_avail_mb=None)


def test_failed_memory_reading_is_no_evidence_of_headroom(gov):
    cfg = GovernorConfig()
    # Unknown RAM is left out of the thresholds and lifts the band to at least restricted;
    # a known CPU still decides anything stricter.
    # 90% leaves exactly the 10% CPU reserve (critical); 92% breaks it (emergency).
    for cpu_used, band in ((30.0, "restricted"), (80.0, "restricted"), (88.0, "restricted"),
                           (90.0, "critical"), (92.0, "emergency"), (97.0, "emergency")):
        assert classify_saturation_band(_failed_ram(cpu_used), cfg) == band

    gov.current["snap"] = _failed_ram(80.0)
    status = gov.status()
    assert status["band"] == classify_saturation_band(gov.current["snap"], cfg) == "restricted"
    assert status["telemetry"]["ram"]["basis"] == "unknown"
    assert status["telemetry"]["admitting_weights"] == ["light"]
    assert status["system"]["ram_source"] == "unavailable;GlobalMemoryStatusEx_failed;winerror=5"
    assert status["system"]["ram_provenance"] == MetricProvenance.UNKNOWN
    assert status["system"]["cpu_provenance"] == MetricProvenance.MEASURED
    # Unknown stays unknown in every reader, never 0.
    assert status["system"]["ram_used_pct"] is None and status["system"]["ram_total_mb"] is None
    assert status["reserves"]["ram_reserve_met"] is None and status["reserves"]["uncommitted_ram_mib"] is None


def test_status_exposes_every_source_and_its_provenance(gov):
    gov.current["snap"] = _snap(cpu_source="loadavg_estimate", ram_source="/proc/meminfo",
                                disk_source="shutil.disk_usage")
    system = gov.status()["system"]
    assert (system["cpu_source"], system["ram_source"], system["disk_source"]) == (
        "loadavg_estimate", "/proc/meminfo", "shutil.disk_usage")
    assert (system["cpu_provenance"], system["ram_provenance"], system["disk_provenance"]) == (
        "estimated", "measured", "measured")


@pytest.mark.parametrize("lines,source,provenance", [
    (["MemTotal:       16384000 kB", "MemFree:         4096000 kB", "MemAvailable:    8192000 kB"],
     "/proc/meminfo", MetricProvenance.MEASURED),
    (["MemTotal:       16384000 kB", "MemFree:         4096000 kB"],
     "/proc/meminfo;MemFree_estimate", MetricProvenance.ESTIMATED),
])
def test_proc_meminfo_source_and_its_memfree_fallback(monkeypatch, tmp_path, lines, source, provenance):
    _break_every_memory_source(monkeypatch, tmp_path)
    meminfo = tmp_path / "meminfo"
    meminfo.write_text("\n".join(lines) + "\n", encoding="utf-8")
    monkeypatch.setattr(governor, "_MEMINFO_PATH", meminfo)
    total_mb, avail_mb, used_pct, got = governor._sample_memory_detailed()
    avail_kb = 8192000 if "MemAvailable" in lines[-1] else 4096000
    assert (total_mb, avail_mb, used_pct) == (16384000 // 1024, avail_kb // 1024,
                                              round(100.0 * (1.0 - avail_kb / 16384000), 2))
    assert got == source and provenance_of(got) == provenance


def test_proc_meminfo_without_memtotal_is_unavailable(monkeypatch, tmp_path):
    _break_every_memory_source(monkeypatch, tmp_path)
    meminfo = tmp_path / "meminfo"
    meminfo.write_text("MemFree: 4096000 kB\n", encoding="utf-8")
    monkeypatch.setattr(governor, "_MEMINFO_PATH", meminfo)
    *numbers, source = governor._sample_memory_detailed()
    assert tuple(numbers) == (None, None, None)
    assert source.startswith("unavailable;") and "proc_meminfo_no_MemTotal" in source


def test_disk_probe_failure_is_labelled_and_unknown(tmp_path):
    snap = real_probe_system_snapshot(tmp_path / "missing" / "dir", cpu_sample_seconds=0.05)
    assert (snap.disk_free_gb, snap.disk_used_pct) == (None, None)
    assert snap.disk_source == "unavailable;disk_usage_error=FileNotFoundError"
    assert provenance_of(snap.disk_source) == MetricProvenance.UNKNOWN
