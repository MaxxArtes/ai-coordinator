from dataclasses import asdict, replace
import json
import math
import sys

import pytest

from ai_coordinator import cli
from ai_coordinator.atb import TransitionContext, TransitionKind, evaluate_transition_buffer
from ai_coordinator.resource_fingerprint import (
    ActivityState, GovernorReserves, Interval, Usage, assess_overlap, fingerprints, observe_process, read_report,
    ready_wave, remaining_budgets_from_status,
)


def interval(**changes):
    original = Interval("run-1", "review", "local", 2., 3., ActivityState.PRODUCTIVE, "process",
                        Usage(cpu_host_pct=20, ram_bytes=200))
    return replace(original, **changes)


def test_duration_weighted_mean_peak_coverage_scopes_and_stage_states():
    a = interval()
    b = interval(start_s=3, end_s=6, state=ActivityState.PROVIDER_WAIT,
                 usage=Usage(cpu_host_pct=0, gpu_pct=5), quality=0.8)
    c = interval(run="r2", stage="remote", state=ActivityState.STARTUP)
    d = interval(run="r3", scope="tree")
    local, tree, remote = fingerprints([b, d, c, a])
    assert (local["stage"], tree["scope"], remote["stage"]) == ("local", "tree", "remote")
    assert local["metrics"]["cpu_host_pct"] == {"mean": 5, "peak": 20, "coverage": 1}
    assert local["metrics"]["ram_bytes"]["coverage"] == 0.25
    assert local["metrics"]["network_tx_bytes_s"]["mean"] is None
    assert local["state_seconds"] == {"productive": 1, "provider_wait": 3}
    assert local["mean_quality"] == 0.8 and local["quality_samples"] == 1


@pytest.mark.parametrize("usage", [{"gpu_pct": float("nan")}, {"ram_bytes": -1}, {"descendants": True}])
def test_invalid_measurements(usage):
    with pytest.raises(ValueError):
        Usage(**usage)


def test_duplicates_rejected_even_across_stages():
    with pytest.raises(ValueError, match="overlapping"):
        fingerprints([interval(), interval(stage="other")])


def test_budget_uses_peaks_and_requires_coverage_in_every_requested_dimension():
    profiles = fingerprints([interval(), interval(run="next", stage="remote")])
    assert assess_overlap(profiles, {"cpu_host_pct":40, "ram_bytes":400})["fits_sampled_budgets"]
    assert assess_overlap(profiles, {"cpu_host_pct":40, "ram_bytes":399})["exceeded"] == ["ram_bytes"]
    assert assess_overlap(profiles, {"cpu_host_pct":40, "ram_bytes":400, "gpu_pct":50})["unknown"] == ["gpu_pct"]
    with pytest.raises(ValueError):
        assess_overlap(profiles, {"cpu_host_pct":100, "ram_bytes":400})


def test_live_process_instrumentation_only_uses_attributable_fields():
    events = []
    with observe_process(events, run="demo", activity="verify", stage="sum", state=ActivityState.PRODUCTIVE):
        assert sum(range(4096)) == 8386560
    sample, = events
    assert sample.start_s < sample.end_s and sample.usage.cpu_host_pct is not None
    assert sample.usage.gpu_pct is None and sample.scope == "process"


def test_desktop_tree_rejects_pid_reuse_stale_and_excludes_system_network():
    snapshot = {"data_origin":"live_os","stale":False,"sampled_at_unix_ms":5,"ttl_ms":3,
                "root_pid":12,"process_count":3,"nodes":[
                    {"pid":12,"ppid":0,"create_time_ns":123,"working_set_ram_bytes":30,"ram_provenance":"measured"},
                    {"pid":13,"ppid":12,"create_time_ns":456,"working_set_ram_bytes":5,"ram_provenance":"measured"},
                    {"pid":14,"ppid":0,"create_time_ns":200,"working_set_ram_bytes":900,"ram_provenance":"measured"}],
                "cpu_provenance":"estimated","ram_provenance":"measured","total_working_set_ram_bytes":35,
                "system":{"network_rx_bytes_per_sec":5000}}
    usage = Usage.from_tree_snapshot(snapshot, root_identity=(12,123), now_ms=6)
    assert usage == Usage(ram_bytes=35, descendants=1)
    for identity, ts in [((12,42),6), ((12,123),20)]:
        with pytest.raises(ValueError):
            Usage.from_tree_snapshot(snapshot, root_identity=identity, now_ms=ts)


