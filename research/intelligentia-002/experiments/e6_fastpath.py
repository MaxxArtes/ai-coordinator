"""E6 - Fast path for small tasks, selective symbol map, incremental retrieval (estimates).

Reuses the INTELLIGENTIA 001 E1 harness (same corpus, oracle, calibration, prefixes measured in
EFFICIENCY 002). No model call. Token numbers are ESTIMATES.
Correction vs 001: the "always loaded" symbol map was not counted in arms C/E; here it is.
Uso: python3 -I e6_fastpath.py <intelligentia-001 dir> <alpha2 src> <saida.json> [seeds]
"""
import json
import os
import random
import statistics as st
import sys

I1, SRC, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
SEEDS = int(sys.argv[4]) if len(sys.argv) > 4 else 10
sys.path.insert(0, os.path.join(I1, "prototypes"))
sys.path.insert(0, os.path.join(I1, "experiments"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "prototypes"))
import e1_tokens as E1  # noqa: E402
from corpus import Corpus  # noqa: E402
from token_router import full_map_bytes, merge_ranges, route, selective_map_bytes  # noqa: E402

P = E1.PREFIX
tok = E1.tok


def cost_one_shot(prefix, ctx_bytes, n, retry_bytes=0):
    tin = prefix + tok(ctx_bytes)
    out = E1.ANSWER_OUT + 30 * n
    reqs = 1
    if retry_bytes:
        tin += prefix + tok(ctx_bytes) + E1.OUT_PER_TURN + tok(retry_bytes)
        out += E1.OUT_PER_TURN
        reqs += 1
    return tin, out, reqs


def run_fast(c, task, mem, map_mode, use_mem=True, use_prefetch=True, one_shot_max=2):
    answers, todo = {}, list(task)
    if mem is not None and use_mem:
        for f in list(todo):
            v = mem.get(c, f)
            if v is not None:
                answers[f.fid] = v
                todo.remove(f)
    names = sorted({E1.name_of(f) for f in todo})
    in_map = all(n in c.defs for n in names) and all(f.kind != "callers" or c.evidence(f) for f in todo)
    r = route(len(todo), in_map, one_shot_max if use_prefetch else 0)
    if r == "DETERMINISTIC":
        return answers, (0, 0, 0), r, 0
    mbytes = selective_map_bytes(c, names) if map_mode == "selective" else full_map_bytes(c)
    rngs = merge_ranges([x for f in todo for x in E1._ranges(c, f, dyn=True)])
    ev, b = set(), 0
    for rr, a, z in rngs:
        out, e = c.read_range(rr, a, z, pad=0)
        b += len(out.encode())
        ev |= e
    miss = [f for f in todo if not c.evidence(f) <= ev]
    rb = 0
    for f in miss:  # incremental: only what is missing
        for rr, a, z in E1._ranges(c, f, dyn=True):
            out, e = c.read_range(rr, a, z)
            rb += len(out.encode())
            ev |= e
    for f in todo:
        answers[f.fid] = c.value(f) if c.evidence(f) <= ev else None
    if r == "ONE_SHOT":
        cst = cost_one_shot(P["E_min"], mbytes + b, len(task), rb)
    else:  # BATCHED: map in prefix of both requests, one retrieval turn
        turns = [b] + ([rb] if rb else [])
        tin, out, reqs = E1.cost("E_min", turns, len(task))
        tin += tok(mbytes) * reqs
        cst = (tin, out, reqs)
    return answers, cst, r, int(bool(miss))


