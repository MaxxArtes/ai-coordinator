"""P2c (physical): gov_rec with reserve_after=1000 on the worst P2b scenario (tight), 3 seeds."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import p2_physical_sched as P
import adaptive_dispatch as A
orig = A.make_dispatcher
P.make_dispatcher = lambda pol, **kw: orig(pol, reserve_after=1000, **kw)
iters = json.load(open(os.path.join(HERE, "..", "data", "p1_contention.json")))["iters_per_10ms"]
rows = []
for s in (1, 2, 3):
    for pr in ("good", "bad"):
        r = P.run(s, "tight", "gov_rec", pr, iters); r["pol"] = "gov_rec_rsv1000"; rows.append(r)
        print(json.dumps(r), flush=True); json.dump(rows, open(sys.argv[1], "w"), indent=1)
