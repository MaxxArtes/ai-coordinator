"""Consultative resource telemetry grouped by activity and execution stage.

Samples cover disjoint monotonic intervals in one run. Time states come from
instrumentation at the activity boundary. A provider wait cannot be inferred
from low CPU. CPU is a percentage of the whole host; memory is bytes of
working set. Each report carries the coverage of every measured dimension.

Advisory only: no admission path imports this module, and nothing here grants
or refuses a lease. Budget ceilings come from the Governor's own reserves
(min_free_cpu_pct, min_free_ram_pct; see GovernorReserves), never from literals.
"""
from __future__ import annotations

from collections import defaultdict
from contextlib import contextmanager
from dataclasses import asdict, dataclass, fields
from enum import Enum
from math import ceil, isfinite
import os
from pathlib import Path
import sys
import time
from typing import Iterable


class ActivityState(str, Enum):
    PRODUCTIVE = "productive"
    IDLE = "idle"
    PROVIDER_WAIT = "provider_wait"
    RESOURCE_WAIT = "resource_wait"
    QUOTA_WAIT = "quota_wait"
    STARTUP = "startup"
    SHUTDOWN = "shutdown"
    TRANSITION = "transition"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Usage:
    cpu_host_pct: float | None = None
    ram_bytes: int | None = None
    gpu_pct: float | None = None
    vram_bytes: int | None = None
    disk_read_bytes_s: float | None = None
    disk_write_bytes_s: float | None = None
    network_rx_bytes_s: float | None = None
    network_tx_bytes_s: float | None = None
    descendants: int | None = None

    @classmethod
    def from_tree_snapshot(cls, snapshot, *, root_identity: tuple[int, int], now_ms: int):
        """Use the existing collector wire format; require a fresh, identified tree.

        The sum of working sets may count shared pages more than once. System-wide
        GPU/network/I/O cannot be attributed to this activity.
        """
        age = now_ms - snapshot["sampled_at_unix_ms"]
        if snapshot["data_origin"] != "live_os" or snapshot["stale"] or not 0 <= age <= snapshot["ttl_ms"]:
            raise ValueError("fresh OS process telemetry required")
        nodes = snapshot["nodes"]
        root_pid, created = root_identity
        by_pid = {node["pid"]: node for node in nodes}
        if (not isinstance(created, int) or created <= 0 or len(nodes) != snapshot["process_count"]
                or len(by_pid) != len(nodes) or by_pid.get(root_pid, {}).get("create_time_ns") != created):
            raise ValueError("incomplete or different process tree")
        children = defaultdict(list)
        for node in nodes:
            parent = by_pid.get(node["ppid"])
            if (parent and node["create_time_ns"] is not None and parent["create_time_ns"] is not None
                    and node["create_time_ns"] >= parent["create_time_ns"]):
                children[parent["pid"]].append(node["pid"])
        stack, seen = [root_pid], set()
        while stack:
            pid = stack.pop()
            if pid not in seen:
                seen.add(pid)
                stack.extend(children[pid])
        members = [by_pid[pid] for pid in seen]

        def total(metric, provenance):
            if all(node.get(provenance) == "measured" and node.get(metric) is not None for node in members):
                return sum(node[metric] for node in members)
            return None

        cpu = total("cpu_usage_percent", "cpu_provenance")
        return cls(cpu_host_pct=min(100, cpu) if cpu is not None else None,
                   ram_bytes=total("working_set_ram_bytes", "ram_provenance"), descendants=len(seen) - 1)

    def __post_init__(self):
        for field in fields(self):
            value = getattr(self, field.name)
            if value is None:
                continue
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) or value < 0:
                raise ValueError(f"invalid measurement: {field.name}")
            if field.name.endswith("_pct") and value > 100:
                raise ValueError(f"percentage above 100: {field.name}")
            if field.name in ("ram_bytes", "vram_bytes", "descendants") and not isinstance(value, int):
                raise ValueError(f"integer required: {field.name}")


