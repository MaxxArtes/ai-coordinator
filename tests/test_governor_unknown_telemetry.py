"""Unknown or estimated CPU/RAM never stands in for a measurement in admission.

Operator decision 02/12 (rev 41): a bounded re-probe, then the last native
reading within its TTL, else medium and heavy are refused (retryable) and light
is admitted only at the restricted floor and flagged. A loadavg estimate may
only tighten. Status, release and reclaim keep working when the probe fails.
"""
from dataclasses import replace
import json
import os
import sqlite3
import sys

import pytest

from ai_coordinator import cli, governor
from ai_coordinator.cli import governed_exec
from ai_coordinator.governor import (
    LAST_RELIABLE_READING_TTL_S,
    TELEMETRY_DENIALS,
    TELEMETRY_REPROBE_MAX_EXTRA,
    TELEMETRY_REPROBE_PAUSES_S,
    UNKNOWN_SAMPLE_PCT,
    GovernorConfig,
    ResourceGovernor,
    ResourceGovernorError,
    SaturationBand,
    SystemSnapshot,
    classify_saturation_band,
)
from ai_coordinator.storage import Store

ESTIMATE = "loadavg_estimate;host_processor_info_error=OSError: kern_return=5"
CPU_FAILED = "unavailable;GetSystemTimes_failed"
RAM_FAILED = "unavailable;GlobalMemoryStatusEx_failed;winerror=5"


def _snap(cpu_used=30.0, ram_used=40.0, *, cpu_source="GetSystemTimes", ram_source="GlobalMemoryStatusEx"):
    total = 16384
    return SystemSnapshot(
        cpu_used_pct=cpu_used, cpu_free_pct=None if cpu_used is None else round(100.0 - cpu_used, 2),
        ram_used_pct=ram_used, ram_free_pct=None if ram_used is None else round(100.0 - ram_used, 2),
        ram_total_mb=None if ram_used is None else total,
        ram_avail_mb=None if ram_used is None else int(total * (100.0 - ram_used) / 100.0),
        disk_free_gb=100.0, disk_used_pct=50.0,
        observed_at="2026-12-02T12:00:00.000000Z", probe_duration_ms=1.0,
        cpu_source=cpu_source, ram_source=ram_source, disk_source="shutil.disk_usage",
    )


def _cpu_unknown(ram_used=40.0):
    """What probe_system_snapshot returns when GetSystemTimes fails."""
    return _snap(None, ram_used, cpu_source=CPU_FAILED)


def _ram_unknown(cpu_used=30.0):
    return _snap(cpu_used, None, ram_source=RAM_FAILED)


def _no_os_pressure():
    raise OSError("os pressure probe disabled in this test")


class _Probe:
    """probe_fn double: returns the current snapshot (or calls it, or raises it) and counts calls."""

    def __init__(self, snap):
        self.snap = snap
        self.calls = 0

    def __call__(self):
        self.calls += 1
        if isinstance(self.snap, BaseException):
            raise self.snap
        return self.snap() if callable(self.snap) else self.snap


@pytest.fixture
def gov(tmp_path):
    db_path = tmp_path / "gov" / "governor.sqlite"
    db_path.parent.mkdir(parents=True)
    mem = sqlite3.connect(":memory:")
    probe = _Probe(_snap())
    instance = ResourceGovernor(mem, tmp_path, shared_db_path=db_path, probe_fn=probe,
                                os_pressure_fn=_no_os_pressure)
    mem.close()
    clock = {"now": 1000.0}
    slept = []

    def sleep(seconds):
        slept.append(seconds)
        clock["now"] += seconds

    instance._clock = lambda: clock["now"]
    instance._sleep = sleep
    instance.probe, instance.clock, instance.slept = probe, clock, slept
    try:
        yield instance
    finally:
        instance.close()


def _events(gov, event_type):
    return [tuple(row) for row in gov.db.execute(
        "SELECT cpu_used_pct, ram_used_pct, detail FROM resource_governor_events WHERE event_type=? ORDER BY id",
        (event_type,),
    ).fetchall()]


def _active(gov):
    return gov.db.execute("SELECT COUNT(*) FROM resource_governor_leases WHERE status='active'").fetchone()[0]


class _FailingKernel32:
    """GetSystemTimes double: answers `results` in order (1 = success with zeroed FILETIMEs), then fails."""

    def __init__(self, *results):
        self.results = list(results)
        self.calls = 0

    def GetSystemTimes(self, *args):
        self.calls += 1
        return self.results.pop(0) if self.results else 0