def test_normal_cli_entry_has_no_database_side_effects(tmp_path, monkeypatch, capsys):
    source = tmp_path / "sample.json"
    source.write_text(json.dumps({"intervals":[asdict(interval())]}), encoding="utf-8")
    root = tmp_path / "must-not-exist"
    monkeypatch.setattr(sys, "argv", ["ai-coordinator", "--root", str(root), "resource-fingerprint", "--file", str(source)])
    assert cli.main() == 0
    assert json.loads(capsys.readouterr().out)["profiles"][0]["activity"] == "review"
    assert not root.exists()


def test_advisory_wave_prefers_longest_observed_path_and_respects_dependencies():
    meta = {"activity":"review","stage":"local","scope":"process"}
    plan = {"task_id":"x","revision":1,"nodes":{k:{"title":k,"metadata":meta} for k in ["a","b","c"]},
            "edges":[{"from_node":"b","to_node":"c"}]}
    profiles = fingerprints([interval()])
    wave = ready_wave(plan, profiles, {"cpu_host_pct":40,"ram_bytes":400}, 1)
    assert wave["proposed"] == ["b"] and wave["deferred"] == {"a":"backpressure"}
    assert wave["observed_path_seconds"]["b"] == 2 and "c" not in wave["proposed"]
    wave = ready_wave(plan, profiles, {"cpu_host_pct":30,"ram_bytes":400}, 2)
    assert wave["deferred"]["a"]["exceeded"] == ["cpu_host_pct"]
    plan["nodes"]["b"]["metadata"] = {}
    assert ready_wave(plan, profiles, {"cpu_host_pct":30,"ram_bytes":400}, 2)["deferred"]["b"] == "unknown_profile"


@pytest.mark.parametrize("kind", [TransitionKind.HARDWARE_SWITCH, TransitionKind.SERVICE_REUSE,
                                   TransitionKind.RESOURCE_PAUSE, TransitionKind.QUOTA_PAUSE])
def test_atb_checkpoint_and_fencing_for_resource_transitions(kind):
    context = TransitionContext(kind, "worker", "worker")
    assert not evaluate_transition_buffer(context).allowed
    ready = replace(context, checkpoint_verified=True, hardware_compatible=True, service_identity_verified=True,
                    service_lease_verified=True, sandbox_validated=True)
    assert evaluate_transition_buffer(ready).allowed
    assert not evaluate_transition_buffer(replace(ready, unrevoked_prior_tokens=1)).allowed
    assert not evaluate_transition_buffer(replace(ready, expected_base_revision_matched=False)).allowed


def test_atb_service_identity_and_hardware_are_independent_gates():
    ctx = TransitionContext(TransitionKind.SERVICE_REUSE, "one", "two", checkpoint_verified=True)
    assert "service_identity_or_lease_unverified" in evaluate_transition_buffer(ctx).eliminatory_failures
    assert "hardware_compatibility_unverified" in evaluate_transition_buffer(
        replace(ctx, kind=TransitionKind.HARDWARE_SWITCH)).eliminatory_failures


# --- Budget ceilings come from the Governor's reserves, not from literals ---------------------------

MIB = 2**20


def _status(cpu_free=70.0, uncommitted_mib=4096, ram_total_mb=16384, min_cpu=10.0, min_ram=10.0,
            cpu_provenance="measured", ram_provenance="measured"):
    """The shape of ResourceGovernor.status() that the fingerprint reads."""
    return {"reserves": {"min_free_cpu_pct": min_cpu, "min_free_ram_pct": min_ram,
                         "uncommitted_ram_mib": uncommitted_mib},
            "system": {"cpu_free_pct": cpu_free, "ram_total_mb": ram_total_mb,
                       "cpu_provenance": cpu_provenance, "ram_provenance": ram_provenance}}


