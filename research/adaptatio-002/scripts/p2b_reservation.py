"""P2b (physical): gov_rec WITH head-of-line reservation (the fix found in this mission), same
plan/seeds as P2 for the gov_rec arm, to check the fix does not regress the physical result.
(P2 ran before the fix was added; its gov_rec arm had reserve_after=None semantics.)"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import p2_physical_sched as P
iters = json.load(open(os.path.join(HERE, "..", "data", "p1_contention.json")))["iters_per_10ms"]
rows = []
for s in (1, 2, 3):
    for sc in ("base", "tight", "adv_size"):
        for pr in ("good", "bad"):
            r = P.run(s, sc, "gov_rec", pr, iters); r["pol"] = "gov_rec_rsv"; rows.append(r)
            print(json.dumps(r), flush=True); json.dump(rows, open(sys.argv[1], "w"), indent=1)