@dataclass(frozen=True)
class Interval:
    run: str
    activity: str
    stage: str
    start_s: float
    end_s: float
    state: ActivityState
    scope: str
    usage: Usage
    quality: float | None = None

    def __post_init__(self):
        if any(not isinstance(key, str) or not key.strip() for key in (self.run, self.activity, self.stage)):
            raise ValueError("run, activity and stage are required")
        if self.scope not in {"process", "tree"} or not isinstance(self.state, ActivityState):
            raise ValueError("invalid attribution scope or state")
        if not all(isinstance(t, (float, int)) and not isinstance(t, bool) and isfinite(t)
                   for t in (self.start_s, self.end_s)) or self.start_s < 0 or self.end_s <= self.start_s:
            raise ValueError("interval must have positive duration")
        if self.quality is not None and (isinstance(self.quality, bool) or
                not isinstance(self.quality, (int, float)) or not 0 <= self.quality <= 1):
            raise ValueError("quality requires a validated score between 0 and 1")

    @classmethod
    def from_dict(cls, data):
        return cls(**{**data, "state": ActivityState(data["state"]), "usage": Usage(**data["usage"])})


def _working_set_bytes():
    if sys.platform.startswith("linux"):
        try:
            pages = int(Path("/proc/self/statm").read_text().split()[1])
            return pages * os.sysconf("SC_PAGE_SIZE")
        except (OSError, ValueError, IndexError):
            return None
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD)] + [
                (name, ctypes.c_size_t) for name in (
                    "peak_working_set", "working_set", "peak_paged_pool", "paged_pool",
                    "peak_nonpaged_pool", "nonpaged_pool", "pagefile", "peak_pagefile",
                )
            ]

        counters = Counters()
        size = ctypes.sizeof(counters)
        counters.cb = size
        query = ctypes.WinDLL("psapi.dll", winmode=0x800).GetProcessMemoryInfo
        query.argtypes = (wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD)
        if query(wintypes.HANDLE(-1), ctypes.byref(counters), size):
            return counters.working_set
    return None


def _disk_bytes():
    """Linux storage-layer bytes, distinct from logical reads and network traffic."""
    try:
        values = dict(line.split(": ", 1) for line in Path("/proc/self/io").read_text().splitlines())
        return int(values["read_bytes"]), int(values["write_bytes"])
    except (KeyError, OSError, ValueError):
        return None


@contextmanager
def observe_process(intervals: list[Interval], *, run: str, activity: str, stage: str, state: ActivityState):
    """Instrument a completed boundary without a polling thread or host-wide metrics."""
    before = _disk_bytes() if sys.platform.startswith("linux") else None
    start_cpu = time.process_time()
    start = time.monotonic()
    yield
    end_cpu = time.process_time()
    end = time.monotonic()
    cores = os.cpu_count()
    if end <= start:
        return
    cpu = None if not cores else min(100.0, 100 * (end_cpu - start_cpu) / ((end - start) * cores))
    after = _disk_bytes() if before else None
    rates = [(b - a) / (end - start) if b >= a else None for a, b in zip(before, after)] if after else [None, None]
    intervals.append(Interval(run, activity, stage, start, end, state, "process",
                              Usage(cpu_host_pct=cpu, ram_bytes=_working_set_bytes(),
                                    disk_read_bytes_s=rates[0], disk_write_bytes_s=rates[1])))


def _summary(group):
    elapsed = sum(row.end_s - row.start_s for row in group)
    states = defaultdict(float)
    scores = []
    metrics = {}
    for row in group:
        states[row.state.value] += row.end_s - row.start_s
        if row.quality is not None:
            scores.append(row.quality)
    for field in fields(Usage):
        observations = [(getattr(row.usage, field.name), row.end_s - row.start_s) for row in group
                        if getattr(row.usage, field.name) is not None]
        measured = sum(duration for _, duration in observations)
        metrics[field.name] = {
            "mean": sum(value * duration for value, duration in observations) / measured if measured else None,
            "peak": max((value for value, _ in observations), default=None),
            "coverage": measured / elapsed,
        }
    return {
        "activity": group[0].activity, "stage": group[0].stage, "scope": group[0].scope,
        "runs": len({row.run for row in group}), "intervals": len(group), "observed_s": elapsed,
        "state_seconds": dict(states), "metrics": metrics, "quality_samples": len(scores),
        "mean_quality": sum(scores) / len(scores) if scores else None,
    }


