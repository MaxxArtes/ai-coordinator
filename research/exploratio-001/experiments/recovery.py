"""Deterministic study of recovery for coalesced, read-only operations."""
from dataclasses import dataclass, replace
import json
import random


@dataclass(frozen=True, slots=True)
class Key:
    project: str
    scope: str
    snapshot: str
    query: tuple[int, int]


@dataclass(frozen=True, slots=True)
class Waiter:
    expires: int
    active: bool = True


FAULTS = ("none", "cancel_executor", "executor_exit", "lost_ack", "partial",
          "expired_owner", "expired_waiter", "new_version", "near_query",
          "other_project", "other_scope", "cancel_waiter", "unknown_after_start",
          "no_authorized_successor")
POLICIES = ("abandon", "redispatch", "reconcile")


def study(seed, fault, policy):
    rng = random.Random(seed)
    root = Key("p1", "reviewer", "v1", (1, 12))
    other = root
    if fault == "new_version":
        other = replace(root, snapshot="v2")
    if fault == "near_query":
        other = replace(root, query=(1, 13))
    if fault == "other_project":
        other = replace(root, project="p2")
    if fault == "other_scope":
        other = replace(root, scope="observer")
    count = rng.randint(2, 8)
    groups = {root: [Waiter(0 if fault == "expired_waiter" and i == 0 else 30,
                            not (fault == "cancel_waiter" and i == 0))
                     for i in range(count)]}
    if other != root:
        groups[other] = [Waiter(30)]
    starts = receipts = completed = stale = expired = cancelled = 0
    retained_unknown = recovered = work = denied_transfers = 0
    for key, waiters in groups.items():
        active_fault = fault if key == root else "none"
        duration = rng.randint(2, 7)
        starts += 1
        decision_at = duration
        work += duration
        result_available = active_fault not in ("cancel_executor", "executor_exit", "partial",
                                                 "expired_owner", "unknown_after_start",
                                                 "no_authorized_successor")
        acknowledged = result_available and active_fault != "lost_ack"
        receipts += int(result_available)
        if not acknowledged and active_fault == "no_authorized_successor":
            denied_transfers += int(policy != "abandon")
        elif not acknowledged and policy == "reconcile":
            if result_available:
                acknowledged = True
                recovered += 1
                decision_at += 1
                work += 1
            elif active_fault == "unknown_after_start":
                retained_unknown += 1
            else:
                # This fixture's supervisor confirms that the old executor ended.
                starts += 1
                receipts += 1
                recovered += 1
                work += duration + 1
                decision_at += duration + 1
                acknowledged = True
        elif not acknowledged and policy == "redispatch":
            # Only applies to idempotent reads in this control.
            starts += 1
            receipts += 1
            work += duration
            decision_at += duration
            stale += int(active_fault == "unknown_after_start")
            acknowledged = True
        for waiter in waiters:
            if not waiter.active:
                cancelled += 1
            elif waiter.expires <= decision_at:
                expired += 1
            elif acknowledged:
                completed += 1
    return {"seed": seed, "fault": fault, "policy": policy, "starts": starts,
            "receipts": receipts, "delivered": completed, "expired": expired,
            "cancelled": cancelled, "unverified_redispatch": stale,
            "unknown_retained": retained_unknown, "recovered_groups": recovered,
            "denied_transfers": denied_transfers,
            "work_virtual": work, "requested": sum(map(len, groups.values())),
            "groups": len(groups)}


def run():
    return [study(seed, fault, policy) for seed in range(44300, 44332)
            for fault in FAULTS for policy in POLICIES]


if __name__ == "__main__":
    print(json.dumps(run(), separators=(",", ":")))

