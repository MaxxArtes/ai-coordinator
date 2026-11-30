"""Deterministic tests for Phase 4D.5.2 Heterogeneous Processing & ATB contracts."""
from ai_coordinator.atb import (
    PurgeIntensity,
    TransitionContext,
    TransitionKind,
    evaluate_transition_buffer,
)
from ai_coordinator.heterogeneous import (
    AvailabilityState,
    CapabilityBinding,
    HardwareProfile,
    LogicalCapability,
    ResourceKind,
    TaskRequirement,
    probe_local_hardware,
    select_consultative,
    simulate_routing,
)


def _sample_bindings():
    # Note: the same AI ("claude:sonnet") appears as both E and P depending on context,
    # proving logical categories are not permanently locked to a single vendor/model.
    return [
        CapabilityBinding(
            binding_id="det-pytest",
            logical_capability=LogicalCapability.D,
            resource_kind=ResourceKind.DETERMINISTIC_TOOL,
            provider="local",
            executor_id="local:pytest",
            quality_score=1.0,
            estimated_cost_usd=0.0,
            estimated_latency_ms=800,
            availability=AvailabilityState.AVAILABLE,
            quota_remaining=1.0,
            hardware_capacity=HardwareProfile(cpu_cores=4, ram_mb=4096),
            available_tools=("pytest", "ast"),
            max_context_tokens=1_000_000,
            granted_permissions=("read",),
            historical_reliability=0.99,
        ),
        CapabilityBinding(
            binding_id="ai-sonnet-econ",
            logical_capability=LogicalCapability.E,
            resource_kind=ResourceKind.LLM_REMOTE,
            provider="anthropic",
            executor_id="claude:sonnet",
            context_tags=("triage", "draft"),
            supported_complexities=(0.0, 0.6),
            quality_score=0.82,
            estimated_cost_usd=0.01,
            estimated_latency_ms=1200,
            availability=AvailabilityState.AVAILABLE,
            quota_remaining=0.5,
            max_context_tokens=200_000,
            granted_permissions=("read",),
            historical_reliability=0.95,
        ),
        CapabilityBinding(
            binding_id="ai-sonnet-plan",
            logical_capability=LogicalCapability.P,
            resource_kind=ResourceKind.LLM_REMOTE,
            provider="anthropic",
            executor_id="claude:sonnet",
            context_tags=("architecture", "deep-analysis"),
            supported_complexities=(0.4, 1.0),
            quality_score=0.93,
            estimated_cost_usd=0.08,
            estimated_latency_ms=4500,
            availability=AvailabilityState.AVAILABLE,
            quota_remaining=0.5,
            max_context_tokens=200_000,
            granted_permissions=("read",),
            historical_reliability=0.94,
        ),
        CapabilityBinding(
            binding_id="ai-local-gpu-s",
            logical_capability=LogicalCapability.S,
            resource_kind=ResourceKind.LLM_LOCAL,
            provider="ollama",
            executor_id="local:vision-32b",
            quality_score=0.88,
            estimated_cost_usd=0.0,
            estimated_latency_ms=3000,
            availability=AvailabilityState.AVAILABLE,
            quota_remaining=1.0,
            hardware_capacity=HardwareProfile(cpu_cores=8, ram_mb=16384, vram_mb=8192),
            max_context_tokens=32_000,
            granted_permissions=("read",),
            historical_reliability=0.90,
        ),
        CapabilityBinding(
            binding_id="human-op",
            logical_capability=LogicalCapability.H,
            resource_kind=ResourceKind.HUMAN_OPERATOR,
            provider="human",
            executor_id="human:operator",
            quality_score=0.99,
            estimated_cost_usd=0.0,
            estimated_latency_ms=60_000,
            availability=AvailabilityState.AVAILABLE,
            quota_remaining=1.0,
            max_context_tokens=100_000,
            granted_permissions=("read", "approve"),
            historical_reliability=0.99,
        ),
        CapabilityBinding(
            binding_id="verifier-independent",
            logical_capability=LogicalCapability.V,
            resource_kind=ResourceKind.LLM_REMOTE,
            provider="openai",
            executor_id="codex:verifier",
            quality_score=0.95,
            estimated_cost_usd=0.05,
            estimated_latency_ms=3500,
            availability=AvailabilityState.AVAILABLE,
            quota_remaining=0.8,
            max_context_tokens=128_000,
            granted_permissions=("read",),
            historical_reliability=0.96,
        ),
    ]


