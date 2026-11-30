"""Consultative Heterogeneous Processing Contracts & Routing (Phase 4D.5.2).

Separates logical capability units (P/E/D/S/H/V) from physical resources
(AI clients/models, deterministic local runners, human operators) without
permanently binding any logical category to a specific vendor or model.

Strictly consultative and deterministic: performs no autonomous dispatch,
no file mutations, and no external LLM calls.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import os
import shutil
import subprocess
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple


class LogicalCapability(str, Enum):
    """Logical processing unit categories for heterogeneous coordination."""

    P = "P"  # Raciocínio avançado (advanced reasoning / planning)
    E = "E"  # Processamento econômico (economic / fast triage & drafting)
    D = "D"  # Processamento determinístico (zero-LLM local scripts, AST, SQL, tests)
    S = "S"  # Capacidades especializadas (multimodal, security, domain-specific)
    H = "H"  # Intervenção humana (human-in-the-loop review / approval)
    V = "V"  # Validação independente (independent verifier / oracle)


class ResourceKind(str, Enum):
    """Physical execution substrate behind a logical capability binding."""

    LLM_REMOTE = "llm_remote"
    LLM_LOCAL = "llm_local"
    DETERMINISTIC_TOOL = "deterministic_tool"
    HUMAN_OPERATOR = "human_operator"


class AvailabilityState(str, Enum):
    AVAILABLE = "available"
    COOLDOWN = "cooldown"
    UNAVAILABLE = "unavailable"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class HardwareProfile:
    """Physical hardware requirements or capacity (None = unknown)."""

    cpu_cores: Optional[int] = None
    ram_mb: Optional[int] = None
    vram_mb: Optional[int] = None
    gpu_required: bool = False


@dataclass(frozen=True)
class TaskRequirement:
    """12-dimension task requirement profile for consultative capability selection."""

    task_id: str
    required_capability: LogicalCapability
    complexity: float = 0.5          # 0.0 .. 1.0
    required_quality: float = 0.7    # 0.0 .. 1.0
    risk: float = 0.3                # 0.0 .. 1.0
    max_cost_usd: Optional[float] = None
    max_latency_ms: Optional[int] = None
    min_quota_remaining: Optional[float] = None  # 0.0 .. 1.0
    hardware: HardwareProfile = field(default_factory=HardwareProfile)
    required_tools: Tuple[str, ...] = ()
    required_context_tokens: int = 0
    required_permissions: Tuple[str, ...] = ()
    min_historical_reliability: float = 0.0  # 0.0 .. 1.0


@dataclass(frozen=True)
class CapabilityBinding:
    """Context-dependent binding of a physical resource to a logical capability.

    A single physical AI (client/model) may appear in multiple bindings for
    different logical capabilities (e.g., E for simple tasks, P for deep analysis,
    or V when acting as an independent reviewer) depending on context.
    """

    binding_id: str
    logical_capability: LogicalCapability
    resource_kind: ResourceKind
    provider: str
    executor_id: str                 # e.g. "codex:gpt-5", "local:pytest", "human:operator"
    context_tags: Tuple[str, ...] = ()
    supported_complexities: Tuple[float, float] = (0.0, 1.0)
    quality_score: Optional[float] = None         # None => unknown
    max_risk_handled: float = 1.0
    estimated_cost_usd: Optional[float] = None    # None => unknown
    estimated_latency_ms: Optional[int] = None    # None => unknown
    availability: AvailabilityState = AvailabilityState.AVAILABLE
    quota_remaining: Optional[float] = None       # 0.0 .. 1.0, None => unknown
    hardware_capacity: HardwareProfile = field(default_factory=HardwareProfile)
    available_tools: Tuple[str, ...] = ()
    max_context_tokens: Optional[int] = None      # None => unknown
    granted_permissions: Tuple[str, ...] = ()
    historical_reliability: Optional[float] = None  # 0.0 .. 1.0, None => unknown


@dataclass(frozen=True)
class RejectionReason:
    binding_id: str
    code: str
    detail: str


@dataclass(frozen=True)
class CandidateScore:
    binding_id: str
    executor_id: str
    logical_capability: LogicalCapability
    score: float
    estimated_cost_usd: Optional[float]
    estimated_latency_ms: Optional[int]
    quality_score: Optional[float]
    historical_reliability: Optional[float]


@dataclass(frozen=True)
class ConsultativeSelection:
    """Read-only consultative routing decision with full auditability."""

    task_id: str
    required_capability: LogicalCapability
    selected: Optional[CandidateScore]
    ranked_candidates: Tuple[CandidateScore, ...]
    rejected: Tuple[RejectionReason, ...]
    advisory_only: bool = True

    @property
    def status(self) -> str:
        return "selected" if self.selected is not None else "no_eligible_candidate"


def _hardware_satisfies(cap: HardwareProfile, req: HardwareProfile) -> Optional[str]:
    """Return rejection code if hardware fails or is unknown when required."""
    if req.gpu_required and (cap.vram_mb is None or cap.vram_mb <= 0):
        return "unknown_capacity" if cap.vram_mb is None else "insufficient_hardware"
    if req.cpu_cores is not None:
        if cap.cpu_cores is None:
            return "unknown_capacity"
        if cap.cpu_cores < req.cpu_cores:
            return "insufficient_hardware"
    if req.ram_mb is not None:
        if cap.ram_mb is None:
            return "unknown_capacity"
        if cap.ram_mb < req.ram_mb:
            return "insufficient_hardware"
    if req.vram_mb is not None:
        if cap.vram_mb is None:
            return "unknown_capacity"
        if cap.vram_mb < req.vram_mb:
            return "insufficient_hardware"
    return None


def evaluate_binding_eligibility(
    req: TaskRequirement,
    binding: CapabilityBinding,
    *,
    allow_unknown_metrics: bool = False,
) -> Optional[RejectionReason]:
    """Evaluate a single physical binding against a task's 12-dimension contract."""
    if binding.logical_capability != req.required_capability:
        return RejectionReason(
            binding.binding_id,
            "capability_mismatch",
            f"Binding provides {binding.logical_capability.value}, task requires {req.required_capability.value}",
        )

    if binding.availability == AvailabilityState.UNAVAILABLE:
        return RejectionReason(binding.binding_id, "unavailable", "Executor is marked unavailable")
    if binding.availability == AvailabilityState.COOLDOWN:
        return RejectionReason(binding.binding_id, "cooldown", "Executor is in cooldown")
    if binding.availability == AvailabilityState.UNKNOWN:
        return RejectionReason(binding.binding_id, "unknown_capacity", "Availability state is unknown")

    min_c, max_c = binding.supported_complexities
    if not (min_c <= req.complexity <= max_c):
        return RejectionReason(
            binding.binding_id,
            "complexity_out_of_range",
            f"Task complexity {req.complexity:.2f} outside [{min_c:.2f}, {max_c:.2f}]",
        )

    if req.risk > binding.max_risk_handled:
        return RejectionReason(
            binding.binding_id,
            "risk_exceeds_limit",
            f"Task risk {req.risk:.2f} exceeds binding limit {binding.max_risk_handled:.2f}",
        )

    if binding.quality_score is None:
        if not allow_unknown_metrics:
            return RejectionReason(binding.binding_id, "unknown_capacity", "Quality score is unknown")
    elif binding.quality_score < req.required_quality:
        return RejectionReason(
            binding.binding_id,
            "insufficient_quality",
            f"Quality {binding.quality_score:.2f} < required {req.required_quality:.2f}",
        )

    if req.max_cost_usd is not None:
        if binding.estimated_cost_usd is None:
            if not allow_unknown_metrics:
                return RejectionReason(binding.binding_id, "unknown_capacity", "Estimated cost is unknown")
        elif binding.estimated_cost_usd > req.max_cost_usd:
            return RejectionReason(
                binding.binding_id,
                "budget_exceeded",
                f"Estimated cost {binding.estimated_cost_usd:.4f} > max {req.max_cost_usd:.4f}",
            )

    if req.max_latency_ms is not None:
        if binding.estimated_latency_ms is None:
            if not allow_unknown_metrics:
                return RejectionReason(binding.binding_id, "unknown_capacity", "Estimated latency is unknown")
        elif binding.estimated_latency_ms > req.max_latency_ms:
            return RejectionReason(
                binding.binding_id,
                "latency_exceeded",
                f"Estimated latency {binding.estimated_latency_ms}ms > max {req.max_latency_ms}ms",
            )

    if req.min_quota_remaining is not None:
        if binding.quota_remaining is None:
            return RejectionReason(binding.binding_id, "unknown_capacity", "Quota remaining is unknown")
        if binding.quota_remaining < req.min_quota_remaining:
            return RejectionReason(
                binding.binding_id,
                "insufficient_quota",
                f"Quota {binding.quota_remaining:.2f} < required {req.min_quota_remaining:.2f}",
            )

    hw_err = _hardware_satisfies(binding.hardware_capacity, req.hardware)
    if hw_err is not None:
        return RejectionReason(binding.binding_id, hw_err, f"Hardware check failed: {hw_err}")

    missing_tools = [t for t in req.required_tools if t not in binding.available_tools]
    if missing_tools:
        return RejectionReason(
            binding.binding_id,
            "missing_tools",
            f"Missing required tools: {', '.join(missing_tools)}",
        )

    if req.required_context_tokens > 0:
        if binding.max_context_tokens is None:
            return RejectionReason(binding.binding_id, "unknown_capacity", "Context window size is unknown")
        if binding.max_context_tokens < req.required_context_tokens:
            return RejectionReason(
                binding.binding_id,
                "insufficient_context",
                f"Context {binding.max_context_tokens} < required {req.required_context_tokens}",
            )

    missing_perms = [p for p in req.required_permissions if p not in binding.granted_permissions]
    if missing_perms:
        return RejectionReason(
            binding.binding_id,
            "missing_permissions",
            f"Missing permissions: {', '.join(missing_perms)}",
        )

    if req.min_historical_reliability > 0.0:
        if binding.historical_reliability is None:
            if not allow_unknown_metrics:
                return RejectionReason(
                    binding.binding_id,
                    "unknown_capacity",
                    "Historical reliability is unknown",
                )
        elif binding.historical_reliability < req.min_historical_reliability:
            return RejectionReason(
                binding.binding_id,
                "low_reliability",
                f"Reliability {binding.historical_reliability:.2f} < min {req.min_historical_reliability:.2f}",
            )

    return None


