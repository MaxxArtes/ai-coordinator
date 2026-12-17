"""Resumo de DUET-055 (dados em data/d55)."""
import glob, json, os, sys
O = sys.argv[1]
print("## b1 (cancelamento): sobrescritas de estado terminal / resultado após cancelamento, por semente")
for t in ("main", "mint", "alpha2", "a2int53"):
    ow, wr, n = [], [], 0
    for s in (7, 8, 9):
        p = f"{O}/b1_{t}_{s}.jsonl"
        if not os.path.exists(p): continue
        rs = [json.loads(l) for l in open(p) if l.strip()]; n += len(rs)
        ow.append(sum(1 for r in rs if r["terminal_overwrites"])); wr.append(sum(1 for r in rs if r["result_written_after_cancelled"]))
    print(f"{t}: n={n} overwrites={sum(ow)} {ow} written_after_cancel={sum(wr)} {wr}")
for kind in ("t29", "t33"):
    print(f"## {kind}")
    for p in sorted(glob.glob(f"{O}/{kind}_*.json")):
        r = json.load(open(p)); agg = {}
        for x in r["runs"]:
            k = (x.get("scenario") or f"K={x.get('K')}") + ("/" + x["policy"] if "policy" in x else "")
            a = agg.setdefault(k, {})
            for f in ("duplicates", "wrong_task_checkpoints", "extra_resumes", "dup"):
                if f in x: a[f] = a.get(f, 0) + x[f]
        print(os.path.basename(p), json.dumps(agg, ensure_ascii=False))
print("## d40")
for p in sorted(glob.glob(f"{O}/d40_*.json")):
    try: r = json.load(open(p))
    except Exception as e: print(os.path.basename(p), "ERRO", e); continue
    keep = {k: {f: v[f] for f in ("duplicate_effects", "regressions", "left_pending", "orphans", "orphan_effects", "wrong_applied") if f in v} for k, v in r.items() if isinstance(v, dict)}
    print(os.path.basename(p), json.dumps(keep, ensure_ascii=False))
print("## s35b")
for p in sorted(glob.glob(f"{O}/s35b_*.json")):
    r = json.load(open(p)); print(os.path.basename(p), {k: r[k] for k in r if not isinstance(r[k], (list, dict))})