def main():
    base = Corpus(SRC)
    fmap = full_map_bytes(base)
    sizes = {"S": 1, "M": 3, "L": 8}
    arms = ["A", "B", "E_min", "E_min_fullmap", "F_sel", "G_fast", "G_fast_nomem", "G_fast_noprefetch", "G_fast_nosha"]
    rows = []
    for seed in range(SEEDS):
        for size, k in sizes.items():
            rng = random.Random(1000 * seed + k)
            c = Corpus(SRC)
            E1.add_body_facts(c, rng)
            facts = c.facts
            weights = [1 / (i + 1) ** 1.1 for i in range(len(facts))]
            order = list(range(len(facts)))
            rng.shuffle(order)
            stream = []
            for _ in range(40):
                picked = set()
                while len(picked) < k:
                    picked.add(order[rng.choices(range(len(facts)), weights)[0]])
                stream.append([facts[i] for i in sorted(picked)])
            muts = [rng.random() < 0.10 for _ in stream]
            mut_files = [rng.choice(sorted(c.files)) for _ in stream]
            for arm in arms:
                c.version = {r: 0 for r in c.files}
                mem = E1.Memory(check_sha=arm != "G_fast_nosha") if arm in ("E_min", "E_min_fullmap", "G_fast", "G_fast_noprefetch", "G_fast_nosha") else None
                for ti, task in enumerate(stream):
                    if muts[ti]:
                        c.mutate(mut_files[ti])
                    route_name, rework = "-", 0
                    if arm in ("A", "B", "E_min", "E_min_fullmap"):
                        real = "E_min" if arm == "E_min_fullmap" else arm
                        turns, ans, rework, _, _ = E1.run_task(real, c, task, mem)
                        tin, tout, reqs = E1.cost(real, turns, len(task))
                        if arm == "E_min_fullmap":
                            tin += tok(fmap) * reqs
                    elif arm == "F_sel":
                        ans, (tin, tout, reqs), route_name, rework = run_fast(c, task, None, "selective", use_mem=False, use_prefetch=False)
                    else:
                        ans, (tin, tout, reqs), route_name, rework = run_fast(
                            c, task, mem, "selective", use_mem=arm != "G_fast_nomem", use_prefetch=arm != "G_fast_noprefetch")
                    truth = {f.fid: c.value(f) for f in task}
                    if mem is not None:
                        for f in task:
                            if ans[f.fid] is not None and (ans[f.fid] == truth[f.fid] or arm == "G_fast_nosha"):
                                mem.put(c, f, ans[f.fid])
                    rows.append({"seed": seed, "size": size, "arm": arm, "tok": round(tin + tout), "req": reqs,
                                 "route": route_name, "rework": rework, "n": len(task),
                                 "correct": sum(ans[f] == truth[f] for f in truth),
                                 "wrong": sum(ans[f] is not None and ans[f] != truth[f] for f in truth),
                                 "missing": sum(ans[f] is None for f in truth)})
    agg = {}
    for size in sizes:
        a_seed = {s: sum(r["tok"] for r in rows if r["arm"] == "A" and r["size"] == size and r["seed"] == s) for s in range(SEEDS)}
        for arm in arms:
            rs = [r for r in rows if r["arm"] == arm and r["size"] == size]
            per = {s: sum(r["tok"] for r in rs if r["seed"] == s) for s in range(SEEDS)}
            deltas = sorted((per[s] - a_seed[s]) / a_seed[s] for s in range(SEEDS))
            n = sum(r["n"] for r in rs)
            routes = {}
            for r in rs:
                routes[r["route"]] = routes.get(r["route"], 0) + 1
            agg[f"{size}:{arm}"] = {
                "delta_vs_A_median": round(st.median(deltas), 4), "delta_vs_A_min": round(deltas[0], 4),
                "delta_vs_A_max": round(deltas[-1], 4), "wins_vs_A": sum(d < 0 for d in deltas),
                "requests_mean": round(st.mean(r["req"] for r in rs), 3),
                "accuracy": round(sum(r["correct"] for r in rs) / n, 4), "wrong_rate": round(sum(r["wrong"] for r in rs) / n, 4),
                "missing_rate": round(sum(r["missing"] for r in rs) / n, 4),
                "rework_rate": round(sum(r["rework"] for r in rs) / len(rs), 4), "routes": routes}
    out = {"full_map_bytes": fmap, "full_map_tokens_est": round(tok(fmap)), "seeds": SEEDS, "agg": agg}
    json.dump(out, open(OUT, "w"), indent=1)
    for k, v in agg.items():
        print(k, v["delta_vs_A_median"], v["wins_vs_A"], v["requests_mean"], v["accuracy"], v["wrong_rate"], v["routes"])
    print("full map", fmap, "bytes ~", round(tok(fmap)), "tokens")


if __name__ == "__main__":
    main()
