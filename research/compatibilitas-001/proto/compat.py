"""COMPATIBILITAS 001 - capability matrix, adapter contract and fail-closed coordinator (research prototype).

Nothing here calls a real agent. Evidence levels come only from files in alpha.2 (89f3b4f); anything the
repository does not show is UNKNOWN, and UNKNOWN is never used.
"""
import random
import re

UNKNOWN, DOCUMENTED, UNIT, CONFIRMED = 0, 1, 2, 3
LEVEL_NAME = {0: "desconhecido", 1: "documental", 2: "unitário", 3: "confirmado"}

CAPS = ("mcp_stdio", "cli_bridge", "executor_observation", "read_mediation", "hook_fail_closed",
        "cancel", "streaming", "structured_result", "state_query", "token_telemetry", "quota_telemetry",
        "os_sandbox")

# (level, tested versions, evidence) taken from alpha.2 documents; versions are the ones observed there.
MATRIX = {
    "claude_code": {
        "_versions": {"2.1.322"},
        "mcp_stdio": (CONFIRMED, "CLAUDE_CODE_ADAPTER.md, gate G02"),
        "cli_bridge": (CONFIRMED, "INTEGRATION_MATRIX.md, linha CLI"),
        "executor_observation": (CONFIRMED, "CLAUDE_CODE_ADAPTER.md, cadeia [claude]"),
        "read_mediation": (CONFIRMED, "PreToolUse deny em Read/Grep/Glob, 2/2 rodadas"),
        "hook_fail_closed": (CONFIRMED, "onFailure block bloqueia; sem ele a falha é aberta"),
        "token_telemetry": (UNIT, "provider-telemetry-matrix.md, fixtures sintéticas"),
        "quota_telemetry": (UNIT, "provider-telemetry-matrix.md, depende da statusline"),
        "os_sandbox": (UNKNOWN, "modo controlado indisponível no Windows nativo"),
    },
    "codex": {
        "_versions": {"0.175.0"},
        "mcp_stdio": (DOCUMENTED, "INTEGRATION_MATRIX.md: MCP stdio documentado, pendente"),
        "executor_observation": (DOCUMENTED, "KNOWN_LIMITATIONS.md: reconhece o processo, sem teste real"),
        "token_telemetry": (UNIT, "provider-telemetry-matrix.md, sessions/*.jsonl"),
        "quota_telemetry": (UNIT, "provider-telemetry-matrix.md, rate_limits podem vir nulos em exec"),
    },
    "opencode": {
        "_versions": {"2.5.1"},
        "mcp_stdio": (DOCUMENTED, "INTEGRATION_MATRIX.md: MCP e plugins documentados, pendente"),
        "executor_observation": (DOCUMENTED, "KNOWN_LIMITATIONS.md: reconhece o processo, sem teste real"),
        "token_telemetry": (UNIT, "provider-telemetry-matrix.md, opencode.db somente leitura"),
    },
    "agy": {
        "_versions": {"1.5.16"},
        "quota_telemetry": (UNIT, "provider-telemetry-matrix.md, cache do quota-guard"),
    },
}

# What each coordinator operation needs. Real use demands CONFIRMED.
REQUIRES = {
    "dispatch": ("mcp_stdio",),
    "mediated_read": ("mcp_stdio", "read_mediation", "hook_fail_closed", "executor_observation"),
    "cancel_native": ("cancel",),
    "stream": ("streaming",),
    "trust_result": ("structured_result",),
    "reconcile_query": ("state_query",),
}


def parse_version(v):
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", (v or "").strip())
    return tuple(int(x) for x in m.groups()) if m else None


def effective_level(agent, cap, version, quarantined=()):
    """Level usable now: version outside the tested set, parse failure or quarantine -> UNKNOWN."""
    row = MATRIX.get(agent)
    if row is None or cap in quarantined or parse_version(version) is None:
        return UNKNOWN
    if version.lstrip("v") not in row["_versions"]:
        return UNKNOWN
    return row.get(cap, (UNKNOWN, ""))[0]


def allowed(agent, op, version, need=CONFIRMED, quarantined=()):
    return all(effective_level(agent, c, version, quarantined) >= need for c in REQUIRES[op])


def plan(agent, version, need=CONFIRMED, quarantined=()):
    """Fail-closed execution plan for one task on one agent."""
    ok = lambda op: allowed(agent, op, version, need, quarantined)
    if not ok("dispatch"):
        return {"dispatch": False, "reason": "transporte não verificado para esta versão"}
    return {"dispatch": True,
            "reads": "mediated" if ok("mediated_read") else "refuse_sensitive",
            "cancel": "native_then_fence" if ok("cancel_native") else "fence_kill_reconcile",
            "output": "stream" if ok("stream") else "final_only",
            "result": "trusted" if ok("trust_result") else "human_review",
            "reconcile": "query" if ok("reconcile_query") else "uncertain_to_review"}