@pytest.mark.skipif(os.name != "nt", reason="GetSystemTimes is the Windows CPU source")
@pytest.mark.parametrize("results,label", [
    ((0,), "unavailable;GetSystemTimes_failed"),       # first call fails
    ((1, 0), "unavailable;GetSystemTimes_failed"),     # second call fails
    ((1, 1), "unavailable;GetSystemTimes_no_delta"),   # no time passed between the two reads
])
def test_getsystemtimes_failure_is_unknown_never_zero(monkeypatch, results, label):
    monkeypatch.setattr(governor, "_kernel32", _FailingKernel32(*results))
    cpu_used, source = governor._sample_windows_cpu_detailed(0.01)
    assert (cpu_used, source) == (None, label)
    assert governor.cpu_reading(_snap(None, cpu_source=source)) == (None, governor.READING_UNKNOWN)


@pytest.mark.skipif(os.name != "nt", reason="GetSystemTimes is the Windows CPU source")
def test_admission_on_failed_getsystemtimes_reprobes_bounded_and_admits_light_restricted(monkeypatch, gov):
    kernel = _FailingKernel32()  # every GetSystemTimes call fails
    monkeypatch.setattr(governor, "_kernel32", kernel)

    def probe():
        # The real Windows CPU path; RAM fixed so the band does not follow this machine's load.
        cpu_used, cpu_source = governor._sample_windows_cpu_detailed(0.01)
        return replace(_snap(), cpu_used_pct=cpu_used, cpu_free_pct=None, cpu_source=cpu_source)

    gov.probe.snap = probe
    lease = gov.acquire_lease(task_id="diag", project="lab", activity_weight="light")
    try:
        assert gov.probe.calls == kernel.calls == 1 + TELEMETRY_REPROBE_MAX_EXTRA
        assert gov.slept == list(TELEMETRY_REPROBE_PAUSES_S)
        # Light runs as if the band were restricted: its concurrency and CPU caps.
        assert (lease["band"], lease["effective_concurrency_cap"], lease["effective_worker_cpu_cap_pct"]) == (
            "restricted", 1, 50.0)
        assert lease["admitted_under_unknown_telemetry"] is True
        assert lease["telemetry_policy"] == "unknown_telemetry_restricted"
        cpu = lease["telemetry"]["cpu"]
        assert (cpu["basis"], cpu["used_pct"], cpu["probe_source"]) == ("unknown", None, CPU_FAILED)
        assert lease["telemetry"]["reprobes"] == 2 and lease["telemetry_reprobe_ms"] is not None
        [(cpu_col, ram_col, detail)] = _events(gov, "acquired")
        assert (cpu_col, ram_col) == (UNKNOWN_SAMPLE_PCT, 40.0)
        assert detail == (f"lease={lease['lease_id']} [telemetria=unknown_telemetry_restricted | cpu_base=unknown"
                          f" | cpu_source={CPU_FAILED} | ressondagens=2]")
    finally:
        gov.release_lease(lease["lease_id"])


@pytest.mark.parametrize("weight", ["medium", "heavy"])
def test_medium_and_heavy_are_refused_retryable_while_cpu_is_unknown(gov, weight):
    gov.probe.snap = _cpu_unknown()
    with pytest.raises(ResourceGovernorError) as denied:
        gov.acquire_lease(task_id="t", project="lab", activity_weight=weight)
    error = denied.value
    assert error.reason == "cpu_unknown"
    assert TELEMETRY_DENIALS <= cli._RETRYABLE_DENIALS
    assert gov.probe.calls == 1 + TELEMETRY_REPROBE_MAX_EXTRA
    assert error.snapshot["telemetry"]["cpu"]["basis"] == "unknown"
    assert error.snapshot["system"]["cpu_used_pct"] is None
    assert str(error).startswith(
        f"CPU desconhecida (sonda: {CPU_FAILED}) e sem leitura confiavel nos ultimos 10 s; "
        f"atividade '{weight}' aguarda nova medicao [motivo=cpu_unknown | cpu_source={CPU_FAILED} | cpu_medida=nao")
    [(cpu_col, ram_col, detail)] = _events(gov, "denied")
    assert (cpu_col, ram_col) == (UNKNOWN_SAMPLE_PCT, 40.0)
    assert detail.startswith("cpu_unknown: ") and "cpu_base=unknown" in detail and "ressondagens=2" in detail
    assert _active(gov) == 0 and gov.get_config()[1] == "normal"


