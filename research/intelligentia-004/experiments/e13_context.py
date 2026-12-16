"""E13: context bytes, fallbacks, latency and quality of context policies on a changing workspace.

Offline: no model. Tokens below are ESTIMATES (bytes / 4); no real token was measured.
"""
import json, os, random, re, shutil, statistics, subprocess, sys, tempfile, time
from pathlib import Path
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "prototypes")); sys.path.insert(0, str(HERE.parent / "intelligentia-001" / "prototypes"))
from corpus import Corpus
import context_pack as P

import os as _os
SIZES = {"S": 1, "M": 3, "L": 6, "X": 12}
STRESS = _os.environ.get("E13_STRESS") == "1"
BUDGETS = (256, 512, 1024, 2048) if STRESS else (2048, 4096, 8192, 16384)
MIX = "MLLXX" if STRESS else "SSSMML"


def facts_of(c):
    out, classes = [], {}
    for f in c.facts:
        if f.kind == "class_file":
            classes.setdefault(f.key, []).append(f)
    for f in c.facts:
        if f.kind == "sig" and len(f.lines) <= 6:
            rel, rest = f.key.split("::"); name, line = rest.split("@")
            out.append({"fid": f.fid, "kind": "sig", "name": name, "file": rel, "line": int(line), "key": f.key})
        elif f.kind == "const":
            rel, name = f.key.split("::")
            out.append({"fid": f.fid, "kind": "const", "name": name, "file": rel, "line": min(f.lines), "key": f.key})
        elif f.kind == "class_file" and len(classes[f.key]) == 1 and len(c.defs.get(f.key, [])) == 1:
            out.append({"fid": f.fid, "kind": "class_file", "name": f.key, "file": f.base_value,
                        "line": f.lines[0], "key": f"class::{f.key}"})
    return out


def mutate(ws_root, ws, fact, rng, kind):
    path = os.path.join(ws_root, fact["file"])
    lines = open(path, encoding="utf-8").read().split("\n")
    if kind == "cosmetic":
        lines.append(f"# intelligentia-004 cosmetic {rng.random():.6f}")
    else:
        loc = ws.locate(fact)
        if fact["kind"] == "sig" and loc and loc[2]:
            p = loc[2].split(",")[-1]
            for i in range(loc[0] - 1, loc[1]):
                new = re.sub(r"\b%s\b" % re.escape(p), p + "_v2", lines[i], count=1)
                if new != lines[i]:
                    lines[i] = new; break
        elif fact["kind"] == "const" and loc and loc[0] == loc[1]:
            name = fact["name"]; val = eval(loc[2])
            nv = val + 1 if isinstance(val, (int, float)) and not isinstance(val, bool) else (
                (val + "_v2") if isinstance(val, str) else (not val if isinstance(val, bool) else val))
            lines[loc[0] - 1] = re.sub(r"^(\s*%s\s*=\s*).*$" % name, lambda m: m.group(1) + repr(nv), lines[loc[0] - 1])
        else:
            lines.append("# intelligentia-004 fallback cosmetic")
    open(path, "w", encoding="utf-8").write("\n".join(lines))


ARMS = [("native", None, None), ("full_map", None, None), ("selective", None, None)] + \
       [(f"budgeted_{b}", b, None) for b in BUDGETS] + \
       [(f"mem_file_sha_{b}", b, "file_sha") for b in BUDGETS] + \
       [(f"mem_range_hash_{b}", b, "range_hash") for b in BUDGETS] + \
       [(f"ctrl_mem_no_invalidation_{BUDGETS[2]}", BUDGETS[2], "none"), (f"ctrl_mem_last_writer_{BUDGETS[2]}", BUDGETS[2], "lww")]


