"""E0 - Reanalise da telemetria REAL da EFFICIENCY 002 (sem novas chamadas de modelo).

Objetivo: obter, a partir de usage reais por requisicao do Claude Code, (1) o prefixo fixo
por requisicao em cada braco, (2) a parcela do total explicada por releitura do prefixo e
(3) uma calibracao real de bytes de resultado de ferramenta -> tokens de entrada.

Uso: python3 -I e0_eff002_reanalysis.py <dir results da efficiency-002> <saida.json>
"""
import hashlib
import json
import os
import statistics as st
import sys


def load_stream(path):
    reqs = {}  # msg id -> usage (dedupe: varios blocos da mesma requisicao)
    order = []
    tool_bytes_after = {}  # msg id -> bytes de tool_result recebidos depois desta requisicao
    last = None
    for line in open(path, encoding="utf-8"):
        d = json.loads(line)
        t = d.get("type")
        if t == "assistant":
            m = d["message"]
            mid = m["id"]
            if mid not in reqs:
                reqs[mid] = m["usage"]
                order.append(mid)
                tool_bytes_after[mid] = 0
            out_text = 0
            for b in m["content"]:
                if b.get("type") in ("text", "thinking", "tool_use"):
                    out_text += len(json.dumps(b, ensure_ascii=False).encode())
            reqs[mid].setdefault("_out_bytes", 0)
            reqs[mid]["_out_bytes"] += out_text
            last = mid
        elif t == "user" and last is not None:
            for c in d["message"].get("content", []):
                if isinstance(c, dict) and c.get("type") == "tool_result":
                    cc = c.get("content")
                    s = cc if isinstance(cc, str) else json.dumps(cc, ensure_ascii=False)
                    tool_bytes_after[last] += len(s.encode())
        elif t == "result":
            final = d
    rows = []
    for mid in order:
        u = reqs[mid]
        inp = u.get("input_tokens", 0) + u.get("cache_read_input_tokens", 0) + u.get("cache_creation_input_tokens", 0)
        rows.append({"in": inp, "cr": u.get("cache_read_input_tokens", 0), "out": u.get("output_tokens", 0),
                     "tool_bytes_after": tool_bytes_after[mid], "out_bytes": u.get("_out_bytes", 0)})
    return rows, final


def ols(xs, ys):
    mx, my = st.mean(xs), st.mean(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
    a = my - b * mx
    ss_res = sum((y - a - b * x) ** 2 for x, y in zip(xs, ys))
    ss_tot = sum((y - my) ** 2 for y in ys)
    return a, b, 1 - ss_res / ss_tot


def main(root, out):
    per_arm = {}
    pairs = []  # (tool_bytes, delta_in_tokens) entre requisicoes consecutivas
    files = []
    for sub in ("haiku-r3", "haiku-ts-r3", "sonnet-r2"):
        d = os.path.join(root, sub)
        for fn in sorted(os.listdir(d)):
            if not fn.startswith("stream-"):
                continue
            p = os.path.join(d, fn)
            files.append((f"{sub}/{fn}", hashlib.sha256(open(p, "rb").read()).hexdigest()))
            rows, final = load_stream(p)
            arm = f"{sub.split('-')[0]}:{fn.split('-')[1]}"
            prefix = rows[0]["in"]
            total_in = sum(r["in"] for r in rows)
            prefix_reread = prefix * len(rows)
            per_arm.setdefault(arm, []).append({
                "requests": len(rows), "prefix_tokens": prefix, "total_input": total_in,
                "prefix_share": prefix_reread / total_in,
                "result_total": final["usage"]["input_tokens"] + final["usage"]["cache_read_input_tokens"]
                + final["usage"]["cache_creation_input_tokens"] + final["usage"]["output_tokens"]})
            for a, b in zip(rows, rows[1:]):
                if a["tool_bytes_after"] > 0:
                    pairs.append((a["tool_bytes_after"], a["out_bytes"], b["in"] - a["in"], a["out"]))
    summary = {}
    for arm, rs in sorted(per_arm.items()):
        summary[arm] = {
            "n": len(rs),
            "requests_med": st.median(r["requests"] for r in rs),
            "prefix_tokens_med": st.median(r["prefix_tokens"] for r in rs),
            "total_input_med": st.median(r["total_input"] for r in rs),
            "prefix_share_med": round(st.median(r["prefix_share"] for r in rs), 3),
        }
    # delta_in = tokens(tool_result) + tokens(saida anterior) + overhead; regressao em bytes de resultado
    xs = [p[0] for p in pairs]
    ys = [p[2] - p[3] for p in pairs]  # remove tokens de saida (reais) da requisicao anterior
    a, b, r2 = ols(xs, ys)
    big = [(x, y) for x, y in zip(xs, ys) if x >= 2000]
    calib = {
        "pairs": len(pairs), "intercept_tokens": round(a, 1), "tokens_per_byte": round(b, 4),
        "bytes_per_token": round(1 / b, 2) if b > 0 else None, "r2": round(r2, 3),
        "large_results_n": len(big),
        "large_results_bytes_per_token_med": round(st.median(x / y for x, y in big if y > 0), 2) if big else None,
    }
    # modelo linear do total de entrada por numero de requisicoes (todos os bracos Haiku)
    hx, hy = [], []
    for arm, rs in per_arm.items():
        if arm.startswith("haiku"):
            for r in rs:
                hx.append(r["requests"])
                hy.append(r["total_input"])
    ta, tb, tr2 = ols(hx, hy)
    res = {"source": "research/cloud/efficiency-002 @ 5a2cbc3 (telemetria real, Claude Code 2.1.345)",
           "files": files, "per_arm": summary, "bytes_to_tokens_calibration": calib,
           "haiku_total_input_vs_requests": {"intercept": round(ta), "tokens_per_extra_request": round(tb), "r2": round(tr2, 3), "n": len(hx)}}
    json.dump(res, open(out, "w"), indent=1, ensure_ascii=False)
    print(json.dumps({k: v for k, v in res.items() if k != "files"}, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