def test_same_ai_serves_multiple_logical_capabilities_by_context():
    bindings = _sample_bindings()
    econ_req = TaskRequirement(task_id="t1", required_capability=LogicalCapability.E, complexity=0.2, required_quality=0.7)
    plan_req = TaskRequirement(task_id="t2", required_capability=LogicalCapability.P, complexity=0.9, required_quality=0.9)

    econ_sel = select_consultative(econ_req, bindings)
    plan_sel = select_consultative(plan_req, bindings)

    assert econ_sel.selected is not None and econ_sel.selected.binding_id == "ai-sonnet-econ"
    assert plan_sel.selected is not None and plan_sel.selected.binding_id == "ai-sonnet-plan"
    assert econ_sel.selected.executor_id == plan_sel.selected.executor_id == "claude:sonnet"


def test_unavailability_unknown_capacity_and_insufficient_resources():
    bindings = [
        CapabilityBinding(
            binding_id="cooldown-node",
            logical_capability=LogicalCapability.P,
            resource_kind=ResourceKind.LLM_REMOTE,
            provider="openai",
            executor_id="codex:main",
            quality_score=0.95,
            estimated_cost_usd=0.05,
            estimated_latency_ms=2000,
            availability=AvailabilityState.COOLDOWN,
            quota_remaining=0.5,
            max_context_tokens=128_000,
            historical_reliability=0.95,
        ),
        CapabilityBinding(
            binding_id="unknown-metrics",
            logical_capability=LogicalCapability.P,
            resource_kind=ResourceKind.LLM_REMOTE,
            provider="openrouter",
            executor_id="openrouter:mystery",
            quality_score=None,
            availability=AvailabilityState.AVAILABLE,
        ),
        CapabilityBinding(
            binding_id="low-vram",
            logical_capability=LogicalCapability.S,
            resource_kind=ResourceKind.LLM_LOCAL,
            provider="ollama",
            executor_id="local:small",
            quality_score=0.9,
            estimated_cost_usd=0.0,
            estimated_latency_ms=1000,
            availability=AvailabilityState.AVAILABLE,
            quota_remaining=1.0,
            hardware_capacity=HardwareProfile(cpu_cores=4, ram_mb=8192, vram_mb=4096),
            max_context_tokens=16_000,
            historical_reliability=0.9,
        ),
    ]

    req_p = TaskRequirement(task_id="tp", required_capability=LogicalCapability.P, required_quality=0.8)
    res_p = select_consultative(req_p, bindings)
    assert res_p.status == "no_eligible_candidate"
    codes_p = {r.binding_id: r.code for r in res_p.rejected}
    assert codes_p["cooldown-node"] == "cooldown"
    assert codes_p["unknown-metrics"] == "unknown_capacity"

    req_s = TaskRequirement(
        task_id="ts",
        required_capability=LogicalCapability.S,
        hardware=HardwareProfile(vram_mb=16384, gpu_required=True),
    )
    res_s = select_consultative(req_s, bindings)
    assert res_s.status == "no_eligible_candidate"
    assert any(r.binding_id == "low-vram" and r.code == "insufficient_hardware" for r in res_s.rejected)


def test_deterministic_routing_simulation_across_all_categories():
    bindings = _sample_bindings()
    reqs = [
        TaskRequirement("r-d", LogicalCapability.D, required_tools=("pytest",), max_cost_usd=0.0),
        TaskRequirement("r-e", LogicalCapability.E, complexity=0.3, required_quality=0.7),
        TaskRequirement("r-p", LogicalCapability.P, complexity=0.8, required_quality=0.9),
        TaskRequirement("r-s", LogicalCapability.S, hardware=HardwareProfile(vram_mb=8192, gpu_required=True)),
        TaskRequirement("r-h", LogicalCapability.H, required_permissions=("approve",)),
        TaskRequirement("r-v", LogicalCapability.V, required_quality=0.9),
    ]
    sim = simulate_routing(reqs, bindings)
    assert sim["advisory_only"] is True
    assert sim["total_tasks"] == 6
    assert sim["selected_count"] == 6
    assert sim["unassigned_count"] == 0


