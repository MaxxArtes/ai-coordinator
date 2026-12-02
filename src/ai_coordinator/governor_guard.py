"""Authorization of governor configuration changes (widening guard).

Operator criterion: limits must never be widened by a caller that is itself
governed. A worker, or an AI client running inside a governed Job, could
otherwise raise its own process budget or concurrency, or lower the reserves
that protect the machine.

Every update is classified against the current configuration. Tightening is
always allowed. Widening is refused when the caller declares the worker role or
descends from a process attached to an active lease of the same governor DB,
and also when that ancestry cannot be determined (fail closed). On Windows it is
also refused when another member of the caller's immediate Job Object is, or
descends from, such a lease process: an orphan of an exited intermediate
(``cmd /c start``, ``Start-Process``) has a broken parent chain but still runs
inside the governed Job next to the client.

Scope and limits (defence in depth, not an authorization boundary):

- It stops accidental or naive widening from inside governed sessions. A
  same-user process that wants to evade it can: the role is an environment
  variable the process controls, and Windows lets it create processes outside
  both the parent chain and the Job (WMI Win32_Process.Create, the Task
  Scheduler, handing a command to explorer.exe, CreateProcess with
  PROC_THREAD_ATTRIBUTE_PARENT_PROCESS). Making widening truly operator-only
  needs a credential governed processes cannot reach; that is an operator
  decision, not something process ancestry can provide.
- POSIX has no Job objects: an orphan is reparented to init or a subreaper, so
  a double fork (``(setsid cmd &)``) leaves the governed tree even while the
  worker is alive. Only the role check and live ancestors catch it there.
- Nested Jobs: only the caller's immediate Job is inspected. A client that puts
  its own children in an inner Job hides the governed Job one level up.
- Fail closed works both ways: a caller whose immediate Job also holds a
  governed process (for example an IDE terminal Job that hosts a ``launch``
  session) is refused even if it is the operator.
- Only this runtime's update_config enforces the guard. Older runtimes that
  open the same machine-shared governor DB, or direct SQL on
  resource_governor_config, still write it unguarded until they are retired.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import os
import sqlite3
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence

from . import process_ancestry
from .process import match_process_creation_time
from .process_ancestry import ProcessAncestry

WIDENING = "widening"
TIGHTENING = "tightening"
UNCHANGED = "unchanged"
NEUTRAL = "neutral"  # not a protective limit (e.g. lease_ttl_seconds)

# A larger value grants more capacity.
HIGHER_IS_WIDER = frozenset({
    "max_global_concurrent",
    "max_delegation_depth",
    "max_delegations_per_window",
    "worker_max_subprocesses",
    "coordinator_max_subprocesses",
    "worker_cpu_cap_pct",  # None means uncapped, the widest value
})
# A smaller value removes protection (reserves, rate window, hysteresis).
LOWER_IS_WIDER = frozenset({
    "min_free_cpu_pct",
    "min_free_ram_pct",
    "rate_window_seconds",
    "hysteresis_margin_pct",
})
# Process budgets where 0 or less means "no cap": the Job (and RLIMIT_NPROC on
# POSIX) only gets a process limit when the budget is > 0, so such a value is the
# widest one, never a tightening. update_config rejects it; a stored one can
# still come from an older runtime sharing the DB.
UNCAPPED_AT_OR_BELOW_ZERO = frozenset({
    "worker_max_subprocesses",
})

REFUSAL_PREFIX = "ampliacao_recusada:"


class GovernorWideningRefused(PermissionError):
    """A configuration update that widens limits was refused; nothing was applied."""

    def __init__(self, keys: Sequence[str], reason: str):
        self.keys = tuple(keys)
        self.reason = reason
        super().__init__(
            f"{REFUSAL_PREFIX} {', '.join(self.keys)}; {reason}. "
            "Apenas o operador, fora de sessoes governadas, pode ampliar limites do governor; "
            "reducoes continuam permitidas."
        )


def _number(value: Any) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(number) else number


def classify_update(key: str, current: Any, new: Any) -> str:
    """Classify one key; a value that cannot be compared counts as widening."""
    if key not in HIGHER_IS_WIDER and key not in LOWER_IS_WIDER:
        return NEUTRAL
    if key == "worker_cpu_cap_pct" and (current is None or new is None):
        if current is None:
            return UNCHANGED if new is None else TIGHTENING
        return WIDENING  # capped -> uncapped
    cur, nxt = _number(current), _number(new)
    if cur is None or nxt is None:
        return WIDENING
    if key in UNCAPPED_AT_OR_BELOW_ZERO and (cur <= 0 or nxt <= 0):
        if cur <= 0 and nxt <= 0:
            return UNCHANGED  # uncapped either way
        return WIDENING if nxt <= 0 else TIGHTENING  # capped -> uncapped widens
    if nxt == cur:
        return UNCHANGED
    wider = nxt > cur if key in HIGHER_IS_WIDER else nxt < cur
    return WIDENING if wider else TIGHTENING


def classify_config_update(current: Any, updates: Mapping[str, Any]) -> Dict[str, str]:
    """Classify every key of ``updates`` against a GovernorConfig-like ``current``."""
    return {key: classify_update(key, getattr(current, key, None), value) for key, value in updates.items()}


def widening_keys(current: Any, updates: Mapping[str, Any]) -> List[str]:
    return [key for key, verdict in classify_config_update(current, updates).items() if verdict == WIDENING]


@dataclass(frozen=True)
class LeaseProcess:
    lease_id: str
    role: str  # "owner" | "worker"
    pid: int
    create_time_ns: Optional[int]  # None: not recorded or not verifiable


def _verifiable(value: Any) -> Optional[int]:
    if value is None:
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def active_lease_processes(db: sqlite3.Connection) -> List[LeaseProcess]:
    rows = db.execute(
        "SELECT lease_id, owner_pid, owner_create_time, worker_pid, worker_create_time "
        "FROM resource_governor_leases WHERE status='active'"
    ).fetchall()
    found: List[LeaseProcess] = []
    for lease_id, owner_pid, owner_ct, worker_pid, worker_ct in rows:
        if owner_pid is not None:
            found.append(LeaseProcess(str(lease_id), "owner", int(owner_pid), _verifiable(owner_ct)))
        if worker_pid is not None:
            found.append(LeaseProcess(str(lease_id), "worker", int(worker_pid), _verifiable(worker_ct)))
    return found


def _comparable_ns(value: int) -> int:
    """Bring legacy creation-time formats to the unit the ancestry walk reports."""
    if os.name == "nt" and 116444736000000000 <= value <= 200000000000000000:
        return (value - 116444736000000000) * 100  # raw FILETIME (v0.4.0)
    if os.name != "nt" and value < 100_000_000_000:
        clk_tck = 100
        try:
            clk_tck = int(os.sysconf("SC_CLK_TCK")) or 100
        except (AttributeError, ValueError, OSError):
            pass
        return value * (1_000_000_000 // clk_tck)  # raw jiffies (v0.4.0)
    return value


def find_lease_ancestor(
    ancestry: ProcessAncestry,
    leases: Iterable[LeaseProcess],
    *,
    subject: str = "o processo chamador",
) -> Optional[str]:
    """Return why the walked process counts as governed, or None.

    A lease process matches only on PID and creation time. A PID match whose
    creation time cannot be verified on either side is indeterminate and is
    reported too, so the caller fails closed. ``subject`` names the walked
    process in the returned reason.
    """
    by_pid: Dict[int, List[LeaseProcess]] = {}
    for lease in leases:
        by_pid.setdefault(lease.pid, []).append(lease)
    for index, member in enumerate(ancestry.chain):
        for lease in by_pid.get(member.pid, ()):
            if member.create_time_ns is None:
                return (f"ancestralidade indeterminada: o ancestral pid {member.pid} nao informa o horario de "
                        f"criacao e o pid coincide com o {lease.role} do lease ativo {lease.lease_id}")
            if lease.create_time_ns is None:
                return (f"ancestralidade indeterminada: o lease ativo {lease.lease_id} registra o {lease.role} "
                        f"pid {lease.pid} sem horario de criacao verificavel")
            if match_process_creation_time(member.create_time_ns, lease.create_time_ns):
                relation = "e o" if index == 0 else f"descende ({index} nivel(is)) do"
                return f"{subject} {relation} {lease.role} pid {lease.pid} do lease ativo {lease.lease_id}"
            # Same PID, different creation time: a reused PID, not this lease's process.
    dead = ancestry.dangling_parent_pid
    if dead is not None:
        child_ct = ancestry.dangling_child_create_time_ns
        for lease in by_pid.get(dead, ()):
            if lease.create_time_ns is None or child_ct is None or _comparable_ns(lease.create_time_ns) <= child_ct:
                return (f"ancestralidade indeterminada: o processo pai pid {dead} ja encerrou e coincide com o "
                        f"{lease.role} do lease ativo {lease.lease_id}, criado antes do descendente")
            # The lease process is younger than our chain, so it cannot be the dead parent.
    return None


def enforce_widening_authority(db: sqlite3.Connection, keys: Sequence[str]) -> None:
    """Raise GovernorWideningRefused unless the caller may widen ``keys``.

    Only leases of ``db`` count, so an isolated test DB is never affected by a
    lease of the machine-shared governor (and vice versa).
    """
    if not keys:
        return
    if os.environ.get("AI_COORDINATOR_ROLE") == "worker":
        raise GovernorWideningRefused(keys, "processos com AI_COORDINATOR_ROLE=worker nao ampliam limites")
    leases = active_lease_processes(db)
    if not leases:
        return
    try:
        ancestry = process_ancestry.walk_process_ancestry()
    except Exception as exc:
        raise GovernorWideningRefused(
            keys,
            f"ancestralidade do processo nao determinada ({type(exc).__name__}: {exc}) "
            f"com {len({lease.lease_id for lease in leases})} lease(s) ativo(s); recusa por seguranca",
        ) from exc
    reason = find_lease_ancestor(ancestry, leases)
    if reason:
        raise GovernorWideningRefused(keys, reason)
    # A broken parent chain (exited intermediate) does not take the caller out
    # of the governed Job: check the other members of its immediate Job too.
    try:
        members = process_ancestry.walk_caller_job_members()
    except Exception as exc:
        raise GovernorWideningRefused(
            keys,
            f"membros do Job Object do processo chamador nao determinados ({type(exc).__name__}: {exc}) "
            "com lease(s) ativo(s); recusa por seguranca",
        ) from exc
    for member in members or ():
        pid = member.chain[0].pid
        reason = find_lease_ancestor(member, leases, subject=f"o processo pid {pid}")
        if reason:
            raise GovernorWideningRefused(keys, f"o Job Object do processo chamador contem um processo governado: {reason}")