def test_cpu_ceiling_follows_the_governor_min_free_cpu_pct():
    from ai_coordinator.governor import GovernorConfig

    profiles = fingerprints([interval(), interval(run="next", stage="remote")])
    defaults = GovernorReserves.defaults()
    assert (defaults.min_free_cpu_pct, defaults.cpu_ceiling_pct) == (GovernorConfig().min_free_cpu_pct, 90.0)
    assert assess_overlap(profiles, {"cpu_host_pct": 90, "ram_bytes": 400})["fits_sampled_budgets"]
    with pytest.raises(ValueError, match="reserva do governor"):
        assess_overlap(profiles, {"cpu_host_pct": 90.5, "ram_bytes": 400})
    strict = GovernorReserves.from_config(GovernorConfig(min_free_cpu_pct=25.0))
    assert strict.cpu_ceiling_pct == 75.0 and strict.source == "GovernorConfig"
    assert assess_overlap(profiles, {"cpu_host_pct": 75, "ram_bytes": 400}, strict)["fits_sampled_budgets"]
    with pytest.raises(ValueError, match="25.0%"):
        assess_overlap(profiles, {"cpu_host_pct": 76, "ram_bytes": 400}, strict)
    loose = GovernorReserves.from_config(GovernorConfig(min_free_cpu_pct=5.0))
    assert assess_overlap(profiles, {"cpu_host_pct": 95, "ram_bytes": 400}, loose)["fits_sampled_budgets"]


def test_ram_ceiling_needs_a_known_total_and_follows_min_free_ram_pct():
    from ai_coordinator.governor import GovernorConfig

    profiles = fingerprints([interval(), interval(run="next", stage="remote")])
    reserves = GovernorReserves.from_config(GovernorConfig(min_free_ram_pct=10.0), ram_total_mb=1024)
    ceiling = 1024 * MIB - math.ceil(1024 * MIB * 10 / 100)  # the Governor's own floor rounding
    assert reserves.ram_total_bytes == 1024 * MIB and reserves.ram_ceiling_bytes == ceiling
    assert assess_overlap(profiles, {"cpu_host_pct": 40, "ram_bytes": ceiling}, reserves)["fits_sampled_budgets"]
    with pytest.raises(ValueError, match="RAM"):
        assess_overlap(profiles, {"cpu_host_pct": 40, "ram_bytes": ceiling + 1}, reserves)
    unknown_total = GovernorReserves.from_config(GovernorConfig(min_free_ram_pct=10.0))
    assert unknown_total.ram_total_bytes is None and unknown_total.ram_ceiling_bytes is None
    assert assess_overlap(profiles, {"cpu_host_pct": 40, "ram_bytes": 10**15}, unknown_total)
    with pytest.raises(ValueError):
        GovernorReserves(min_free_cpu_pct=-1, min_free_ram_pct=10)
    with pytest.raises(ValueError):
        GovernorReserves(min_free_cpu_pct=10, min_free_ram_pct=10, ram_total_bytes=0)


def test_reserves_from_a_real_governor_status(tmp_path):
    import sqlite3

    from ai_coordinator.governor import ResourceGovernor, SystemSnapshot

    def snap(ram_source):
        return SystemSnapshot(cpu_used_pct=30.0, cpu_free_pct=70.0, ram_used_pct=40.0, ram_free_pct=60.0,
                              ram_total_mb=16384, ram_avail_mb=9830, disk_free_gb=100.0, disk_used_pct=50.0,
                              observed_at="2026-12-01T21:00:00.000000Z", probe_duration_ms=1.0,
                              cpu_source="GetSystemTimes", ram_source=ram_source)

    current = {"snap": snap("GlobalMemoryStatusEx")}
    mem = sqlite3.connect(":memory:")
    db_path = tmp_path / "gov" / "governor.sqlite"
    db_path.parent.mkdir(parents=True)
    gov = ResourceGovernor(mem, tmp_path, shared_db_path=db_path, probe_fn=lambda: current["snap"])
    mem.close()
    try:
        gov.update_config(min_free_cpu_pct=20.0, min_free_ram_pct=15.0)
        status = gov.status()
        reserves = GovernorReserves.from_status(status)
        assert (reserves.min_free_cpu_pct, reserves.min_free_ram_pct) == (20.0, 15.0)
        assert reserves.cpu_ceiling_pct == 80.0 and reserves.source == "governor_status"
        assert reserves.ram_total_bytes == 16384 * MIB
        budgets = remaining_budgets_from_status(status)
        assert budgets == {"cpu_host_pct": 50.0, "ram_bytes": status["reserves"]["uncommitted_ram_mib"] * MIB}
        current["snap"] = snap("unavailable;GlobalMemoryStatusEx_failed;winerror=5")
        failed = gov.status()
        assert GovernorReserves.from_status(failed).ram_total_bytes is None
        assert "ram_bytes" not in remaining_budgets_from_status(failed)
    finally:
        gov.close()