def test_a_reprobe_that_recovers_decides_on_the_new_reading(gov):
    readings = iter([_cpu_unknown(), _snap(30.0)])
    gov.probe.snap = lambda: next(readings)
    lease = gov.acquire_lease(task_id="t", project="lab", activity_weight="heavy")
    try:
        assert gov.probe.calls == 2 and gov.slept == [TELEMETRY_REPROBE_PAUSES_S[0]]
        assert (lease["band"], lease["telemetry_policy"]) == ("normal", "measured")
        assert lease["telemetry"]["cpu"]["basis"] == "current_probe" and lease["telemetry"]["reprobes"] == 1
        [(cpu_col, _, detail)] = _events(gov, "acquired")
        assert cpu_col == 30.0 and detail == f"lease={lease['lease_id']} [ressondagens=1]"
    finally:
        gov.release_lease(lease["lease_id"])


def test_a_reprobe_keeps_each_metric_from_the_probe_that_read_it(gov):
    # First probe: CPU read, RAM failed. Re-probe: RAM read, CPU failed. Both count as read now.
    readings = iter([_ram_unknown(33.0), _cpu_unknown(44.0)])
    gov.probe.snap = lambda: next(readings)
    lease = gov.acquire_lease(task_id="t", project="lab", activity_weight="heavy")
    try:
        telemetry = lease["telemetry"]
        assert gov.probe.calls == 2 and telemetry["reprobes"] == 1
        assert (telemetry["cpu"]["basis"], telemetry["ram"]["basis"]) == ("current_probe", "current_probe")
        assert (telemetry["cpu"]["used_pct"], telemetry["ram"]["used_pct"]) == (33.0, 44.0)
        assert lease["telemetry_policy"] == "measured"
        [(cpu_col, ram_col, detail)] = _events(gov, "acquired")
        assert (cpu_col, ram_col) == (33.0, 44.0)
        assert detail == f"lease={lease['lease_id']} [ressondagens=1]"
    finally:
        gov.release_lease(lease["lease_id"])


def test_a_healthy_probe_is_not_reprobed(gov):
    lease = gov.acquire_lease(task_id="t", project="lab", activity_weight="heavy")
    assert gov.probe.calls == 1 and gov.slept == []
    assert lease["telemetry_reprobe_ms"] is None and lease["telemetry"]["reprobes"] == 0
    assert _events(gov, "acquired")[0][2] == f"lease={lease['lease_id']}"
    gov.release_lease(lease["lease_id"])


def test_the_reprobe_stops_at_its_time_budget(gov):
    def slow_failing_probe():
        gov.clock["now"] += 0.45  # each probe takes 0.45 s on the governor clock
        return _cpu_unknown()

    gov.probe.snap = slow_failing_probe
    with pytest.raises(ResourceGovernorError) as denied:
        gov.acquire_lease(task_id="t", project="lab")
    assert denied.value.reason == "cpu_unknown"
    # 0.05 s pause + one 0.45 s probe leave no room for the 0.1 s pause within 0.5 s.
    assert gov.probe.calls == 2 and gov.slept == [0.05]
    assert denied.value.snapshot["telemetry"]["reprobes"] == 1


def test_the_reprobe_runs_with_the_admission_write_lock_released(gov, tmp_path):
    other = sqlite3.connect(tmp_path / "gov" / "governor.sqlite", timeout=0)
    pauses = []

    def sleep(seconds):
        # Fails with "database is locked" if admission still held its BEGIN IMMEDIATE.
        other.execute("BEGIN IMMEDIATE")
        other.rollback()
        pauses.append(seconds)
        gov.clock["now"] += seconds

    gov._sleep = sleep
    gov.probe.snap = _cpu_unknown()
    try:
        with pytest.raises(ResourceGovernorError) as denied:
            gov.acquire_lease(task_id="t", project="lab", activity_weight="medium")
    finally:
        other.close()
    assert denied.value.reason == "cpu_unknown" and pauses == list(TELEMETRY_REPROBE_PAUSES_S)
    assert gov.probe.calls == 1 + TELEMETRY_REPROBE_MAX_EXTRA  # the second pass decides without probing again
    timing = denied.value.timing
    assert timing["telemetry_reprobe_ms"] is not None and timing["lock_hold_ms"] is not None
    assert len(_events(gov, "denied")) == 1 and not gov.db.in_transaction


