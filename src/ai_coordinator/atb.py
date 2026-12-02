"""Adaptive Transition Buffer (ATB) — Contracts and Isolated Simulation.

Inspired by 3D-printer purge towers: transitions between agents, models,
contexts, tools, strategies, or scopes must pass through proportional
preparation, isolation, stabilization, and validation before assuming
operations on the main mission.

In Phase 4D.5.1/4D.5.2, this module provides pure, isolated contracts and
deterministic simulations only (no autonomous side effects).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Tuple


class TransitionKind(str, Enum):
    SAME_AGENT_SAME_TASK = "same_agent_same_task"
    SAME_AGENT_NEW_TASK = "same_agent_new_task"
    CAPABILITY_OR_MODEL_SWITCH = "capability_or_model_switch"
    TOOL_OR_PERMISSION_CHANGE = "tool_or_permission_change"
    PROFILE_OR_PROJECT_SWITCH = "profile_or_project_switch"
    UNEXPECTED_FAILURE = "unexpected_failure"
    PLAN_REVISION_CHANGE = "plan_revision_change"
    COMPROMISED_CONTEXT = "compromised_context"
    HARDWARE_SWITCH = "hardware_switch"
    SERVICE_REUSE = "service_reuse"
    QUOTA_PAUSE = "quota_pause"
    RESOURCE_PAUSE = "resource_pause"


class PurgeIntensity(str, Enum):
    MINIMAL = "minimal"
    SELECTIVE = "selective"
    ADAPTIVE = "adaptive"
    RIGOROUS = "rigorous"
    FULL_ISOLATION = "full_isolation"
    FULL_RECONCILIATION = "full_reconciliation"
    QUARANTINE = "quarantine"


@dataclass(frozen=True)
class TransitionContext:
    """Input state describing a proposed transition between executors/states."""

    kind: TransitionKind
    source_executor: str
    target_executor: str
    same_project: bool = True
    same_profile: bool = True
    same_goal: bool = True
    prior_revision_active_writers: int = 0
    uncertain_resources_count: int = 0
    unrevoked_prior_tokens: int = 0
    prior_failures_count: int = 0
    context_compromised: bool = False
    untrusted_data_framed: bool = True
    sandbox_validated: bool = False
    expected_base_revision_matched: bool = True
    checkpoint_verified: bool = False
    hardware_compatible: bool = False
    service_identity_verified: bool = False
    service_lease_verified: bool = False


@dataclass(frozen=True)
class TransitionDecision:
    """Deterministic ATB evaluation output (eliminatory invariants first)."""

    allowed: bool
    intensity: PurgeIntensity
    eliminatory_failures: Tuple[str, ...] = ()
    required_actions: Tuple[str, ...] = ()
    quarantine_required: bool = False
    advisory_only: bool = True


_INTENSITY_BY_KIND = {
    TransitionKind.SAME_AGENT_SAME_TASK: PurgeIntensity.MINIMAL,
    TransitionKind.SAME_AGENT_NEW_TASK: PurgeIntensity.SELECTIVE,
    TransitionKind.CAPABILITY_OR_MODEL_SWITCH: PurgeIntensity.ADAPTIVE,
    TransitionKind.TOOL_OR_PERMISSION_CHANGE: PurgeIntensity.RIGOROUS,
    TransitionKind.PROFILE_OR_PROJECT_SWITCH: PurgeIntensity.FULL_ISOLATION,
    TransitionKind.UNEXPECTED_FAILURE: PurgeIntensity.FULL_RECONCILIATION,
    TransitionKind.PLAN_REVISION_CHANGE: PurgeIntensity.RIGOROUS,
    TransitionKind.COMPROMISED_CONTEXT: PurgeIntensity.QUARANTINE,
    TransitionKind.HARDWARE_SWITCH: PurgeIntensity.ADAPTIVE,
    TransitionKind.SERVICE_REUSE: PurgeIntensity.RIGOROUS,
    TransitionKind.QUOTA_PAUSE: PurgeIntensity.SELECTIVE,
    TransitionKind.RESOURCE_PAUSE: PurgeIntensity.SELECTIVE,
}


def evaluate_transition_buffer(ctx: TransitionContext) -> TransitionDecision:
    """Evaluate eliminatory invariants and required ATB preparation steps.

    Never uses arbitrary purge percentages as a security gate; mandatory
    invariants are strictly eliminatory.
    """
    failures = []
    actions = ["preserve_confirmed_state_and_invariants"]
    switching = ctx.kind in (TransitionKind.HARDWARE_SWITCH, TransitionKind.SERVICE_REUSE)
    pausing = ctx.kind in (TransitionKind.QUOTA_PAUSE, TransitionKind.RESOURCE_PAUSE)
    if switching or pausing:
        actions.append("prepare_context_from_verified_checkpoint")
        if not ctx.checkpoint_verified or not ctx.expected_base_revision_matched:
            failures.append("unverified_transition_checkpoint")
        if ctx.unrevoked_prior_tokens > 0:
            failures.append("unfenced_transition")
    if ctx.kind == TransitionKind.HARDWARE_SWITCH:
        actions.append("validate_artifact_format_and_target_capacity")
        if not ctx.hardware_compatible:
            failures.append("hardware_compatibility_unverified")
    if ctx.kind == TransitionKind.SERVICE_REUSE:
        actions.append("reconcile_service_identity_lease_and_scope")
        if not ctx.service_identity_verified or not ctx.service_lease_verified:
            failures.append("service_identity_or_lease_unverified")
    if pausing:
        actions.extend(("release_idle_services_cooperatively", "require_fresh_admission_before_resume"))

    if ctx.prior_revision_active_writers > 0:
        failures.append("prior_revision_still_writing")
    if ctx.uncertain_resources_count > 0:
        failures.append("uncertain_resources_pending_reconciliation")
    if not ctx.same_project and ctx.kind != TransitionKind.PROFILE_OR_PROJECT_SWITCH:
        failures.append("cross_project_transition_without_scope_isolation")
    if not ctx.same_profile and ctx.kind != TransitionKind.PROFILE_OR_PROJECT_SWITCH:
        failures.append("cross_profile_transition_without_scope_isolation")
    if not ctx.untrusted_data_framed:
        failures.append("untrusted_historical_data_not_framed")
    if ctx.kind == TransitionKind.PLAN_REVISION_CHANGE and not ctx.expected_base_revision_matched:
        failures.append("base_revision_mismatch")
    if (
        ctx.kind in (TransitionKind.TOOL_OR_PERMISSION_CHANGE, TransitionKind.UNEXPECTED_FAILURE)
        or ctx.source_executor != ctx.target_executor
    ) and ctx.unrevoked_prior_tokens > 0:
        failures.append("prior_capability_tokens_not_revoked")

    intensity = _INTENSITY_BY_KIND[ctx.kind]
    quarantine = ctx.context_compromised or ctx.kind == TransitionKind.COMPROMISED_CONTEXT
    if quarantine:
        intensity = PurgeIntensity.QUARANTINE
        actions.append("quarantine_suspect_context_and_reconstruct_from_trusted_sources")

    if ctx.kind in (TransitionKind.SAME_AGENT_NEW_TASK, TransitionKind.CAPABILITY_OR_MODEL_SWITCH):
        actions.append("purge_obsolete_active_context_preserving_persistent_memory")
    if ctx.kind in (TransitionKind.UNEXPECTED_FAILURE, TransitionKind.PROFILE_OR_PROJECT_SWITCH) or ctx.prior_failures_count > 0:
        actions.append("reconcile_processes_leases_and_resource_ledger")
    if not ctx.sandbox_validated and intensity in (
        PurgeIntensity.RIGOROUS,
        PurgeIntensity.FULL_ISOLATION,
        PurgeIntensity.FULL_RECONCILIATION,
        PurgeIntensity.QUARANTINE,
    ):
        actions.append("stabilize_and_validate_in_sandbox_before_main_mission")

    actions.append("record_atb_transition_metrics")
    return TransitionDecision(
        allowed=len(failures) == 0,
        intensity=intensity,
        eliminatory_failures=tuple(failures),
        required_actions=tuple(actions),
        quarantine_required=quarantine,
        advisory_only=True,
    )
