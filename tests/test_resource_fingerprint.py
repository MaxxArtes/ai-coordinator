from dataclasses import asdict, replace
import json
import sys

import pytest

from ai_coordinator import cli
from ai_coordinator.atb import TransitionContext, TransitionKind, evaluate_transition_buffer
from ai_coordinator.resource_fingerprint import (
    ActivityState, Interval, Usage, assess_overlap, fingerprints, observe_process, ready_wave,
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