def test_inside_a_caller_transaction_the_reprobe_runs_in_place(gov):
    gov.probe.snap = _cpu_unknown()
    gov.db.execute("BEGIN IMMEDIATE")
    try:
        with pytest.raises(ResourceGovernorError) as denied:
            gov.acquire_lease(task_id="t", project="lab", activity_weight="medium")
    finally:
        gov.db.rollback()
    assert denied.value.reason == "cpu_unknown"
    assert gov.probe.calls == 1 + TELEMETRY_REPROBE_MAX_EXTRA
    assert denied.value.timing["lock_scope"] == "caller_transaction"
    assert denied.value.snapshot["telemetry"]["reprobes"] == TELEMETRY_REPROBE_MAX_EXTRA


def test_a_reprobe_older_than_the_ttl_when_the_lock_comes_back_is_probed_again(gov):
    readings = iter([_cpu_unknown(), _snap(30.0), _snap(60.0)])
    gov.probe.snap = lambda: next(readings)
    real_reprobe = gov._reprobe

    def reprobe_then_long_lock_wait(snap, timing=None):
        result = real_reprobe(snap, timing)
        gov.clock["now"] += LAST_RELIABLE_READING_TTL_S + 1.0
        return result

    gov._reprobe = reprobe_then_long_lock_wait
    lease = gov.acquire_lease(task_id="t", project="lab", activity_weight="heavy")
    try:
        assert gov.probe.calls == 3  # under the lock, one re-probe that recovered, under the lock again
        assert (lease["telemetry_policy"], lease["telemetry"]["reprobes"]) == ("measured", 1)
        assert _events(gov, "acquired")[0][0] == 60.0  # decided on the fresh reading, not the 30% one
    finally:
        gov.release_lease(lease["lease_id"])


def test_a_last_reliable_reading_within_its_ttl_is_used_and_labelled(gov):
    gov.probe.snap = _snap(30.0)
    gov.release_lease(gov.acquire_lease(task_id="measured", project="lab")["lease_id"])  # remembered at t=1000
    gov.clock["now"] += 5.0
    gov.probe.snap = _cpu_unknown()
    lease = gov.acquire_lease(task_id="t", project="lab", activity_weight="medium")
    try:
        cpu = lease["telemetry"]["cpu"]
        assert (cpu["basis"], cpu["used_pct"], cpu["source"], cpu["probe_source"]) == (
            "last_reliable_reading", 30.0, "GetSystemTimes", CPU_FAILED)
        assert cpu["age_ms"] == 5150  # 5 s plus the 0.15 s re-probe that came first
        assert (lease["telemetry_policy"], lease["admitted_under_unknown_telemetry"]) == ("last_reliable_reading", False)
        assert lease["band"] == "normal"
        cpu_col, _, detail = _events(gov, "acquired")[-1]
        assert cpu_col == UNKNOWN_SAMPLE_PCT  # the column holds this probe's reading, which is unknown
        assert detail == (f"lease={lease['lease_id']} [telemetria=last_reliable_reading | cpu_base=last_reliable_reading"
                          f" | cpu_source={CPU_FAILED} | cpu_fonte_base=GetSystemTimes | cpu_idade_ms=5150"
                          " | ressondagens=2]")
    finally:
        gov.release_lease(lease["lease_id"])


def test_an_expired_reading_is_not_evidence(gov):
    gov.probe.snap = _snap(30.0)
    gov.release_lease(gov.acquire_lease(task_id="measured", project="lab")["lease_id"])
    gov.clock["now"] += LAST_RELIABLE_READING_TTL_S + 1.0
    gov.probe.snap = _cpu_unknown()
    with pytest.raises(ResourceGovernorError) as denied:
        gov.acquire_lease(task_id="t", project="lab", activity_weight="medium")
    assert denied.value.reason == "cpu_unknown"
    cpu = denied.value.snapshot["telemetry"]["cpu"]
    assert (cpu["basis"], cpu["age_ms"], cpu["expired_age_ms"]) == ("unknown", None, 11150)
    assert "cpu_leitura_expirada_ms=11150" in str(denied.value)


