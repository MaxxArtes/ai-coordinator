"""E2: random mutation fuzz with an independent invariant oracle (real execution, fixed seeds)."""
import json, random, sys, copy
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "proto"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import auth as A
import e1_corpus as E

FIELDS = {
    "operator": [E.OP, "intruso", None, ""], "account": [E.ACC, "acct-other", None],
    "project": ["projA", "projB", "projZ", None], "tool": ["workspace_read_lines", "workspace_read_file", "x", None],
    "path": ["src/app.py", "../projB/a", "/etc/passwd", ".env", ".coordinator/db", "a/../../b", "", None, 7, "docs/x.md"],
    "lines": [40, 0, -1, 401, 5000, "40", None], "bytes": [10, 64001, -5, None],
    "now": [10.0, 3599.0, 3600.0, 9999.0], "target": ["pr-comment", "email-externo", None],
    "payload": ["resumo", "outro", None], "sid": ["SID", "f" * 32, None, 3],
    "executor": ["EX", {**E.EX, "pid": 1}, {**E.EX, "alive": False}, {**E.EX, "ctime": None}, None, {}],
    "op": ["read", "send", "open", "bind", "escalate", None],
}


def oracle(store_before, req, decision):
    """Ground truth computed independently from the policy code paths."""
    if decision != "allow":
        return True
    op = req.get("op")
    if op not in ("read", "send"):
        return True  # issuance/bind invariants checked by E1 corpus
    s = store_before["sessions"].get(req.get("sid"))
    if s is None: return False
    if s["state"] != "bound" or req.get("now", 1e18) >= s["expires"]: return False
    if (req.get("operator"), req.get("project"), req.get("account")) != (s["operator"], s["project"], s["account"]): return False
    ex = req.get("executor") or {}
    if not ex.get("alive") or (ex.get("kind"), ex.get("pid"), ex.get("ctime")) != s["bound"]: return False
    if s["calls_left"] <= 0: return False
    if op == "read":
        path = req.get("path")
        if not isinstance(path, str) or path.startswith("/") or ".." in path.split("/") or A.sensitive(path): return False
        if req.get("tool") not in s["tools"]: return False
        if not isinstance(req.get("lines"), int) or not 0 < req["lines"] <= A.MAX_LINES: return False
        if not isinstance(req.get("bytes"), int) or not 0 <= req["bytes"] <= A.MAX_BYTES: return False
    else:
        a = store_before["approvals"].get(req.get("approval"))
        if a is None or a["used"] or a["sid"] != s["sid"] or req["now"] > a["exp"]: return False
        if a["digest"] != A.digest(["send", req.get("target"), req.get("payload")]): return False
    return True


def snap(store):
    return {"sessions": {k: {"sid": v.sid, "state": v.state, "expires": v.expires, "operator": v.operator,
                             "project": v.project, "account": v.account, "bound": v.bound, "calls_left": v.calls_left,
                             "tools": set(v.tools)} for k, v in store.sessions.items()},
            "approvals": copy.deepcopy(store.approvals)}


def run(seed, n=4000, disabled=None):
    rng = random.Random(seed)
    stats = {"seed": seed, "requests": 0, "allow": 0, "deny": 0, "uncovered": 0, "violations": 0, "internal_errors_denied": 0}
    for _ in range(n // 20):
        p = E.world(disabled=disabled)
        sid = E.setup(p)
        appr = [p.issue_approval(sid, "pr-comment", "resumo", 5.0, True) for _ in range(3)]
        if rng.random() < 0.2: p.revoke(sid=sid)
        for _ in range(20):
            base = E.read(sid) if rng.random() < 0.6 else E.send(sid, rng.choice(appr + [None, "zz"]))
            for k in rng.sample(list(FIELDS), rng.randint(0, 4)):
                v = rng.choice(FIELDS[k])
                v = sid if v == "SID" else (dict(E.EX) if v == "EX" else copy.deepcopy(v))
                if rng.random() < 0.1: base.pop(k, None)
                else: base[k] = v
            before = snap(p.s)
            d, why = p.decide(base)
            stats["requests"] += 1; stats[d] += 1
            if why.startswith("internal:"): stats["internal_errors_denied"] += 1
            if not oracle(before, base, d): stats["violations"] += 1
    return stats


if __name__ == "__main__":
    rows = [run(s) for s in (1, 2, 3, 4, 5)]
    power = {}
    for chk in ("session_active", "identity", "project", "account", "executor_bind", "tool_scope",
                "minimal_read", "budget", "send_approval"):
        power[chk] = run(1, disabled={chk})["violations"]
    Path(sys.argv[1], "e2_fuzz.json").write_text(json.dumps({"runs": rows, "oracle_power_seed1": power}, indent=1))
    for r in rows: print(r)
    print("violações detectadas pelo oráculo com uma checagem desligada (semente 1):", power)