def fingerprints(intervals: Iterable[Interval]):
    """Return weighted profiles. Reject duplicate/overlapping intervals for each emitting run."""
    groups = defaultdict(list)
    last_end = {}
    for row in sorted(intervals, key=lambda x: (x.run, x.start_s)):
        if row.start_s < last_end.get(row.run, 0):
            raise ValueError(f"overlapping observations for run {row.run}")
        last_end[row.run] = row.end_s
        groups[row.activity, row.stage, row.scope].append(row)
    return [_summary(groups[key]) for key in sorted(groups)]


def _fit(profiles, budgets):
    """Compare aggregate sampled peaks for any positive number of proposed stages."""
    unknown, exceeded = [], []
    for name, limit in budgets.items():
        readings = [profile["metrics"][name] for profile in profiles]
        if any(reading["coverage"] < 1 - 1e-12 or reading["peak"] is None for reading in readings):
            unknown.append(name)
        elif sum(reading["peak"] for reading in readings) > limit:
            exceeded.append(name)
    return {"advisory_only": True, "fits_sampled_budgets": not (unknown or exceeded),
            "unknown": unknown, "exceeded": exceeded}


def _is_number(value) -> bool:
    return not isinstance(value, bool) and isinstance(value, (int, float)) and isfinite(value)


@dataclass(frozen=True)
class GovernorReserves:
    """The share of the host the Governor keeps free, as ceilings for fingerprint budgets.

    cpu_ceiling_pct = 100 - min_free_cpu_pct. ram_ceiling_bytes = total RAM minus
    the reserve, rounded the way the Governor rounds its own RAM floor; it is None
    (unknown, not 0) when total RAM is not known, and then RAM budgets are not
    capped. Reading only: building one never opens the Governor database.
    """

    min_free_cpu_pct: float
    min_free_ram_pct: float
    ram_total_bytes: int | None = None
    source: str = "GovernorConfig.defaults"

    def __post_init__(self):
        for name in ("min_free_cpu_pct", "min_free_ram_pct"):
            value = getattr(self, name)
            if not _is_number(value) or not 0 <= value <= 100:
                raise ValueError(f"{name} invalido para o fingerprint: {value!r}")
        total = self.ram_total_bytes
        if total is not None and (isinstance(total, bool) or not isinstance(total, int) or total <= 0):
            raise ValueError(f"ram_total_bytes invalido para o fingerprint: {total!r}")

    @property
    def cpu_ceiling_pct(self) -> float:
        return 100.0 - float(self.min_free_cpu_pct)

    @property
    def ram_ceiling_bytes(self) -> int | None:
        if self.ram_total_bytes is None:
            return None
        return self.ram_total_bytes - ceil(self.ram_total_bytes * self.min_free_ram_pct / 100)

    def to_dict(self) -> dict:
        return {**asdict(self), "cpu_ceiling_pct": self.cpu_ceiling_pct, "ram_ceiling_bytes": self.ram_ceiling_bytes}

    @classmethod
    def defaults(cls) -> "GovernorReserves":
        """The Governor's documented default reserves (GovernorConfig), total RAM unknown."""
        from .governor import GovernorConfig

        cfg = GovernorConfig()
        return cls(cfg.min_free_cpu_pct, cfg.min_free_ram_pct, None, "GovernorConfig.defaults")

    @classmethod
    def from_config(cls, config, ram_total_mb: int | None = None) -> "GovernorReserves":
        """From a GovernorConfig (or anything with min_free_cpu_pct/min_free_ram_pct)."""
        total = int(ram_total_mb) * 2**20 if _is_number(ram_total_mb) and ram_total_mb > 0 else None
        return cls(float(config.min_free_cpu_pct), float(config.min_free_ram_pct), total, "GovernorConfig")

    @classmethod
    def from_status(cls, status: dict) -> "GovernorReserves":
        """From a ResourceGovernor.status() dict, e.g. saved `governor status` output.

        Total RAM counts only when ram_total_mb > 0 and its provenance is not
        unknown (a status without RAM labels, from an older runtime, is unknown).
        """
        reserves = status["reserves"]
        system = status.get("system") or {}
        total_mb = system.get("ram_total_mb")
        known = _is_number(total_mb) and total_mb > 0 and _status_provenance(system, "ram") != "unknown"
        total = int(total_mb) * 2**20 if known else None
        return cls(float(reserves["min_free_cpu_pct"]), float(reserves["min_free_ram_pct"]), total, "governor_status")