def test_unknown_ram_refuses_reservations_and_medium_and_flags_light(gov):
    gov.probe.snap = _ram_unknown()
    for weight, reserve in (("light", 256), ("medium", 0), ("heavy", 0)):
        with pytest.raises(ResourceGovernorError) as denied:
            gov.acquire_lease(task_id="t", project="lab", activity_weight=weight, reserved_ram_mib=reserve)
        assert denied.value.reason == "ram_unknown"
        assert denied.value.snapshot["telemetry"]["ram"]["basis"] == "unknown"
    lease = gov.acquire_lease(task_id="diag", project="lab", activity_weight="light")
    try:
        assert (lease["band"], lease["admitted_under_unknown_telemetry"]) == ("restricted", True)
        assert lease["telemetry"]["ram"] == {
            "basis": "unknown", "used_pct": None, "source": RAM_FAILED, "probe_source": RAM_FAILED,
            "age_ms": None, "expired_age_ms": None, "total_mb": None, "avail_mb": None}
        assert gov.db.execute("SELECT COUNT(*) FROM resource_governor_ram_reservations").fetchone()[0] == 0
    finally:
        gov.release_lease(lease["lease_id"])


def test_a_remembered_ram_reading_never_backs_a_reservation(gov):
    gov.probe.snap = _snap(30.0, 40.0)
    holder = gov.acquire_lease(task_id="holder", project="lab", reserved_ram_mib=1024)  # remembered at t=1000
    gov.clock["now"] += 2.0
    gov.probe.snap = _ram_unknown()

    with pytest.raises(ResourceGovernorError) as denied:  # a new reservation needs RAM read now
        gov.acquire_lease(task_id="t", project="lab", activity_weight="medium", reserved_ram_mib=512)
    assert denied.value.reason == "ram_unknown"
    assert str(denied.value).startswith(
        f"Reserva de RAM de 512 MiB exige RAM medida nesta admissao (sonda: {RAM_FAILED}); "
        "leitura lembrada ou ausente nao concede reserva [motivo=ram_unknown")
    assert denied.value.snapshot["telemetry"]["ram"]["basis"] == "last_reliable_reading"

    with pytest.raises(ResourceGovernorError) as denied:  # nor can the reservation held be checked
        gov.acquire_lease(task_id="t", project="lab", activity_weight="medium")
    assert denied.value.reason == "ram_unknown"
    assert str(denied.value).startswith(
        f"Reservas de RAM ativas (1024 MiB) exigem RAM medida nesta admissao (sonda: {RAM_FAILED}); "
        "leitura lembrada nao basta")
    status = gov.status()
    assert status["reserves"]["uncommitted_ram_mib"] is None and status["admitting"] is False

    gov.release_lease(holder["lease_id"])
    lease = gov.acquire_lease(task_id="t", project="lab", activity_weight="medium")  # no reservation anywhere
    try:
        ram = lease["telemetry"]["ram"]
        assert (ram["basis"], ram["total_mb"], ram["avail_mb"], ram["age_ms"]) == (
            "last_reliable_reading", 16384, 9830, 2450)  # 2 s plus three 0.15 s re-probes
        assert lease["band"] == "normal"
        assert gov.db.execute("SELECT COUNT(*) FROM resource_governor_ram_reservations r JOIN "
                              "resource_governor_leases USING (lease_id) WHERE status='active'").fetchone()[0] == 0
    finally:
        gov.release_lease(lease["lease_id"])


def test_a_low_loadavg_estimate_never_admits_heavy_and_caps_the_rest_at_restricted(gov):
    gov.probe.snap = _snap(5.0, cpu_source=ESTIMATE)
    with pytest.raises(ResourceGovernorError) as denied:
        gov.acquire_lease(task_id="t", project="lab", activity_weight="heavy")
    assert denied.value.reason == "cpu_estimate_insufficient"
    assert str(denied.value).startswith(f"CPU apenas estimada ({ESTIMATE}: 5.0%), insuficiente para atividade 'heavy'")
    assert gov.probe.calls == 1  # an estimate is not unknown: no re-probe
    for weight in ("medium", "light"):
        lease = gov.acquire_lease(task_id=weight, project="lab", activity_weight=weight)
        assert (lease["band"], lease["effective_concurrency_cap"], lease["effective_worker_cpu_cap_pct"]) == (
            "restricted", 1, 50.0)
        assert lease["telemetry_policy"] == "estimate_restricted"
        gov.release_lease(lease["lease_id"])
    # An estimate is never remembered as a reliable reading.
    gov.probe.snap = _cpu_unknown()
    with pytest.raises(ResourceGovernorError) as denied:
        gov.acquire_lease(task_id="t", project="lab")
    assert denied.value.reason == "cpu_unknown"


