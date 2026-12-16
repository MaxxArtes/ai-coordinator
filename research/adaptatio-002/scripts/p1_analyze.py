"""Summarise P1: slowdown normalised by the median single-burner wall time of the same run
set (the separate 'base' warm-up was inflated), vs the GOVERNANTIA 002 model max(1, load/4)."""
import json, statistics, sys
d = json.load(open(sys.argv[1])); rows = d["rows"]
one = statistics.median(r["wall"] for r in rows if r["kind"] == "k" and r["load"] == 1)
out = []
for kind in ["k", "mix:sss", "mix:bss", "mix:bbs", "mix:bbb"]:
    for load in sorted({r["load"] for r in rows if r["kind"] == kind}):
        w = [r["wall"] / one for r in rows if r["kind"] == kind and r["load"] == load]
        m = max(1.0, load / d["cpus"])
        out.append((kind, load, statistics.median(w), min(w), max(w), m))
        print(f"{kind:8s} load={load} measured median={statistics.median(w):.2f} [{min(w):.2f},{max(w):.2f}] model={m:.2f} err={(statistics.median(w)-m)/m*100:+.0f}%")
json.dump(dict(one_wall_s=one, rows=out), open(sys.argv[2], "w"), indent=1)