def test_unknown_status_readings_are_left_out_never_zero():
    budgets = remaining_budgets_from_status(_status(cpu_provenance="unknown"))
    assert budgets == {"ram_bytes": 4096 * MIB}
    assert remaining_budgets_from_status(_status(ram_provenance="unknown")) == {"cpu_host_pct": 60.0}
    older = _status()
    del older["system"]["cpu_provenance"], older["system"]["ram_provenance"]
    older["system"]["cpu_source"] = "loadavg_estimate"  # an older status: CPU labelled, RAM not
    assert remaining_budgets_from_status(older) == {"cpu_host_pct": 60.0}
    assert GovernorReserves.from_status(older).ram_total_bytes is None
    meta = {"activity": "review", "stage": "local", "scope": "process"}
    plan = {"task_id": "x", "revision": 1, "nodes": {"a": {"title": "a", "metadata": meta}}, "edges": []}
    with pytest.raises(ValueError, match="known CPU and RAM budgets"):
        ready_wave(plan, fingerprints([interval()]), budgets, 1)


# What df47a50 wrote for asdict(interval()): no reserves, no tick fields.
OLDER_REPORT = {"intervals": [{
    "run": "run-1", "activity": "review", "stage": "local", "start_s": 2.0, "end_s": 3.0, "state": "productive",
    "scope": "process", "quality": None,
    "usage": {"cpu_host_pct": 20, "ram_bytes": 200, "gpu_pct": None, "vram_bytes": None,
              "disk_read_bytes_s": None, "disk_write_bytes_s": None, "network_rx_bytes_s": None,
              "network_tx_bytes_s": None, "descendants": None},
}], "overlap_budgets": {"cpu_host_pct": 40, "ram_bytes": 400}}


def test_older_report_json_loads_with_default_reserves(tmp_path):
    source = tmp_path / "older.json"
    source.write_text(json.dumps(OLDER_REPORT), encoding="utf-8")
    with pytest.raises(ValueError, match="at least two profiles"):
        read_report(source)  # one profile: the overlap check refuses, exactly as before
    single = dict(OLDER_REPORT)
    del single["overlap_budgets"]
    source.write_text(json.dumps(single), encoding="utf-8")
    report = read_report(source)
    profile, = report["profiles"]
    assert profile["metrics"]["cpu_host_pct"] == {"mean": 20, "peak": 20, "coverage": 1}
    assert report["reserves"]["source"] == "GovernorConfig.defaults" and report["reserves"]["cpu_ceiling_pct"] == 90.0
    assert report["schema_version"] == 1 and report["advisory_only"] is True


def test_cli_reads_reserves_and_budgets_from_a_saved_governor_status(tmp_path, monkeypatch, capsys):
    meta = {"activity": "review", "stage": "local", "scope": "process"}
    data = {"intervals": OLDER_REPORT["intervals"], "remaining_slots": 2,
            "plan": {"task_id": "x", "revision": 1, "nodes": {"a": {"title": "a", "metadata": meta}}, "edges": []}}
    source, status_file = tmp_path / "sample.json", tmp_path / "status.json"
    source.write_text(json.dumps(data), encoding="utf-8")
    status_file.write_text(json.dumps(_status(cpu_free=70.0, min_cpu=40.0)), encoding="utf-8")
    root = tmp_path / "must-not-exist"
    monkeypatch.setattr(sys, "argv", ["ai-coordinator", "--root", str(root), "resource-fingerprint",
                                      "--file", str(source), "--governor-status", str(status_file)])
    assert cli.main() == 0
    report = json.loads(capsys.readouterr().out)
    assert report["reserves"]["source"] == "governor_status" and report["reserves"]["cpu_ceiling_pct"] == 60.0
    assert report["wave"]["budget_source"] == "governor_status" and report["wave"]["proposed"] == ["a"]
    assert not root.exists()


def test_no_admission_module_imports_the_fingerprint():
    from pathlib import Path

    from ai_coordinator import governor, governor_guard, os_pressure, process

    for module in (governor, governor_guard, os_pressure, process):
        assert "resource_fingerprint" not in Path(module.__file__).read_text(encoding="utf-8"), module.__name__