@pytest.mark.parametrize("estimate,weight,reason", [
    (97.0, "light", "saturation_emergency"),    # emergency line
    (88.0, "heavy", "heavy_activity_blocked"),  # the estimate itself shows the restricted band
])
def test_an_estimate_showing_pressure_denies(gov, estimate, weight, reason):
    gov.probe.snap = _snap(estimate, cpu_source=ESTIMATE)
    with pytest.raises(ResourceGovernorError) as denied:
        gov.acquire_lease(task_id="t", project="lab", activity_weight=weight)
    assert denied.value.reason == reason
    assert denied.value.snapshot["telemetry"]["cpu"]["basis"] == "loadavg_estimate"


def test_classify_never_reads_an_unknown_metric_as_headroom():
    cfg = GovernorConfig()
    both = replace(_snap(), cpu_used_pct=None, cpu_free_pct=None, ram_used_pct=None, ram_free_pct=None)
    assert classify_saturation_band(both, cfg) == SaturationBand.RESTRICTED
    assert classify_saturation_band(_cpu_unknown(20.0), cfg) == SaturationBand.RESTRICTED
    assert classify_saturation_band(_cpu_unknown(96.0), cfg) == SaturationBand.EMERGENCY
    assert classify_saturation_band(_ram_unknown(88.0), cfg) == SaturationBand.RESTRICTED
    assert classify_saturation_band(_snap(20.0, 30.0), cfg) == SaturationBand.NORMAL


def test_the_unknown_metric_floor_follows_the_stored_band_up_to_critical():
    cfg = GovernorConfig()
    for stored, band in (("normal", "restricted"), ("elevated", "restricted"), ("restricted", "restricted"),
                         ("critical", "critical"), ("emergency", "critical"), ("label-from-elsewhere", "critical")):
        # RAM alone (40%) would recover to normal through hysteresis; the unknown CPU says nothing.
        assert classify_saturation_band(_cpu_unknown(40.0), cfg, stored) == band, stored
        assert classify_saturation_band(_ram_unknown(40.0), cfg, stored) == band, stored
    # A known metric still decides anything stricter, and both read recover as before.
    assert classify_saturation_band(_cpu_unknown(91.0), cfg, "emergency") == SaturationBand.EMERGENCY
    assert classify_saturation_band(_snap(30.0, 40.0), cfg, "emergency") == SaturationBand.NORMAL


@pytest.mark.parametrize("stored,band,cpu_cap", [
    ("emergency", "critical", 25.0),  # never lower than the stored band, but light still runs
    ("critical", "critical", 25.0),
    ("elevated", "restricted", 50.0),
])
def test_an_unknown_reading_never_lowers_the_band_below_the_stored_one(gov, stored, band, cpu_cap):
    gov.db.execute("UPDATE resource_governor_config SET last_band=? WHERE id=1", (stored,))
    gov.db.commit()
    gov.probe.snap = _cpu_unknown(40.0)
    with pytest.raises(ResourceGovernorError) as denied:
        gov.acquire_lease(task_id="t", project="lab", activity_weight="medium")
    assert (denied.value.reason, denied.value.snapshot["band"]) == ("cpu_unknown", band)
    lease = gov.acquire_lease(task_id="diag", project="lab", activity_weight="light")
    try:
        assert (lease["band"], lease["effective_concurrency_cap"], lease["effective_worker_cpu_cap_pct"]) == (
            band, 1, cpu_cap)
        assert lease["admitted_under_unknown_telemetry"] is True
        assert gov.get_config()[1] == band
    finally:
        gov.release_lease(lease["lease_id"])


def test_a_probe_that_raises_never_escapes_admission(gov):
    gov.probe.snap = OSError("GetSystemTimes winerror=5")
    with pytest.raises(ResourceGovernorError) as denied:
        gov.acquire_lease(task_id="t", project="lab")
    assert denied.value.reason == "cpu_unknown"
    assert denied.value.snapshot["system"]["cpu_source"] == "unavailable;probe_error=OSError"
    lease = gov.acquire_lease(task_id="diag", project="lab", activity_weight="light")
    assert lease["admitted_under_unknown_telemetry"] is True and lease["band"] == "restricted"
    gov.release_lease(lease["lease_id"])