def score_eligible_binding(req: TaskRequirement, binding: CapabilityBinding) -> float:
    """Compute a deterministic consultative score (higher is better)."""
    quality = binding.quality_score if binding.quality_score is not None else 0.5
    reliability = binding.historical_reliability if binding.historical_reliability is not None else 0.5
    quota = binding.quota_remaining if binding.quota_remaining is not None else 0.5

    # Normalize cost penalty (deterministic/free resources get 1.0 cost efficiency)
    cost = binding.estimated_cost_usd or 0.0
    cost_eff = 1.0 / (1.0 + max(0.0, cost) * 10.0)

    # Normalize latency efficiency (0ms => 1.0, 10_000ms => 0.5)
    lat = binding.estimated_latency_ms if binding.estimated_latency_ms is not None else 2000
    lat_eff = 1.0 / (1.0 + max(0, lat) / 10000.0)

    # High-risk or high-complexity tasks weight quality & reliability higher;
    # economic (E) or deterministic (D) tasks weight cost & latency efficiency higher.
    if req.required_capability in (LogicalCapability.E, LogicalCapability.D):
        w_q, w_r, w_c, w_l, w_qt = 0.25, 0.25, 0.30, 0.15, 0.05
    else:
        w_q, w_r, w_c, w_l, w_qt = 0.35, 0.30, 0.15, 0.10, 0.10

    score = w_q * quality + w_r * reliability + w_c * cost_eff + w_l * lat_eff + w_qt * quota
    return round(score, 6)