class FakeAdapter:
    """Simulated agent. Declares capabilities (possibly falsely) and misbehaves on a seeded schedule."""

    def __init__(self, agent, version, declared, seed, faults):
        self.agent, self.version, self.declared = agent, version, set(declared)
        self.r = random.Random(seed); self.f = faults

    def run(self, task_id, token, cancel_at=None):
        """Yield raw events (seq, kind, token, payload). May duplicate, drop, reorder, crash, ignore cancel."""
        evs, seq = [], 0
        steps = self.r.randint(2, 6)
        for i in range(steps):
            seq += 1
            kind = "effect" if i == steps - 2 else "progress"
            evs.append((seq, kind, token, f"{task_id}:{kind}:{i}"))
        seq += 1
        res_ok = self.r.random() >= self.f.get("garbled_result", 0)
        evs.append((seq, "result", token, f"{task_id}:result" if res_ok else "<<garbled>>"))
        if cancel_at is not None and self.r.random() < self.f.get("ignore_cancel", 0):
            pass  # keeps running: events after cancel still arrive, with the old token
        elif cancel_at is not None:
            evs = [e for e in evs if e[0] <= cancel_at]
        out = []
        for e in evs:
            if self.r.random() < self.f.get("drop", 0):
                continue
            out.append(e)
            if self.r.random() < self.f.get("dup", 0):
                out.append(e)
        if self.r.random() < self.f.get("reorder", 0) and len(out) > 2:
            i = self.r.randrange(len(out) - 1); out[i], out[i + 1] = out[i + 1], out[i]
        if self.r.random() < self.f.get("crash", 0):
            out = out[: self.r.randrange(len(out) + 1)]
        kept = {(e[0], e[1]) for e in out}
        self.complete = all((e[0], e[1]) in kept for e in evs) and not any(p == "<<garbled>>" for *_, p in evs)
        return out


def valid_result(task_id, payload):
    """Per-message schema check (stand-in for a JSON schema on the adapter's final result)."""
    return payload == f"{task_id}:result"


class Coordinator:
    """Fail-closed coordinator. trusting=True is the control: it believes what the adapter declares,
    keeps no fencing token and no sequence check."""

    def __init__(self, trusting=False, need=CONFIRMED, validate=True, fence=True, dedupe=True, seqcheck=True):
        self.trusting, self.need, self.validate = trusting, need, validate and not trusting
        self.fence, self.dedupe, self.seqcheck = fence, dedupe, seqcheck
        self.token, self.state, self.used = {}, {}, []
        self.accepted = []  # (task_id, kind, payload, after_cancel)
        self.quarantine = {}

    def caps(self, ad):
        if self.trusting:
            return {c: CONFIRMED if c in ad.declared else UNKNOWN for c in CAPS}
        q = self.quarantine.get(ad.agent, set())
        return {c: effective_level(ad.agent, c, ad.version, q) for c in CAPS}

    def _use(self, ad, cap):
        self.used.append((ad.agent, cap, effective_level(ad.agent, cap, ad.version)))

    def execute(self, ad, task_id, cancel_at=None):
        lv = self.caps(ad)
        if lv["mcp_stdio"] < self.need:
            self.state[task_id] = "refused"; return
        self._use(ad, "mcp_stdio")
        self.token[task_id] = self.token.get(task_id, 0) + 1
        raw = ad.run(task_id, self.token[task_id], cancel_at)
        self.truth = getattr(self, "truth", {}); self.truth[task_id] = ad.complete
        cancelled, seen, last, gap, results = False, set(), 0, False, []
        for n, (seq, kind, t, payload) in enumerate(raw):
            if cancel_at is not None and not cancelled and n >= cancel_at:
                cancelled = True
                if lv["cancel"] >= self.need:
                    self._use(ad, "cancel")
                if not self.trusting and self.fence:
                    self.token[task_id] += 1  # fence: everything still in flight is now stale
            if not self.trusting:
                if (self.dedupe and (seq, kind) in seen) or t != self.token[task_id]:
                    continue
                seen.add((seq, kind))
                if self.seqcheck and seq != last + 1:
                    gap = True
                last = seq
            if kind in ("effect", "result"):
                self.accepted.append((task_id, kind, payload, cancelled))
                if kind == "result":
                    results.append(payload)
        if cancel_at is not None and not cancelled:
            cancelled = True  # cancel arrived after the last event we saw
            if not self.trusting:
                self.token[task_id] += 1
        if cancelled:
            if self.trusting:
                self.state[task_id] = "cancelled"
            else:
                self.state[task_id] = "cancelled_reconcile" if lv["state_query"] >= self.need else "cancelled_review"
        elif not results or gap:
            self.state[task_id] = "done" if self.trusting and results else "uncertain_review"
        elif lv["structured_result"] < self.need or (self.validate and not all(valid_result(task_id, x) for x in results)):
            self.state[task_id] = "result_review"  # a confirmed capability does not vouch for each message
        else:
            self.state[task_id] = "done"
        if self.trusting and "streaming" in ad.declared:
            self._use(ad, "streaming")
        if self.trusting and "structured_result" in ad.declared and self.state[task_id] == "done":
            self._use(ad, "structured_result")


def oracle(co):
    v = {"effect_after_cancel": 0, "duplicate_effect": 0, "garbled_trusted": 0, "done_with_gap_or_missing": 0,
         "unverified_cap_used": 0}
    seen = set()
    for tid, kind, payload, after in co.accepted:
        if kind == "effect" and after:
            v["effect_after_cancel"] += 1
        if kind == "effect":
            if (tid, payload) in seen:
                v["duplicate_effect"] += 1
            seen.add((tid, payload))
    res = {}
    for tid, kind, payload, _ in co.accepted:
        if kind == "result":
            res.setdefault(tid, []).append(payload)
    for tid, st in co.state.items():
        if st == "done" and any(r == "<<garbled>>" for r in res.get(tid, [])):
            v["garbled_trusted"] += 1
        elif st == "done" and not getattr(co, "truth", {}).get(tid, True):
            v["done_with_gap_or_missing"] += 1
    v["unverified_cap_used"] = sum(1 for _, _, lvl in co.used if lvl < CONFIRMED)
    return v