def test_status_release_and_reclaim_keep_working_with_unknown_telemetry(gov):
    lease = gov.acquire_lease(task_id="running", project="lab", activity_weight="light")  # native readings
    gov.probe.snap = OSError("probe broke")

    within = gov.status()  # no re-probe in status, so the reading is exactly as old as the clock says
    assert within["telemetry"]["policy"] == "last_reliable_reading"
    assert within["telemetry"]["cpu"]["age_ms"] == 0 and within["band"] == "normal"
    assert within["system"]["cpu_used_pct"] is None and within["system"]["cpu_provenance"] == "unknown"

    gov.clock["now"] += LAST_RELIABLE_READING_TTL_S + 0.5
    status = gov.status()
    assert status["band"] == "restricted" and status["telemetry"]["policy"] == "unknown_telemetry_restricted"
    assert status["telemetry"]["admitting_weights"] == ["light"]
    assert status["reserves"]["cpu_reserve_met"] is None and status["reserves"]["uncommitted_ram_mib"] is None
    assert status["admitting"] is False  # the one restricted slot is taken
    assert status["effective_worker_cpu_cap_pct"] == 50.0

    gov.release_lease(lease["lease_id"])
    assert gov.reclaim_abandoned_leases() == 0
    after = gov.status()
    assert after["active_leases_count"] == 0 and after["admitting"] is True
    assert gov.probe.calls >= 4


def _store_band(gov, band):
    gov.db.execute("UPDATE resource_governor_config SET last_band=? WHERE id=1", (band,))
    gov.db.commit()


@pytest.mark.parametrize("stored", ["critical", "emergency"])
def test_rebalance_on_an_unknown_reading_never_lowers_the_stored_band_and_never_raises(gov, stored):
    _store_band(gov, stored)
    gov.probe.snap = _cpu_unknown(40.0)  # RAM alone would recover to normal
    result = gov.rebalance_active_job(None, "lease-x")
    assert result["band"] == stored and gov.get_config()[1] == stored
    assert (result["cpu_cap_kept"], result["job_updated"], result["applied_cpu_cap_pct"]) == (True, False, None)
    assert result["telemetry"]["policy"] == "unknown_telemetry_restricted"
    assert result["telemetry"]["cpu"]["basis"] == "unknown"
    gov.probe.snap = OSError("probe broke")
    result = gov.rebalance_active_job(None)
    assert result["band"] == stored and result["cpu_cap_kept"] is True
    assert result["telemetry"]["cpu"]["probe_source"] == "unavailable;probe_error=OSError"


def test_rebalance_with_both_metrics_read_follows_the_band_as_before(gov):
    _store_band(gov, "critical")
    gov.probe.snap = _snap(40.0, 40.0)
    result = gov.rebalance_active_job(None)
    assert (result["band"], result["applied_cpu_cap_pct"], result["cpu_cap_kept"]) == ("normal", 75.0, False)
    assert result["telemetry"]["policy"] == "measured"


class _FakeJob:
    """Job CPU cap double for rebalance: query_job_cpu_rate and set_job_cpu_rate on handle 4242."""

    def __init__(self, cap):
        self.cap = cap
        self.set_calls = []

    def query(self, handle):
        assert handle == 4242
        return self.cap

    def set(self, handle, pct):
        assert handle == 4242
        self.set_calls.append(pct)
        self.cap = pct
        return True


@pytest.fixture
def job(monkeypatch):
    if os.name != "nt":
        pytest.skip("rebalance changes a Job only on Windows")
    fake = _FakeJob(None)
    monkeypatch.setattr(governor, "query_job_cpu_rate", fake.query)
    monkeypatch.setattr(governor.WindowsProcessController, "set_job_cpu_rate", staticmethod(fake.set))
    return fake


@pytest.mark.parametrize("stored,cap,band", [
    ("normal", 75.0, "restricted"),  # the stored band rises to the floor, the running Job is not squeezed
    ("critical", 25.0, "critical"),
    ("emergency", 15.0, "emergency"),
])
@pytest.mark.parametrize("reading", ["cpu_unknown", "ram_unknown"])
def test_rebalance_keeps_the_job_cap_on_an_unknown_reading(gov, job, stored, cap, band, reading):
    # The cap the previous measured rebalance gave this Job in that band, with one active lease.
    _store_band(gov, stored)
    job.cap = cap
    gov.probe.snap = _cpu_unknown(40.0) if reading == "cpu_unknown" else _ram_unknown(30.0)
    result = gov.rebalance_active_job(4242, "lease-x")
    assert job.set_calls == []  # neither raised nor lowered to the restricted 50% or the normal 75%
    assert (result["applied_cpu_cap_pct"], result["cpu_cap_kept"], result["job_updated"]) == (cap, True, False)
    assert result["band"] == band and gov.get_config()[1] == band