def select_consultative(
    req: TaskRequirement,
    bindings: Sequence[CapabilityBinding],
    *,
    allow_unknown_metrics: bool = False,
) -> ConsultativeSelection:
    """Deterministically rank eligible bindings without executing or mutating anything."""
    ranked: List[CandidateScore] = []
    rejected: List[RejectionReason] = []

    for binding in bindings:
        reason = evaluate_binding_eligibility(
            req,
            binding,
            allow_unknown_metrics=allow_unknown_metrics,
        )
        if reason is not None:
            rejected.append(reason)
            continue
        ranked.append(
            CandidateScore(
                binding_id=binding.binding_id,
                executor_id=binding.executor_id,
                logical_capability=binding.logical_capability,
                score=score_eligible_binding(req, binding),
                estimated_cost_usd=binding.estimated_cost_usd,
                estimated_latency_ms=binding.estimated_latency_ms,
                quality_score=binding.quality_score,
                historical_reliability=binding.historical_reliability,
            )
        )

    ranked.sort(key=lambda item: (-item.score, item.binding_id))
    return ConsultativeSelection(
        task_id=req.task_id,
        required_capability=req.required_capability,
        selected=ranked[0] if ranked else None,
        ranked_candidates=tuple(ranked),
        rejected=tuple(rejected),
        advisory_only=True,
    )