def _status_provenance(system: dict, dimension: str) -> str:
    """{dimension}_provenance of a status()["system"] dict, else derived from its source label."""
    label = system.get(f"{dimension}_provenance")
    if label is None:
        from .governor import provenance_of

        label = provenance_of(system.get(f"{dimension}_source"))
    return label


def remaining_budgets_from_status(status: dict) -> dict:
    """CPU and RAM left above the Governor's reserves, from a status() dict.

    cpu_host_pct = cpu_free_pct - min_free_cpu_pct; ram_bytes = the Governor's own
    uncommitted RAM (available minus reserve minus forward reservations). A
    dimension whose provenance is unknown is left out, never set to 0, so budget
    validation refuses it instead of planning against a guess.
    """
    reserves = status["reserves"]
    system = status.get("system") or {}
    budgets: dict = {}
    cpu_free = system.get("cpu_free_pct")
    if _is_number(cpu_free) and _status_provenance(system, "cpu") != "unknown":
        budgets["cpu_host_pct"] = max(0.0, float(cpu_free) - float(reserves["min_free_cpu_pct"]))
    uncommitted = reserves.get("uncommitted_ram_mib")
    if _is_number(uncommitted) and _status_provenance(system, "ram") != "unknown":
        budgets["ram_bytes"] = max(0, int(uncommitted)) * 2**20
    return budgets


def _validate_budgets(budgets, reserves: GovernorReserves | None = None):
    reserves = reserves or GovernorReserves.defaults()
    valid = {field.name for field in fields(Usage)}
    if not isinstance(budgets, dict) or not {"cpu_host_pct", "ram_bytes"} <= budgets.keys() <= valid:
        raise ValueError("known CPU and RAM budgets are required")
    for name, limit in budgets.items():
        if not _is_number(limit) or limit < 0:
            raise ValueError(f"invalid budget for {name}")
    if budgets["cpu_host_pct"] > reserves.cpu_ceiling_pct:
        raise ValueError(
            f"orcamento de CPU {budgets['cpu_host_pct']}% invade a reserva do governor: preserve ao menos "
            f"{reserves.min_free_cpu_pct}% do host (teto {reserves.cpu_ceiling_pct}%, fonte {reserves.source})"
        )
    ram_ceiling = reserves.ram_ceiling_bytes
    if ram_ceiling is not None and budgets["ram_bytes"] > ram_ceiling:
        raise ValueError(
            f"orcamento de RAM {budgets['ram_bytes']} bytes invade a reserva do governor: preserve ao menos "
            f"{reserves.min_free_ram_pct}% da RAM (teto {ram_ceiling} bytes, fonte {reserves.source})"
        )


