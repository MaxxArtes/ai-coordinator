"""Median table by (scen, pred, pol) for a rows JSON; paired wins vs a reference policy."""
import json, statistics, sys, collections
rows = json.load(open(sys.argv[1])); keys = sys.argv[2].split(",")
metrics = ["miss", "big_miss", "wait_p50", "max_wait", "starved", "jain", "makespan", "over_frac", "cpu_over", "budget_over", "done", "n", "fallbacks", "reserves", "dup"]
g = collections.defaultdict(list)
for r in rows:
    g[tuple(r[k] for k in keys) + (r["pol"],)].append(r)
out = []
for k in sorted(g):
    v = g[k]; d = dict(zip(keys + ["pol"], k)); d["runs"] = len(v)
    for m in metrics:
        if m in v[0]:
            d[m] = statistics.median(x[m] for x in v)
    d["incomplete"] = sum(1 for x in v if x.get("done", 1) < x.get("n", 0))
    out.append(d)
cols = keys + ["pol", "runs"] + [m for m in metrics if m in out[0]] + ["incomplete"]
print(",".join(cols))
for d in out:
    print(",".join(str(d.get(c, "")) for c in cols))
if len(sys.argv) > 4:
    a, b = sys.argv[3], sys.argv[4]; idx = collections.defaultdict(dict)
    for r in rows:
        idx[tuple(r[k] for k in keys) + (r["seed"],)][r["pol"]] = r["miss"]
    w = l = t = 0
    for v in idx.values():
        if a in v and b in v:
            w += v[a] < v[b]; l += v[a] > v[b]; t += v[a] == v[b]
    print(f"# paired {a} vs {b}: fewer misses {w}, more {l}, tie {t}")