def test_atb_eliminatory_invariants_and_proportional_intensity():
    # Eliminatory invariant blocks transition even when everything else looks fine
    blocked = evaluate_transition_buffer(
        TransitionContext(
            kind=TransitionKind.CAPABILITY_OR_MODEL_SWITCH,
            source_executor="codex:main",
            target_executor="claude:sonnet",
            prior_revision_active_writers=1,
            uncertain_resources_count=1,
            unrevoked_prior_tokens=1,
            untrusted_data_framed=False,
        )
    )
    assert blocked.allowed is False
    assert set(blocked.eliminatory_failures) == {
        "prior_revision_still_writing",
        "uncertain_resources_pending_reconciliation",
        "prior_capability_tokens_not_revoked",
        "untrusted_historical_data_not_framed",
    }

    # Nominal same-agent same-task uses minimal preparation
    minimal = evaluate_transition_buffer(
        TransitionContext(
            kind=TransitionKind.SAME_AGENT_SAME_TASK,
            source_executor="claude:sonnet",
            target_executor="claude:sonnet",
        )
    )
    assert minimal.allowed is True
    assert minimal.intensity == PurgeIntensity.MINIMAL

    # Compromised context enforces quarantine
    quarantine = evaluate_transition_buffer(
        TransitionContext(
            kind=TransitionKind.COMPROMISED_CONTEXT,
            source_executor="openrouter:a",
            target_executor="claude:sonnet",
            context_compromised=True,
        )
    )
    assert quarantine.allowed is True
    assert quarantine.intensity == PurgeIntensity.QUARANTINE
    assert quarantine.quarantine_required is True
    assert "stabilize_and_validate_in_sandbox_before_main_mission" in quarantine.required_actions


def test_probe_local_hardware_is_non_destructive():
    hw = probe_local_hardware()
    assert hw.cpu_cores is None or hw.cpu_cores >= 1
    assert hw.ram_mb is None or hw.ram_mb > 0
    assert hw.vram_mb is None or hw.vram_mb > 0


def test_hardware_reports_ram_and_does_not_add_vram_across_devices(monkeypatch):
    from ai_coordinator import heterogeneous

    monkeypatch.setattr(heterogeneous, "_physical_ram_mb", lambda: 16384)
    monkeypatch.setattr(heterogeneous.shutil, "which", lambda _: "synthetic-nvidia-smi")
    monkeypatch.setattr(heterogeneous.subprocess, "check_output", lambda *_, **__: "2048\n4096\n")
    hardware = probe_local_hardware()
    assert hardware.ram_mb == 16384
    assert hardware.vram_mb == 4096


def test_quota_permissions_and_ram_are_hard_requirements():
    from dataclasses import replace

    request = TaskRequirement(
        "approval", LogicalCapability.H, min_quota_remaining=0.10,
        required_permissions=("approve",), hardware=HardwareProfile(ram_mb=1024),
    )
    verified = CapabilityBinding(
        "reviewer", LogicalCapability.H, ResourceKind.HUMAN_OPERATOR, "local", "reviewer",
        quality_score=0.9, quota_remaining=0.10,
        granted_permissions=("approve",), hardware_capacity=HardwareProfile(ram_mb=1024),
    )
    candidates = [
        replace(verified, binding_id="unknown", quota_remaining=None),
        replace(verified, binding_id="over-quota", quota_remaining=0.09),
        replace(verified, binding_id="no-permission", granted_permissions=()),
        replace(verified, binding_id="low-ram", hardware_capacity=HardwareProfile(ram_mb=512)),
        verified,
    ]
    decision = select_consultative(request, candidates, allow_unknown_metrics=True)
    assert decision.selected.binding_id == "reviewer"
    assert {reason.binding_id for reason in decision.rejected} == {
        "unknown", "over-quota", "no-permission", "low-ram",
    }