def assess_overlap(profiles, budgets: dict[str, float], reserves: GovernorReserves | None = None):
    """Compare sampled peaks against caller-provided remaining budgets, after reserves.

    Budgets above the Governor's reserve ceilings (reserves, default: the
    GovernorConfig defaults) are refused. An opportunity is a simulation only.
    Dependencies, identity, quotas, authorization and live Governor admission
    still apply when an execution is proposed.
    """
    profiles = list(profiles)
    _validate_budgets(budgets, reserves)
    if len(profiles) < 2:
        raise ValueError("overlap requires at least two profiles")
    return _fit(profiles, budgets)


def ready_wave(plan, profiles, budgets, slots, reserves: GovernorReserves | None = None):
    """Simulate a wave of independent DAG stages under residual budgets and backpressure."""
    from .dag import DagError, PlanRevision, get_ready_nodes

    _validate_budgets(budgets, reserves)
    if type(slots) is not int or slots < 0:
        raise ValueError("remaining slots must be a nonnegative integer")
    if not isinstance(plan.get("nodes"), dict):
        raise ValueError("expected revision nodes keyed by unique id")
    revision = PlanRevision.from_dict(plan)
    try:
        order = revision.validate()
    except DagError as exc:
        raise ValueError(str(exc)) from exc
    if revision.status != "active" or any(k != n.node_id for k, n in revision.nodes.items()):
        raise ValueError("expected an active revision with consistent node identities")
    by_key = {(p["activity"], p["stage"], p["scope"]): p for p in profiles}
    observed = {}
    for node_id, node in revision.nodes.items():
        # Each node identifies its activity, stage and attribution scope explicitly.
        key = tuple(node.metadata.get(name) for name in ("activity", "stage", "scope"))
        observed[node_id] = by_key.get(key)
    successors = defaultdict(list)
    for edge in revision.edges:
        successors[edge.from_node].append(edge.to_node)
    # The score is a lower bound where history is missing, not a wall-clock ETA.
    path_s = {}
    for node_id in reversed(order):
        profile = observed[node_id]
        own_s = profile["observed_s"] / profile["runs"] if profile else 0
        path_s[node_id] = own_s + max((path_s[n] for n in successors[node_id]), default=0)
    chosen, deferred = [], {}
    candidates = get_ready_nodes(revision.nodes, revision.edges)
    for node_id in sorted(candidates, key=lambda n: (-path_s[n], n)):
        profile = observed[node_id]
        if not profile:
            deferred[node_id] = "unknown_profile"
        elif len(chosen) >= slots:
            deferred[node_id] = "backpressure"
        else:
            fit = _fit([observed[n] for n in chosen] + [profile], budgets)
            if fit["fits_sampled_budgets"]:
                chosen.append(node_id)
            else:
                deferred[node_id] = fit
    return {"advisory_only": True, "revision": revision.revision, "proposed": chosen,
            "deferred": deferred, "observed_path_seconds": path_s}


def read_report(path, governor_status: dict | None = None):
    """Summarize a JSON file of intervals, offline.

    governor_status (a saved ResourceGovernor.status() dict) supplies the reserve
    ceilings and, when the file has a plan but no remaining_budgets, the budgets
    left above the reserves. Without it the GovernorConfig default reserves
    apply. Files written before these options load unchanged.
    """
    import json

    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    reserves = GovernorReserves.from_status(governor_status) if governor_status else GovernorReserves.defaults()
    profiles = fingerprints(Interval.from_dict(row) for row in data["intervals"])
    result = {"schema_version": 1, "advisory_only": True, "profiles": profiles, "reserves": reserves.to_dict()}
    if "overlap_budgets" in data:
        result["overlap"] = assess_overlap(profiles, data["overlap_budgets"], reserves)
    if "plan" in data:
        if "remaining_budgets" in data or not governor_status:
            budgets, budget_source = data["remaining_budgets"], "report_file"
        else:
            budgets, budget_source = remaining_budgets_from_status(governor_status), "governor_status"
        result["wave"] = ready_wave(data["plan"], profiles, budgets, data["remaining_slots"], reserves)
        result["wave"]["budget_source"] = budget_source
    return result