# --- observe_process releases its sampling state and never breaks the observed work ------------------

def test_body_exception_propagates_unchanged_and_sampling_is_released(monkeypatch):
    from ai_coordinator import resource_fingerprint as rf

    calls = []

    class Clock:  # counts the sampler's clock reads: start, then the closing read in finally
        @staticmethod
        def monotonic():
            calls.append("monotonic")
            return float(len(calls))

        @staticmethod
        def process_time():
            return 0.0

    monkeypatch.setattr(rf, "time", Clock)
    events = []
    with pytest.raises(KeyError, match="from the body"):
        with observe_process(events, run="r", activity="a", stage="s", state=ActivityState.PRODUCTIVE):
            assert calls == ["monotonic"]
            raise KeyError("from the body")
    assert calls == ["monotonic", "monotonic"]  # the closing readings ran although the body raised
    assert events == []  # only a completed body appends an interval


def test_a_failing_reading_is_unknown_and_never_escapes(monkeypatch):
    from ai_coordinator import resource_fingerprint as rf

    def broken():
        raise OSError("GetProcessMemoryInfo winerror=5")

    monkeypatch.setattr(rf, "_working_set_bytes", broken)
    monkeypatch.setattr(rf, "_disk_bytes", broken)
    events = []
    with observe_process(events, run="r", activity="a", stage="s", state=ActivityState.PRODUCTIVE):
        sum(range(10000))
    sample, = events
    assert sample.usage.ram_bytes is None and sample.usage.disk_read_bytes_s is None
    assert sample.usage.cpu_host_pct is not None


def test_a_broken_sample_never_replaces_the_body_outcome(monkeypatch):
    from ai_coordinator import resource_fingerprint as rf

    def explode(*args, **kwargs):
        raise RuntimeError("sampler bug")

    monkeypatch.setattr(rf, "_process_interval", explode)
    events = []
    with observe_process(events, run="r", activity="a", stage="s", state=ActivityState.PRODUCTIVE):
        pass
    assert events == []
    with pytest.raises(ZeroDivisionError):
        with observe_process(events, run="r", activity="a", stage="s", state=ActivityState.PRODUCTIVE):
            1 / 0


def test_caller_errors_raise_before_the_body_runs():
    ran = []
    with pytest.raises(ValueError, match="required"):
        with observe_process([], run=" ", activity="a", stage="s", state=ActivityState.PRODUCTIVE):
            ran.append(True)
    assert ran == []


# --- Intervals shorter than the OS timer tick are flagged low confidence, not dropped -----------------

@pytest.mark.parametrize("tick,source,sub_tick,confidence", [
    (10.0, "test_tick", True, "low"),
    (1e-9, "test_tick", False, "normal"),
    (None, "unavailable;test_reason", None, "normal"),
])
def test_sub_tick_intervals_are_kept_and_marked(monkeypatch, tick, source, sub_tick, confidence):
    from ai_coordinator import resource_fingerprint as rf

    monkeypatch.setattr(rf, "_TIMER_TICK", (tick, source))
    events = []
    with observe_process(events, run="r", activity="a", stage="s", state=ActivityState.PRODUCTIVE):
        sum(range(1000))
    sample, = events
    assert (sample.sub_tick, sample.confidence) == (sub_tick, confidence)
    assert (sample.timer_tick_s, sample.timer_tick_source) == (tick, source)
    assert sample.usage.cpu_host_pct is not None  # the value is kept either way
    profile, = fingerprints(events)
    assert profile["sub_tick_intervals"] == (1 if sub_tick else 0)
    assert profile["low_confidence_s"] == (sample.end_s - sample.start_s if sub_tick else 0)
    assert profile["metrics"]["cpu_host_pct"]["coverage"] == 1


def test_real_os_timer_tick_is_labelled():
    from ai_coordinator import resource_fingerprint as rf

    tick, source = rf._read_os_timer_tick()
    if sys.platform == "win32":
        assert source == "GetSystemTimeAdjustment.lpTimeIncrement"
    else:
        assert source == "sysconf(SC_CLK_TCK)"
    assert tick is not None and 0 < tick <= 0.1