def _physical_ram_mb() -> Optional[int]:
    try:
        if os.name == "nt":
            import ctypes

            kib = ctypes.c_ulonglong()
            if ctypes.windll.kernel32.GetPhysicallyInstalledSystemMemory(ctypes.byref(kib)):
                return kib.value // 1024 or None
        elif sys.platform == "darwin":
            raw = subprocess.check_output(["/usr/sbin/sysctl", "-n", "hw.memsize"], timeout=2)
            return int(raw) // (1024 * 1024) or None
        else:
            pages = os.sysconf("SC_PHYS_PAGES")
            page_size = os.sysconf("SC_PAGE_SIZE")
            if pages > 0 and page_size > 0:
                return pages * page_size // (1024 * 1024) or None
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return None


def probe_local_hardware() -> HardwareProfile:
    """Read local CPU count, installed RAM and maximum VRAM on a single NVIDIA GPU."""
    vram_mb: Optional[int] = None
    nvidia_smi = shutil.which("nvidia-smi")
    if nvidia_smi:
        try:
            out = subprocess.check_output(
                [nvidia_smi, "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
                text=True,
                timeout=3,
                stderr=subprocess.DEVNULL,
            )
            values = [int(line.strip()) for line in out.splitlines() if line.strip().isdecimal()]
            vram_mb = max(values, default=0) or None
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    return HardwareProfile(cpu_cores=os.cpu_count(), ram_mb=_physical_ram_mb(), vram_mb=vram_mb)


def simulate_routing(
    requirements: Sequence[TaskRequirement],
    bindings: Sequence[CapabilityBinding],
    *,
    allow_unknown_metrics: bool = False,
) -> Dict[str, Any]:
    """Run an offline deterministic routing simulation across multiple task requirements."""
    decisions = [
        select_consultative(req, bindings, allow_unknown_metrics=allow_unknown_metrics)
        for req in requirements
    ]
    return {
        "advisory_only": True,
        "total_tasks": len(decisions),
        "selected_count": sum(1 for d in decisions if d.selected is not None),
        "unassigned_count": sum(1 for d in decisions if d.selected is None),
        "decisions": decisions,
    }
