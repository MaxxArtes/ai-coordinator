"""Admission refusals name their reason and the CPU source, without changing any decision."""
import sqlite3

import pytest

from ai_coordinator.governor import UNKNOWN_SAMPLE_PCT, ResourceGovernor, ResourceGovernorError, SystemSnapshot

ESTIMATE = "loadavg_estimate;host_statistics_error=NameError: name 'ctypes' is not defined"


def _snap(cpu_used: float, cpu_source: str, ram_used: float = 40.0, ram_total_mb: int = 16384) -> SystemSnapshot:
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
        probe_duration_ms=13.5,
        cpu_source=cpu_source,
    )


def _no_os_pressure():
    raise OSError("os pressure probe disabled in this test")


@pytest.fixture
def gov(tmp_path):
    db_path = tmp_path / "gov" / "governor.sqlite"
    db_path.parent.mkdir(parents=True)
    mem = sqlite3.connect(":memory:")
    current = {"snap": _snap(20.0, "GetSystemTimes")}
    governor = ResourceGovernor(
        mem, tmp_path, shared_db_path=db_path, probe_fn=lambda: current["snap"], os_pressure_fn=_no_os_pressure,
    )
    mem.close()
    governor.current = current
    try:
        yield governor
    finally:
        governor.close()


def _denied(gov):
    return gov.db.execute(
        "SELECT band, cpu_used_pct, detail FROM resource_governor_events WHERE event_type='denied' ORDER BY id"
    ).fetchall()


def test_emergency_on_an_estimated_cpu_names_reason_and_source(gov):
    gov.current["snap"] = _snap(100.0, ESTIMATE)
    with pytest.raises(ResourceGovernorError) as denied:
        gov.acquire_lease(task_id="t", project="lab")
    error = denied.value
    assert error.reason == "saturation_emergency"
    message = str(error)
    assert "motivo=saturation_emergency" in message
    assert f"cpu_source={ESTIMATE}" in message
    assert "cpu_medida=nao" in message
    assert error.snapshot["cpu_source"] == ESTIMATE == error.snapshot["system"]["cpu_source"]

    [(band, cpu_used, detail)] = _denied(gov)
    assert (band, cpu_used) == ("emergency", 100.0)
    assert detail.startswith("saturation_emergency: Contencao emergencial ativa")
    assert "motivo=saturation_emergency" in detail and f"cpu_source={ESTIMATE}" in detail
    assert "cpu_medida=nao" in detail
    # The refused attempt leaves nothing else behind, exactly as before.
    assert gov.get_config()[1] == "normal"
    assert gov.db.execute("SELECT COUNT(*) FROM resource_governor_leases").fetchone()[0] == 0
    assert not gov.db.in_transaction


@pytest.mark.parametrize("source,measured", [
    (ESTIMATE, "nao"),
    ("unavailable;loadavg_error=AttributeError", "nao"),
    ("unknown", "nao"),
    ("GetSystemTimes", "sim"),
    ("proc_stat", "sim"),
    ("host_processor_info", "sim"),
])
def test_the_source_label_never_changes_the_decision(gov, source, measured):
    gov.current["snap"] = _snap(97.0, source)
    with pytest.raises(ResourceGovernorError) as denied:
        gov.acquire_lease(task_id="t", project="lab")
    assert denied.value.reason == "saturation_emergency"
    assert f"| cpu_source={source} | cpu_medida={measured} | ram_medida=sim]" in str(denied.value)
    gov.current["snap"] = _snap(20.0, source)
    lease = gov.acquire_lease(task_id="t", project="lab")
    gov.release_lease(lease["lease_id"])


def test_concurrency_refusal_with_a_native_measurement(gov):
    gov.update_config(max_global_concurrent=1)
    lease = gov.acquire_lease(task_id="first", project="lab")
    with pytest.raises(ResourceGovernorError) as denied:
        gov.acquire_lease(task_id="second", project="lab")
    assert denied.value.reason == "concurrency_limit"
    assert str(denied.value).endswith(
        "[motivo=concurrency_limit | cpu_source=GetSystemTimes | cpu_medida=sim | ram_medida=sim]")
    assert (denied.value.snapshot["cpu_medida"], denied.value.snapshot["ram_medida"]) == ("sim", "sim")
    [(_, _, detail)] = _denied(gov)
    assert detail.startswith("concurrency_limit: ") and detail.endswith("cpu_medida=sim | ram_medida=sim]")
    assert gov.db.execute("SELECT COUNT(*) FROM resource_governor_leases WHERE status='active'").fetchone()[0] == 1
    gov.release_lease(lease["lease_id"])


def test_refusal_inside_a_caller_transaction_stays_in_that_transaction(gov):
    gov.current["snap"] = _snap(100.0, ESTIMATE)
    gov.db.execute("BEGIN")
    with pytest.raises(ResourceGovernorError):
        gov.acquire_lease(task_id="t", project="lab")
    assert gov.db.in_transaction
    [(_, _, detail)] = _denied(gov)
    assert f"cpu_source={ESTIMATE}" in detail
    gov.db.rollback()
    assert _denied(gov) == []


def _rows(gov, event_type):
    return [tuple(row) for row in gov.db.execute(
        "SELECT cpu_used_pct, ram_used_pct FROM resource_governor_events WHERE event_type=? ORDER BY id", (event_type,)
    ).fetchall()]


def test_failed_ram_probe_is_labelled_in_the_refusal_and_stored_as_unknown(gov):
    # sysctl/vm_stat timeout or GlobalMemoryStatusEx failure: the probe returns (0, 0, 0.0).
    gov.current["snap"] = _snap(20.0, "GetSystemTimes", ram_used=0.0, ram_total_mb=0)
    with pytest.raises(ResourceGovernorError) as denied:
        gov.acquire_lease(task_id="t", project="lab", reserved_ram_mib=512)
    assert denied.value.reason == "ram_reservation_limit"
    assert str(denied.value) == ("RAM solicitada: 512 MiB, disponivel: desconhecida "
                                 "[motivo=ram_reservation_limit | cpu_source=GetSystemTimes | cpu_medida=sim"
                                 " | ram_medida=nao]")
    assert denied.value.snapshot["ram_medida"] == "nao"
    assert _rows(gov, "denied") == [(20.0, UNKNOWN_SAMPLE_PCT)]


def test_unknown_cpu_is_stored_as_unknown_in_denied_and_acquired_rows(gov):
    unavailable = "unavailable;GetSystemTimes_failed"
    gov.current["snap"] = _snap(0.0, unavailable, ram_used=96.0)
    with pytest.raises(ResourceGovernorError) as denied:
        gov.acquire_lease(task_id="t", project="lab")
    assert denied.value.reason == "saturation_emergency"  # decided by RAM, exactly as before
    assert "cpu_medida=nao | ram_medida=sim]" in str(denied.value)
    assert _rows(gov, "denied") == [(UNKNOWN_SAMPLE_PCT, 96.0)]

    gov.current["snap"] = _snap(0.0, unavailable)
    first = gov.acquire_lease(task_id="unknown-cpu", project="lab")  # same admission decision as before
    gov.current["snap"] = _snap(0.0, "GetSystemTimes")
    second = gov.acquire_lease(task_id="idle-cpu", project="lab")
    # A measured 0% CPU is a valid reading, distinct from the sentinel.
    assert _rows(gov, "acquired") == [(UNKNOWN_SAMPLE_PCT, 40.0), (0.0, 40.0)]
    for lease in (first, second):
        gov.release_lease(lease["lease_id"])