def test_sub_tick_requires_low_confidence_and_valid_labels():
    with pytest.raises(ValueError, match="sub-tick"):
        interval(sub_tick=True)
    with pytest.raises(ValueError):
        interval(confidence="high")
    with pytest.raises(ValueError):
        interval(sub_tick=1, confidence="low")
    with pytest.raises(ValueError):
        interval(timer_tick_s=0)
    flagged = interval(sub_tick=True, confidence="low", timer_tick_s=0.015625, timer_tick_source="test")
    assert Interval.from_dict(json.loads(json.dumps(asdict(flagged)))) == flagged


# --- Job accounting (process.query_job_accounting) as a fingerprint interval -------------------------

def _job_reading(cpu_user_s, cpu_kernel_s, observed_at_ms=1_000, **extra):
    from ai_coordinator.process import JOB_ACCOUNTING_FIELDS

    reading = dict.fromkeys(JOB_ACCOUNTING_FIELDS)
    reading.update(cpu_user_s=cpu_user_s, cpu_kernel_s=cpu_kernel_s, read_bytes=10**9, peak_job_memory_bytes=2**30,
                   active_processes=3, total_processes=5, scope="job_lifetime_totals",
                   source="QueryInformationJobObject", observed_at_ms=observed_at_ms, **extra)
    return reading


def test_job_accounting_maps_cpu_only_and_names_what_does_not_fit(monkeypatch):
    from ai_coordinator import resource_fingerprint as rf
    from ai_coordinator.process import JOB_ACCOUNTING_FIELDS

    monkeypatch.setattr(rf, "_TIMER_TICK", (0.015625, "test_tick"))
    before, after = _job_reading(1.0, 0.5), _job_reading(3.0, 1.5, observed_at_ms=3_000)
    sample = rf.interval_from_job_accounting(before, after, run="r", activity="exec", stage="tests",
                                             state=ActivityState.PRODUCTIVE, start_s=10.0, end_s=12.0, cores=4)
    assert sample.scope == "tree" and sample.usage == Usage(cpu_host_pct=37.5)  # 3 CPU s / (2 s x 4 cores)
    assert (sample.sub_tick, sample.confidence) == (False, "normal")
    assert set(rf.JOB_ACCOUNTING_UNMAPPED) == set(JOB_ACCOUNTING_FIELDS) - {"cpu_user_s", "cpu_kernel_s"}
    fresh = rf.interval_from_job_accounting(None, after, run="r", activity="exec", stage="tests",
                                            state=ActivityState.PRODUCTIVE, start_s=10.0, end_s=12.0, cores=4)
    assert fresh.usage.cpu_host_pct == 56.25  # lifetime totals of a Job created at start_s: 4.5 CPU s
    short = rf.interval_from_job_accounting(before, after, run="r", activity="exec", stage="tests",
                                            state=ActivityState.PRODUCTIVE, start_s=10.0, end_s=10.01, cores=4)
    assert (short.sub_tick, short.confidence, short.usage.cpu_host_pct) == (True, "low", 100.0)


@pytest.mark.parametrize("before,after,kwargs", [
    (None, None, {}),
    (None, {"cpu_user_s": 1.0, "cpu_kernel_s": 1.0}, {}),                                   # not a Job reading
    (None, "job", {}),
    ("BEFORE", "AFTER_UNKNOWN_CPU", {}),
    ("AFTER", "BEFORE", {}),                                                             # totals went backwards
    ("BEFORE", "AFTER", {"end_s": 10.0}),                                                # no duration
    ("BEFORE", "AFTER", {"cores": 0}),
    ("BEFORE", "AFTER_EARLIER_CLOCK", {}),
])
def test_job_accounting_that_does_not_fit_returns_none(before, after, kwargs):
    from ai_coordinator import resource_fingerprint as rf

    named = {"BEFORE": _job_reading(1.0, 0.5), "AFTER": _job_reading(3.0, 1.5, observed_at_ms=3_000),
             "AFTER_UNKNOWN_CPU": _job_reading(None, 1.5), "AFTER_EARLIER_CLOCK": _job_reading(3.0, 1.5, observed_at_ms=1)}
    before, after = (named.get(v, v) if isinstance(v, str) else v for v in (before, after))
    args = {"run": "r", "activity": "exec", "stage": "tests", "state": ActivityState.PRODUCTIVE,
            "start_s": 10.0, "end_s": 12.0, "cores": 4, **kwargs}
    assert rf.interval_from_job_accounting(before, after, **args) is None