def run(src, seed, n_tasks=40, repeat=0.4, mutate_every=3, wrong_writer=0.1):
    rng = random.Random(seed)
    tmp = tempfile.mkdtemp()
    root = os.path.join(tmp, "ws"); shutil.copytree(src, root)
    c = Corpus(root); defs = c.defs; pool = facts_of(c); rng.shuffle(pool)
    ws = P.Workspace(root)
    mems = {a: P.Memory() for a, _, m in ARMS if m}
    agg = {a: {"preload": 0, "fallback_bytes": 0, "fallback_calls": 0, "facts": 0, "correct": 0, "wrong": 0,
               "from_memory": 0, "build_ms": [], "over_budget_tasks": 0} for a, _, _ in ARMS}
    seen, cursor, muts = [], 0, {"cosmetic": 0, "value": 0}
    for t in range(n_tasks):
        if t and t % mutate_every == 0 and seen:
            f = rng.choice(seen); kind = rng.choice(["cosmetic", "value"]); muts[kind] += 1
            mutate(root, ws, f, rng, kind)
        size = rng.choice(MIX); facts = []
        while len(facts) < SIZES[size]:
            f = rng.choice(seen) if seen and rng.random() < repeat else pool[cursor]
            if f is pool[cursor] if cursor < len(pool) else False:
                cursor += 1
            if ws.locate(f) and f not in facts:
                facts.append(f)
        for f in facts:
            if f not in seen: seen.append(f)
        truth = {f["fid"]: ws.locate(f) for f in facts}
        for arm, budget, mode in ARMS:
            A = agg[arm]; A["facts"] += len(facts)
            t0 = time.perf_counter()
            if arm == "native":
                res = {"context_bytes": 0, "covered": {}, "fallbacks": list(facts)}
            else:
                pol = "budgeted" if budget else arm
                res = P.build(pol, facts, ws, defs, mems.get(arm, P.Memory()), budget or 10**9, mode)
            A["build_ms"].append((time.perf_counter() - t0) * 1000)
            A["preload"] += res["context_bytes"]
            if budget and res["context_bytes"] > budget: A["over_budget_tasks"] += 1
            if arm == "native":
                files = {f["file"] for f in facts}
                A["fallback_bytes"] += sum(len(ws.text(r).encode()) for r in files); A["fallback_calls"] += len(files)
            else:
                for f in res["fallbacks"]:
                    a, b, _ = truth[f["fid"]]
                    A["fallback_bytes"] += len(ws.lines(f["file"], a - P.PAD, b + P.PAD)[0].encode()); A["fallback_calls"] += 1
            for f in facts:
                how = res["covered"].get(f["fid"])
                if how and how[0] == "mem":
                    A["from_memory"] += 1
                    if how[1] == truth[f["fid"]][2]: A["correct"] += 1
                    else: A["wrong"] += 1
                else:
                    A["correct"] += 1  # read from current evidence (preloaded or fallback)
            if mode:
                m = mems[arm]
                for f in facts:
                    how = res["covered"].get(f["fid"])
                    if not how or how[0] != "mem":
                        m.write(f, truth[f["fid"]][2], ws)
                    if rng.random() < wrong_writer:  # another agent's unverified, wrong observation
                        m.write(f, str(truth[f["fid"]][2]) + "_wrong", ws, verified=False, writer="other")
    shutil.rmtree(tmp)
    out = {}
    for arm, A in agg.items():
        total = A["preload"] + A["fallback_bytes"]
        out[arm] = {"preload_bytes": A["preload"], "fallback_bytes": A["fallback_bytes"], "total_bytes": total,
                    "est_tokens_total": total // 4, "fallback_calls": A["fallback_calls"], "facts": A["facts"],
                    "correct": A["correct"], "wrong_trusted": A["wrong"], "from_memory": A["from_memory"],
                    "over_budget_tasks": A["over_budget_tasks"],
                    "build_ms_median": round(statistics.median(A["build_ms"]), 3)}
    return {"seed": seed, "mutations": muts, "arms": out}


if __name__ == "__main__":
    src, outdir = sys.argv[1], sys.argv[2]
    runs = [run(src, s) for s in (1, 2, 3, 4, 5)]
    summary = {}
    for arm, _, _ in ARMS:
        rows = [r["arms"][arm] for r in runs]
        summary[arm] = {k: (sum(x[k] for x in rows) if k != "build_ms_median" else round(statistics.median(x[k] for x in rows), 3))
                        for k in rows[0]}
    Path(outdir, "e13_context_stress.json" if STRESS else "e13_context.json").write_text(json.dumps({"note": "est_tokens = bytes/4, estimated, not measured",
                                                           "runs": runs, "summary": summary}, indent=1))
    base = summary["native"]["total_bytes"]
    print("cenário:", "estresse" if STRESS else "normal")
    print(f"{'braço':34s} {'pré-carga':>9s} {'leituras':>9s} {'total':>9s} {'vs nativo':>9s} {'chamadas':>8s} {'memória':>7s} {'erradas':>7s} {'ms':>6s}")
    for arm, s in summary.items():
        print(f"{arm:34s} {s['preload_bytes']:9d} {s['fallback_bytes']:9d} {s['total_bytes']:9d} {100*(s['total_bytes']/base-1):+8.1f}% {s['fallback_calls']:8d} {s['from_memory']:7d} {s['wrong_trusted']:7d} {s['build_ms_median']:6.2f}")
    print("mutações:", [r["mutations"] for r in runs])
