"""E1: fuzz simulated adapters (4 agents x versions x lying declarations x faults) against the fail-closed
coordinator and a trusting control; independent oracle counts invariant violations. Simulation only."""
import json, os, random, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "proto"))
import compat as C

PROFILES = [("claude_code", "2.1.322"), ("claude_code", "2.1.399"), ("claude_code", "v2.1.322"), ("claude_code", "2.x"),
            ("codex", "0.175.0"), ("opencode", "2.5.1"), ("agy", "1.5.16"), ("unknown_agent", "1.0.0")]
FAULTS = {"drop": 0.05, "dup": 0.15, "reorder": 0.1, "crash": 0.05, "ignore_cancel": 0.3, "garbled_result": 0.05}


def run(seed, n=2000):
    r = random.Random(seed)
    out = {}
    for mode in ("fail_closed", "homologated_projection", "homologated_no_validation", "trusting"):
        saved = dict(C.MATRIX["claude_code"])
        if mode.startswith("homologated"):  # HYPOTHETICAL: as if a future homologation confirmed these
            for c in ("cancel", "structured_result", "state_query"):
                C.MATRIX["claude_code"][c] = (C.CONFIRMED, "HIPOTÉTICO")
        co = C.Coordinator(trusting=(mode == "trusting"), need=C.CONFIRMED, validate=(mode != "homologated_no_validation"))
        rr = random.Random(seed)
        for i in range(n):
            agent, ver = rr.choice(PROFILES)
            declared = set(rr.sample(C.CAPS, rr.randint(3, len(C.CAPS))))  # adapters may claim anything
            ad = C.FakeAdapter(agent, ver, declared, seed * 100000 + i, FAULTS)
            cancel_at = rr.randint(1, 5) if rr.random() < 0.3 else None
            co.execute(ad, f"t{i}", cancel_at)
        st = {}
        for s in co.state.values():
            st[s] = st.get(s, 0) + 1
        out[mode] = {"violations": C.oracle(co), "states": st}
        C.MATRIX["claude_code"] = saved
    return out


if __name__ == "__main__":
    res = {s: run(s) for s in range(1, 6)}
    json.dump(res, open(os.path.join(sys.argv[1], "e1_fuzz.json"), "w"), indent=1)
    for mode in ("fail_closed", "homologated_projection", "homologated_no_validation", "trusting"):
        tot = {}
        sts = {}
        for s in res.values():
            for k, v in s[mode]["violations"].items():
                tot[k] = tot.get(k, 0) + v
            for k, v in s[mode]["states"].items():
                sts[k] = sts.get(k, 0) + v
        print(mode, tot, sts)