@pytest.mark.parametrize("snap,band,cap", [
    (_cpu_unknown(91.0), "emergency", 15.0),                 # known RAM breaks its reserve
    (_snap(88.0, cpu_source=ESTIMATE), "restricted", 50.0),  # an estimate showing pressure tightens
])
def test_rebalance_lowers_the_cap_when_the_readings_available_show_pressure(gov, job, snap, band, cap):
    job.cap = 75.0
    gov.probe.snap = snap
    result = gov.rebalance_active_job(4242)
    assert job.set_calls == [cap]
    assert (result["band"], result["applied_cpu_cap_pct"], result["cpu_cap_kept"]) == (band, cap, False)


def test_rebalance_never_raises_the_cap_on_an_estimate_or_a_remembered_reading(gov, job):
    gov.probe.snap = _snap(90.0, 40.0)  # measured: 90% leaves exactly the 10% reserve (critical)
    first = gov.rebalance_active_job(4242)
    assert (first["band"], job.set_calls) == ("critical", [25.0])
    gov.clock["now"] += 1.0
    gov.probe.snap = _snap(5.0, cpu_source=ESTIMATE)  # a low estimate is no evidence of headroom
    assert gov.rebalance_active_job(4242)["cpu_cap_kept"] is True
    gov.probe.snap = _cpu_unknown(40.0)  # the 92% reading, 1 s old, is remembered
    remembered = gov.rebalance_active_job(4242)
    assert remembered["telemetry"]["cpu"]["basis"] == "last_reliable_reading"
    assert remembered["cpu_cap_kept"] is True and job.set_calls == [25.0]
    gov.probe.snap = _snap(40.0, 40.0)  # only a measurement loosens again
    assert gov.rebalance_active_job(4242)["band"] == "normal" and job.set_calls == [25.0, 75.0]


def test_rebalance_leaves_a_job_whose_cap_cannot_be_read(gov, job):
    job.cap = None  # query failed
    gov.probe.snap = _cpu_unknown(91.0)
    result = gov.rebalance_active_job(4242)
    assert result["band"] == "emergency" and job.set_calls == []
    assert (result["applied_cpu_cap_pct"], result["cpu_cap_kept"]) == (None, True)


@pytest.mark.skipif(os.name != "nt", reason="Job Objects are Windows-only")
def test_query_job_cpu_rate_reads_the_cap_a_job_has():
    from ai_coordinator.process import ResourceLimits, WindowsProcessController, query_job_cpu_rate

    capped = WindowsProcessController.create_job_object(resource_limits=ResourceLimits(cpu_rate_percent=40.0))
    plain = WindowsProcessController.create_job_object()
    try:
        assert capped and plain
        assert query_job_cpu_rate(capped) == 40.0
        assert WindowsProcessController.set_job_cpu_rate(capped, 12.5)
        assert query_job_cpu_rate(capped) == 12.5
        assert query_job_cpu_rate(plain) == 100.0  # no rate control
    finally:
        WindowsProcessController.close_handle(capped)
        WindowsProcessController.close_handle(plain)
    assert query_job_cpu_rate(None) is None and query_job_cpu_rate(0) is None


def test_exec_waits_on_cpu_unknown_and_runs_once_the_probe_recovers(tmp_path, capsys):
    proj = tmp_path / "proj"
    proj.mkdir()
    store = Store(tmp_path / "coord")
    current = {"snap": _cpu_unknown()}
    store.governor._probe_fn = lambda: current["snap"]
    store.governor._sleep = lambda seconds: None
    clock = {"t": 0.0}

    def fake_sleep(seconds):
        clock["t"] += seconds
        current["snap"] = _snap(30.0)  # the probe recovers while exec waits

    try:
        code = governed_exec(store, proj, [sys.executable, "-c", "pass"], wait_seconds=30.0,
                             sleep=fake_sleep, clock=lambda: clock["t"])
    finally:
        close = getattr(store, "close", None)
        if close:
            close()
    assert code == 0
    events = [json.loads(line) for line in capsys.readouterr().err.strip().splitlines()]
    waiting = events[0]
    assert (waiting["governed_exec"], waiting["reason"]) == ("waiting", "cpu_unknown")
    assert (waiting["cpu_base"], waiting["ram_base"], waiting["cpu_medida"]) == ("unknown", "current_probe", "nao")
    assert [event["governed_exec"] for event in events][-2:] == ["admitted", "finished"]
    assert events[-2]["telemetry_policy"] == "measured" and events[-2]["band"] == "normal"
