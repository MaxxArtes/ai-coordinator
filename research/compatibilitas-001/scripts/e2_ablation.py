"""E2: oracle power. Same fuzz on the hypothetical homologated matrix, removing one safeguard at a time."""
import json, os, random, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "proto"))
import compat as C
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from e1_fuzz import PROFILES, FAULTS

ARMS = {"full": {}, "-fence": {"fence": False}, "-dedupe": {"dedupe": False}, "-seqcheck": {"seqcheck": False},
        "-validate": {"validate": False}}

if __name__ == "__main__":
    for c in ("cancel", "structured_result", "state_query"):
        C.MATRIX["claude_code"][c] = (C.CONFIRMED, "HIPOTÉTICO")
    res = {}
    for arm, kw in ARMS.items():
        tot = {}
        for seed in range(1, 6):
            co = C.Coordinator(**kw); rr = random.Random(seed)
            for i in range(2000):
                agent, ver = rr.choice(PROFILES)
                declared = set(rr.sample(C.CAPS, rr.randint(3, len(C.CAPS))))
                ad = C.FakeAdapter(agent, ver, declared, seed * 100000 + i, FAULTS)
                co.execute(ad, f"t{i}", rr.randint(1, 5) if rr.random() < 0.3 else None)
            for k, v in C.oracle(co).items():
                tot[k] = tot.get(k, 0) + v
        res[arm] = tot; print(arm, tot)
    json.dump(res, open(os.path.join(sys.argv[1], "e2_ablation.json"), "w"), indent=1)
