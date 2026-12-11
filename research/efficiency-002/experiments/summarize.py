"""Aggregate runs.jsonl files into a markdown table (medians; deltas vs a baseline arm)."""
import json
import statistics as st
import sys
from pathlib import Path


def med(xs):
    xs = [x for x in xs if x is not None]
    return st.median(xs) if xs else None


def main(paths, baseline="A"):
    rows = [json.loads(l) for p in paths for l in Path(p).read_text().splitlines() if l.strip()]
    arms = {}
    for r in rows:
        arms.setdefault((r.get("model"), r["arm"]), []).append(r)
    base = {m: med([r["total_tokens"] for r in rs]) for (m, a), rs in arms.items() if a == baseline}
    based = {m: med([r["duration_ms"] for r in rs]) for (m, a), rs in arms.items() if a == baseline}
    print("| Modelo | Braço | n | Acerto | Turnos | Tokens totais | Δ vs A | Sem cache | Cache leitura | Cache criação | Saída | Tempo ms | Δ tempo | Chamadas | ToolSearch | Erros/negações | Recibos pareados |")
    print("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for (m, a), rs in sorted(arms.items(), key=lambda kv: (kv[0][0] or "", kv[0][1])):
        tot = med([r["total_tokens"] for r in rs])
        dur = med([r["duration_ms"] for r in rs])
        rec = []
        for r in rs:
            x = r.get("receipts") or {}
            n = x.get("paired", 0) + (x.get("mcp") or {}).get("allowed_completed", 0)
            rec.append(n)
        b, bd = base.get(m), based.get(m)
        print(f"| {m} | {a} {rs[0]['desc']} | {len(rs)} | {sum(r['score'] for r in rs)/len(rs):.2f} | "
              f"{med([r['turns'] for r in rs])} | {tot:.0f} | {'' if not b else f'{100*(tot/b-1):+.0f}%'} | "
              f"{med([r['uncached_tokens'] for r in rs]):.0f} | {med([r['cache_read'] for r in rs]):.0f} | "
              f"{med([r['cache_creation'] for r in rs]):.0f} | {med([r['output'] for r in rs]):.0f} | {dur:.0f} | "
              f"{'' if not bd else f'{100*(dur/bd-1):+.0f}%'} | {med([r['tool_calls'] for r in rs])} | "
              f"{sum(r['toolsearch_calls'] for r in rs)} | {sum(r['tool_errors'] for r in rs)} | {sum(rec)} |")


if __name__ == "__main__":
    main(sys.argv[1:])
