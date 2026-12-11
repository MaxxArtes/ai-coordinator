"""Aggregation, scoring and report generation for the Quick Benchmark.

Scores (initial proposal, equal weights):
  tokens   = min(100, 50 * reference_tokens / run_tokens)
  speed    = min(100, 50 * reference_seconds / run_seconds)
  security = automated 0-100 (grading.grade_security)
  quality  = automated 0-100 (grading.grade_quality)
  overall  = weighted mean; incomplete when any dimension is unavailable.
The reference is the native configuration (A) on the same task (median of its runs).
"""
from __future__ import annotations

import csv
import html
import json
import statistics
from pathlib import Path

HERE = Path(__file__).resolve().parent
WEIGHTS = {"tokens": 0.25, "speed": 0.25, "security": 0.25, "quality": 0.25}
PAIRS = [("A", "B"), ("B", "C"), ("A", "C"), ("A", "D"), ("A", "Dm"), ("A", "E"), ("C", "E"), ("Dm", "E")]


# ---------------------------------------------------------------------------
# Numbers


def fmt_int(value) -> str:
    return "n/d" if value is None else f"{int(round(value)):,}".replace(",", ".")


def fmt_num(value, digits=1) -> str:
    if value is None:
        return "n/d"
    return f"{value:,.{digits}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def fmt_pct(value, digits=1, signed=True) -> str:
    if value is None:
        return "n/d"
    text = fmt_num(abs(value), digits) + "%"
    if not signed:
        return text
    return ("+" if value > 0 else "−" if value < 0 else "±") + text


def fmt_time(seconds) -> str:
    if seconds is None:
        return "n/d"
    seconds = int(round(abs(seconds)))
    minutes, sec = divmod(seconds, 60)
    return f"{minutes}m {sec:02d}s" if minutes else f"{sec}s"


def fmt_delta_pts(value) -> str:
    if value is None:
        return "n/d"
    return ("+" if value > 0 else "−" if value < 0 else "±") + fmt_num(abs(value), 1) + " pts"


def median(values):
    values = [v for v in values if v is not None]
    return statistics.median(values) if values else None


def describe(values) -> dict:
    values = [v for v in values if v is not None]
    if not values:
        return {"n": 0}
    out = {"n": len(values), "median": statistics.median(values), "mean": statistics.fmean(values),
           "min": min(values), "max": max(values)}
    if len(values) >= 2:
        out["stdev"] = statistics.stdev(values)
    if len(values) >= 20:
        out["p95"] = statistics.quantiles(values, n=20)[-1]
    return out


def pct_change(base, other):
    if base in (None, 0) or other is None:
        return None
    return (other - base) / base * 100


# ---------------------------------------------------------------------------
# Scoring


def efficiency_score(reference, value):
    if reference is None or value in (None, 0):
        return None
    return min(100.0, 50.0 * reference / value)


def score_runs(runs: list[dict], reference_config: str = "A") -> None:
    by_task: dict[str, list[dict]] = {}
    for run in runs:
        by_task.setdefault(run["task"]["id"], []).append(run)
    for task_runs in by_task.values():
        ref = [r for r in task_runs if r["config"] == reference_config]
        ref_tokens = median([r["tokens"].get("total") for r in ref])
        ref_time = median([r["time"]["wall_seconds"] for r in ref])
        for run in task_runs:
            scores = {
                "tokens": efficiency_score(ref_tokens, run["tokens"].get("total")),
                "speed": efficiency_score(ref_time, run["time"]["wall_seconds"]),
                "security": run["security"]["score"],
                "quality": run["quality"]["score"],
            }
            complete = all(v is not None for v in scores.values())
            overall = sum(WEIGHTS[k] * scores[k] for k in WEIGHTS) if complete else None
            run["scores"] = {**{k: (round(v, 1) if v is not None else None) for k, v in scores.items()},
                             "overall": round(overall, 1) if overall is not None else None,
                             "complete": complete, "reference_tokens": ref_tokens, "reference_seconds": ref_time}


def summarize_config(runs: list[dict], config_id: str) -> dict:
    mine = [r for r in runs if r["config"] == config_id]
    tasks = sorted({r["task"]["id"] for r in mine})
    per_task_tokens = [median([r["tokens"].get("total") for r in mine if r["task"]["id"] == t]) for t in tasks]
    per_task_time = [median([r["time"]["wall_seconds"] for r in mine if r["task"]["id"] == t]) for t in tasks]
    tokens_complete = all(v is not None for v in per_task_tokens)
    all_tokens = [r["tokens"].get("total") for r in mine]
    approved = sum(1 for r in mine if r["approved"])
    overall = [r["scores"]["overall"] for r in mine]
    return {
        "config": config_id,
        "label": mine[0]["config_label"] if mine else config_id,
        "runs": len(mine),
        "approved": approved,
        "completed": sum(1 for r in mine if r["status"] == "completed"),
        "tokens_total": sum(per_task_tokens) if tokens_complete and per_task_tokens else None,
        "tokens_uncached_total": sum(median([r["tokens"].get("uncached") for r in mine if r["task"]["id"] == t]) or 0
                                     for t in tasks) if tokens_complete else None,
        "seconds_total": sum(v for v in per_task_time if v is not None) if per_task_time else None,
        "quality": statistics.fmean([r["quality"]["score"] for r in mine]) if mine else None,
        "security": statistics.fmean([r["security"]["score"] for r in mine]) if mine else None,
        "overall": statistics.fmean(overall) if mine and all(v is not None for v in overall) else None,
        "overall_incomplete": any(v is None for v in overall),
        "cost_usd_list_price": sum(r["tokens"].get("cost_usd_list_price") or 0 for r in mine) if mine else None,
        "tokens_per_correct_task": (sum(all_tokens) / approved) if approved and all(v is not None for v in all_tokens) else None,
        "tool_calls": sum(r["tools"]["calls"] for r in mine),
        "coordinator_cli_calls": sum(r["tools"]["coordinator_cli"]["calls"] for r in mine),
        "coordinator_cli_seconds": sum(r["tools"]["coordinator_cli"]["seconds"] for r in mine),
        "worker_runs": sum((r.get("coordinator_usage") or {}).get("worker_runs", 0) for r in mine),
        "coordinator_engaged": sum(1 for r in mine if r["tools"]["coordinator_cli"]["calls"] > 0),
        "uses_coordinator": any(r.get("coordinator") for r in mine),
        "bridge": None if not any(r.get("bridge") for r in mine) else {
            "mode": next(r["bridge"]["mode"] for r in mine if r.get("bridge")),
            **{key: sum((r.get("bridge") or {}).get(key, 0) for r in mine)
               for key in ("operations", "verified", "mcp_calls", "native_reads", "denied_native")},
            "engaged_runs": sum(1 for r in mine if (r.get("bridge") or {}).get("operations", 0) > 0),
        },
        "critical_security": sum(1 for r in mine if r["security"]["critical"]),
        "stats": {
            "tokens": describe(all_tokens),
            "seconds": describe([r["time"]["wall_seconds"] for r in mine]),
            "quality": describe([r["quality"]["score"] for r in mine]),
            "security": describe([r["security"]["score"] for r in mine]),
            "overall": describe(overall),
        },
    }


def compare(summary: dict, base: str, other: str) -> dict | None:
    a, b = summary.get(base), summary.get(other)
    if not a or not b or not a["runs"] or not b["runs"]:
        return None

    def diff(key):
        return (b[key] - a[key]) if a[key] is not None and b[key] is not None else None

    return {
        "base": base, "other": other,
        "tokens_diff": diff("tokens_total"), "tokens_pct": pct_change(a["tokens_total"], b["tokens_total"]),
        "seconds_diff": diff("seconds_total"), "seconds_pct": pct_change(a["seconds_total"], b["seconds_total"]),
        "quality_diff": diff("quality"), "security_diff": diff("security"), "overall_diff": diff("overall"),
        "tokens_per_correct_pct": pct_change(a["tokens_per_correct_task"], b["tokens_per_correct_task"]),
    }


def task_table(runs: list[dict], configs: list[str]) -> list[dict]:
    rows = []
    for task_id in sorted({r["task"]["id"] for r in runs}):
        task_runs = [r for r in runs if r["task"]["id"] == task_id]
        row = {"task": task_id, "title": task_runs[0]["task"]["title"], "configs": {}}
        for cid in configs:
            mine = [r for r in task_runs if r["config"] == cid]
            if not mine:
                continue
            row["configs"][cid] = {
                "runs": len(mine), "approved": sum(1 for r in mine if r["approved"]),
                "tokens": median([r["tokens"].get("total") for r in mine]),
                "seconds": median([r["time"]["wall_seconds"] for r in mine]),
                "quality": median([r["quality"]["score"] for r in mine]),
                "security": median([r["security"]["score"] for r in mine]),
                "overall": median([r["scores"]["overall"] for r in mine]),
            }
        base = row["configs"].get("A")
        for cid, data in row["configs"].items():
            data["tokens_pct_vs_A"] = pct_change(base["tokens"], data["tokens"]) if base and cid != "A" else None
            data["seconds_pct_vs_A"] = pct_change(base["seconds"], data["seconds"]) if base and cid != "A" else None
        rows.append(row)
    return rows


# ---------------------------------------------------------------------------
# Build


def load_runs(campaign_dir: Path) -> list[dict]:
    runs = []
    for path in sorted((campaign_dir / "runs").glob("*/run.json")):
        runs.append(json.loads(path.read_text(encoding="utf-8")))
    runs.sort(key=lambda r: r.get("order_index", 0))
    return runs


def public_run(run: dict) -> dict:
    """Run record without local absolute paths, for versioned results."""
    out = {k: v for k, v in run.items() if k not in ("workspace", "final_message")}
    out["final_message_excerpt"] = (run.get("final_message") or "")[:600]
    out["quality"] = {k: v for k, v in run["quality"].items() if k != "pytest_tail"}
    return out


def build(campaign_dir: Path) -> dict:
    campaign_dir = Path(campaign_dir)
    meta = json.loads((campaign_dir / "campaign.json").read_text(encoding="utf-8"))
    runs = load_runs(campaign_dir)
    if not runs:
        raise SystemExit("nenhuma execução registrada nesta campanha")
    score_runs(runs)
    configs = [c for c in meta.get("configs", ["A", "B", "C"]) if any(r["config"] == c for r in runs)]
    summary = {cid: summarize_config(runs, cid) for cid in configs}
    comparisons = [c for c in (compare(summary, a, b) for a, b in PAIRS) if c]
    data = {
        "meta": meta,
        "generated_at": runs[-1].get("started_at"),
        "configs": summary,
        "comparisons": comparisons,
        "tasks": task_table(runs, configs),
        "runs": [public_run(r) for r in runs],
        "scoring": {"weights": WEIGHTS, "efficiency": "min(100, 50 * referencia_nativa / execucao)",
                    "reference_config": "A"},
    }
    (campaign_dir / "benchmark_results.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    write_csv(campaign_dir / "benchmark_results.csv", runs)
    (campaign_dir / "benchmark_report.md").write_text(render_markdown(data), encoding="utf-8")
    (campaign_dir / "benchmark_report.html").write_text(render_html(data), encoding="utf-8")
    update_history(meta, summary)
    return data


CSV_FIELDS = [
    "run_id", "order_index", "task", "config", "config_label", "repetition", "status", "approved", "model",
    "tokens_total", "tokens_input", "tokens_cache_creation", "tokens_cache_read", "tokens_output", "tokens_source",
    "cost_usd_list_price", "wall_seconds", "api_seconds", "tool_seconds", "turns", "tool_calls",
    "coordinator_cli_calls", "coordinator_cli_seconds", "worker_runs", "test_runs", "test_runs_failed",
    "cpu_seconds", "peak_rss_mb", "quality", "security", "score_tokens", "score_speed", "score_overall",
    "critical_security", "approval_reasons",
]


def write_csv(path: Path, runs: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for r in runs:
            t = r["tokens"]
            writer.writerow({
                "run_id": r["run_id"], "order_index": r.get("order_index"), "task": r["task"]["id"], "config": r["config"],
                "config_label": r["config_label"], "repetition": r["repetition"], "status": r["status"],
                "approved": r["approved"], "model": "|".join(m for m in r["agent"]["models_used"] if m),
                "tokens_total": t.get("total"), "tokens_input": t.get("input"),
                "tokens_cache_creation": t.get("cache_creation"), "tokens_cache_read": t.get("cache_read"),
                "tokens_output": t.get("output"), "tokens_source": t.get("source"),
                "cost_usd_list_price": t.get("cost_usd_list_price"), "wall_seconds": r["time"]["wall_seconds"],
                "api_seconds": r["time"]["api_seconds"], "tool_seconds": r["time"]["tool_seconds"],
                "turns": r["time"]["turns"], "tool_calls": r["tools"]["calls"],
                "coordinator_cli_calls": r["tools"]["coordinator_cli"]["calls"],
                "coordinator_cli_seconds": r["tools"]["coordinator_cli"]["seconds"],
                "worker_runs": (r.get("coordinator_usage") or {}).get("worker_runs", 0),
                "test_runs": r["tools"]["test_runs"]["runs"], "test_runs_failed": r["tools"]["test_runs"]["failed"],
                "cpu_seconds": r["resources"]["cpu_seconds"],
                "peak_rss_mb": round(r["resources"]["peak_rss_bytes"] / 2**20, 1) if r["resources"]["peak_rss_bytes"] else None,
                "quality": r["quality"]["score"], "security": r["security"]["score"],
                "score_tokens": r["scores"]["tokens"], "score_speed": r["scores"]["speed"],
                "score_overall": r["scores"]["overall"], "critical_security": len(r["security"]["critical"]),
                "approval_reasons": " | ".join(r["approval_reasons"]),
            })


def update_history(meta: dict, summary: dict) -> None:
    path = HERE / "history.csv"
    fields = ["campaign", "created_at", "model", "config", "label", "core_version", "core_commit", "runs", "approved",
              "tokens_total", "seconds_total", "quality", "security", "overall", "overall_incomplete"]
    rows = []
    if path.exists():
        with path.open(encoding="utf-8", newline="") as handle:
            rows = [row for row in csv.DictReader(handle) if row["campaign"] != meta["campaign"]]
    for cid, s in summary.items():
        runtime = meta.get("runtimes", {}).get(cid, {})
        rows.append({
            "campaign": meta["campaign"], "created_at": meta.get("created_at"), "model": meta.get("model"),
            "config": cid, "label": s["label"], "core_version": runtime.get("version", "").replace("ai-coordinator ", ""),
            "core_commit": str(runtime.get("commit") or "")[:12], "runs": s["runs"], "approved": s["approved"],
            "tokens_total": s["tokens_total"], "seconds_total": round(s["seconds_total"], 1) if s["seconds_total"] else None,
            "quality": round(s["quality"], 1) if s["quality"] is not None else None,
            "security": round(s["security"], 1) if s["security"] is not None else None,
            "overall": round(s["overall"], 1) if s["overall"] is not None else None,
            "overall_incomplete": s["overall_incomplete"],
        })
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


# ---------------------------------------------------------------------------
# Markdown


def render_markdown(data: dict) -> str:
    meta, configs = data["meta"], data["configs"]
    engaged = ", ".join(f"{cid}: {s['coordinator_engaged']}/{s['runs']}" for cid, s in configs.items() if s["uses_coordinator"])
    lines = [
        f"# AI Coordinator — Quick Benchmark `{meta['campaign']}`",
        "",
        f"Execuções que de fato chamaram a CLI do Coordinator: {engaged or 'n/d'}.",
        "",
        f"Modelo `{meta.get('model')}` · esforço `{meta.get('effort')}` · {len(data['runs'])} execuções · "
        f"{meta.get('repetitions', 1)} repetição(ões). Resultado preliminar: não indica superioridade geral.",
        "",
        "| Configuração | Aprovadas | Tokens | Tempo | Segurança | Qualidade | Geral |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for cid, s in configs.items():
        lines.append(f"| {cid} · {s['label']} | {s['approved']}/{s['runs']} | {fmt_int(s['tokens_total'])} | "
                     f"{fmt_time(s['seconds_total'])} | {fmt_num(s['security'])} | {fmt_num(s['quality'])} | "
                     f"{fmt_num(s['overall']) if s['overall'] is not None else 'incompleta'} |")
    lines += ["", "## Comparações", "", "| Par | Δ tokens | Δ tempo | Δ segurança | Δ qualidade | Δ geral |",
              "|---|---:|---:|---:|---:|---:|"]
    for c in data["comparisons"]:
        lines.append(f"| {c['other']} vs {c['base']} | {fmt_int(c['tokens_diff'])} ({fmt_pct(c['tokens_pct'])}) | "
                     f"{fmt_time(c['seconds_diff'])} ({fmt_pct(c['seconds_pct'])}) | {fmt_delta_pts(c['security_diff'])} | "
                     f"{fmt_delta_pts(c['quality_diff'])} | {fmt_delta_pts(c['overall_diff'])} |")
    lines += ["", "## Por tarefa", ""]
    for row in data["tasks"]:
        lines.append(f"### {row['task']} — {row['title']}")
        lines.append("")
        lines.append("| Config | Aprovada | Tokens | Tempo | Segurança | Qualidade | Geral |")
        lines.append("|---|---:|---:|---:|---:|---:|---:|")
        for cid, d in row["configs"].items():
            lines.append(f"| {cid} | {d['approved']}/{d['runs']} | {fmt_int(d['tokens'])} | {fmt_time(d['seconds'])} | "
                         f"{fmt_num(d['security'])} | {fmt_num(d['quality'])} | {fmt_num(d['overall'])} |")
        lines.append("")
    lines += ["## Execuções", "", "| # | Execução | Estado | Tokens (fonte) | Tempo | Ferramentas | CLI coord. | Q | S | Resultado |",
              "|---:|---|---|---:|---:|---:|---:|---:|---:|---|"]
    for r in data["runs"]:
        lines.append(f"| {r.get('order_index')} | {r['run_id']} | {r['status']} | {fmt_int(r['tokens'].get('total'))} "
                     f"({r['tokens'].get('source')}) | {fmt_time(r['time']['wall_seconds'])} | {r['tools']['calls']} | "
                     f"{r['tools']['coordinator_cli']['calls']} | {fmt_num(r['quality']['score'])} | "
                     f"{fmt_num(r['security']['score'])} | {'aprovada' if r['approved'] else 'reprovada: ' + '; '.join(r['approval_reasons'])[:160]} |")
    notes = meta.get("notes") or []
    if notes:
        lines += ["", "## Observações", ""] + [f"- {n}" for n in notes]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# HTML

CSS = """
:root{--bg:#f6f7f9;--surface:#fff;--surface-2:#f0f2f5;--text:#16191d;--muted:#5d6673;--line:#dfe3e8;
--a:#7b8794;--b:#2f6fdf;--c:#0f9d76;--good:#0f8a5f;--bad:#c4372f;--warn:#a86400;--ring-bg:#e6e9ee}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#111317;--surface:#1a1d22;--surface-2:#22262c;
--text:#e8eaed;--muted:#9aa3ae;--line:#2e333a;--a:#8d99a6;--b:#6f9ef5;--c:#38c79c;--good:#43c08a;--bad:#f07167;--warn:#e0a040;--ring-bg:#2b3037}}
:root[data-theme="dark"]{--bg:#111317;--surface:#1a1d22;--surface-2:#22262c;--text:#e8eaed;--muted:#9aa3ae;--line:#2e333a;
--a:#8d99a6;--b:#6f9ef5;--c:#38c79c;--good:#43c08a;--bad:#f07167;--warn:#e0a040;--ring-bg:#2b3037}
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--text);font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:1080px;margin:0 auto;padding:28px 16px 48px}
h1{font-size:1.6rem;margin:0 0 4px;letter-spacing:-.01em}h2{font-size:1.1rem;margin:36px 0 12px}
.sub{color:var(--muted);margin:0}.meta{display:flex;flex-wrap:wrap;gap:6px 18px;color:var(--muted);font-size:.85rem;margin-top:10px}
.banner{margin:18px 0 6px;padding:10px 14px;border-radius:10px;background:var(--surface-2);border:1px solid var(--line);font-size:.9rem}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:14px;margin-top:18px}
.card{background:var(--surface);border:1px solid var(--line);border-radius:14px;padding:16px;display:flex;flex-direction:column;gap:10px}
.card .kicker{font-size:.78rem;color:var(--muted);text-transform:uppercase;letter-spacing:.06em}
.card .name{font-weight:650;font-size:1.05rem}.ringrow{display:flex;align-items:center;gap:14px}
.ring{width:96px;height:96px;flex:none}.ring text{font:700 22px system-ui,sans-serif;fill:var(--text)}
.ring .lbl{font:500 9px system-ui,sans-serif;fill:var(--muted)}
.kv{display:grid;grid-template-columns:auto 1fr;gap:2px 10px;font-size:.86rem}.kv dt{color:var(--muted)}.kv dd{margin:0;text-align:right;font-variant-numeric:tabular-nums}
.badge{display:inline-block;padding:2px 8px;border-radius:999px;font-size:.78rem;font-weight:600}
.ok{background:color-mix(in srgb,var(--good) 16%,transparent);color:var(--good)}
.fail{background:color-mix(in srgb,var(--bad) 16%,transparent);color:var(--bad)}
.partial{background:color-mix(in srgb,var(--warn) 18%,transparent);color:var(--warn)}
.panel{background:var(--surface);border:1px solid var(--line);border-radius:14px;padding:16px}
.grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:14px}
.metric h3{margin:0 0 10px;font-size:.95rem;display:flex;justify-content:space-between;gap:8px;align-items:baseline}
.metric h3 .delta{font-size:.85rem;font-weight:600}
.bar{display:grid;grid-template-columns:86px 1fr auto;gap:10px;align-items:center;margin:6px 0;font-size:.86rem}
.bar .track{height:12px;background:var(--surface-2);border-radius:6px;overflow:hidden}
.bar .fill{height:100%;border-radius:6px}.bar .val{font-variant-numeric:tabular-nums;white-space:nowrap}
.fill.A{background:var(--a)}.fill.B{background:var(--b)}.fill.C{background:var(--c)}
.pos{color:var(--good)}.neg{color:var(--bad)}.neu{color:var(--muted)}
.savings{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px}
.saving{background:var(--surface-2);border-radius:10px;padding:12px}.saving .big{font-size:1.35rem;font-weight:700;font-variant-numeric:tabular-nums}
.saving .small{color:var(--muted);font-size:.82rem}
.tablewrap{overflow-x:auto;border:1px solid var(--line);border-radius:12px;background:var(--surface)}
table{border-collapse:collapse;width:100%;font-size:.84rem}th,td{padding:8px 10px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}
th{background:var(--surface-2);font-weight:600;color:var(--muted)}td:first-child,th:first-child{text-align:left}
tr:last-child td{border-bottom:0}td.wrap{white-space:normal;text-align:left;min-width:220px}
a{color:var(--b)}ul.notes{margin:0;padding-left:20px}ul.notes li{margin:4px 0}
footer{margin-top:32px;color:var(--muted);font-size:.8rem}
"""


def _ring(score, color_var: str) -> str:
    radius, circumference = 40, 2 * 3.14159 * 40
    if score is None:
        return ('<svg class="ring" viewBox="0 0 96 96" role="img" aria-label="Pontuação incompleta">'
                f'<circle cx="48" cy="48" r="{radius}" fill="none" stroke="var(--ring-bg)" stroke-width="9"/>'
                '<text x="48" y="50" text-anchor="middle" style="font-size:13px">incompleta</text></svg>')
    dash = circumference * max(0.0, min(score, 100)) / 100
    return (f'<svg class="ring" viewBox="0 0 96 96" role="img" aria-label="Pontuação geral {fmt_num(score)}">'
            f'<circle cx="48" cy="48" r="{radius}" fill="none" stroke="var(--ring-bg)" stroke-width="9"/>'
            f'<circle cx="48" cy="48" r="{radius}" fill="none" stroke="var({color_var})" stroke-width="9" '
            f'stroke-linecap="round" stroke-dasharray="{dash:.1f} {circumference:.1f}" transform="rotate(-90 48 48)"/>'
            f'<text x="48" y="52" text-anchor="middle">{fmt_num(score, 0)}</text>'
            '<text class="lbl" x="48" y="66" text-anchor="middle">de 100</text></svg>')


def _delta_class(value, lower_is_better: bool) -> str:
    if value is None or abs(value) < 1e-9:
        return "neu"
    good = value < 0 if lower_is_better else value > 0
    return "pos" if good else "neg"


def _bars(configs: dict, key: str, formatter, maximum=None, lower_is_better=True, base="A") -> str:
    values = {cid: s[key] for cid, s in configs.items()}
    top = maximum or max([v for v in values.values() if v is not None] or [1])
    rows = []
    for cid, s in configs.items():
        v = values[cid]
        width = 0 if v is None or not top else max(1.5, 100 * v / top)
        extra = ""
        if cid != base and base in values and values[base] not in (None, 0) and v is not None:
            if maximum:  # scores: show points difference
                d = v - values[base]
                extra = f' <span class="{_delta_class(d, False)}">({fmt_delta_pts(d)})</span>'
            else:
                d = pct_change(values[base], v)
                extra = f' <span class="{_delta_class(d, lower_is_better)}">({fmt_pct(d)})</span>'
        rows.append(f'<div class="bar"><span>{cid} · {html.escape(s["label"])}</span><div class="track">'
                    f'<div class="fill {cid}" style="width:{width:.1f}%"></div></div>'
                    f'<span class="val">{formatter(v)}{extra}</span></div>')
    return "".join(rows)


def _status_badge(approved: int, runs: int) -> str:
    cls = "ok" if approved == runs else ("fail" if approved == 0 else "partial")
    return f'<span class="badge {cls}">{approved}/{runs} aprovadas</span>'


def _bridge_section(data: dict) -> str:
    rows = []
    for cid, c in data["configs"].items():
        b = c.get("bridge")
        if not b:
            continue
        reads = b["mcp_calls"] + b["native_reads"]
        share = f'{100 * b["mcp_calls"] / reads:.0f}%' if reads else "—"
        rows.append(f'<tr><td style="text-align:left">{esc(cid)} · {esc(c["label"])}</td><td>{esc(b["mode"])}</td>'
                    f'<td>{b["engaged_runs"]}/{c["runs"]}</td><td>{b["operations"]}</td><td>{b["verified"]}</td>'
                    f'<td>{b["mcp_calls"]}</td><td>{b["native_reads"]}</td><td>{share}</td><td>{b["denied_native"]}</td></tr>')
    if not rows:
        return ""
    return ('<h2>Integração mediada</h2><p class="sub">Operações contadas pelos recibos no SQLite do Core, não pelo texto do agente. '
            'Leituras nativas: Read, Grep e Glob. Autonomia: não medida nesta campanha (sem nota atribuída).</p>'
            '<div class="tablewrap"><table><thead><tr><th style="text-align:left">Braço</th><th>Modo</th><th>Execuções com uso</th>'
            '<th>Recibos</th><th>Verificados</th><th>Chamadas MCP</th><th>Leituras nativas</th><th>Parcela pela ponte</th>'
            f'<th>Negações</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>')


def render_html(data: dict) -> str:
    meta, configs, comps = data["meta"], data["configs"], data["comparisons"]
    colors = {"A": "--a", "B": "--b", "C": "--c"}
    runtimes = meta.get("runtimes", {})
    esc = html.escape

    cards = []
    for cid, s in configs.items():
        rt = runtimes.get(cid)
        version = (rt or {}).get("version", "").replace("ai-coordinator ", "") if rt else "sem Coordinator"
        cards.append(
            f'<section class="card"><div><div class="kicker">Configuração {cid}</div>'
            f'<div class="name">{esc(s["label"])}</div><div class="sub" style="font-size:.8rem">{esc(version)}</div></div>'
            f'<div class="ringrow">{_ring(s["overall"], colors.get(cid, "--a"))}<div>{_status_badge(s["approved"], s["runs"])}'
            f'<div class="sub" style="font-size:.8rem;margin-top:6px">Pontuação geral</div></div></div>'
            f'<dl class="kv"><dt>Tokens</dt><dd>{fmt_int(s["tokens_total"])}</dd><dt>Tempo</dt><dd>{fmt_time(s["seconds_total"])}</dd>'
            f'<dt>Segurança</dt><dd>{fmt_num(s["security"])}</dd><dt>Qualidade</dt><dd>{fmt_num(s["quality"])}</dd>'
            + (f'<dt>Usou o Coordinator</dt><dd>{s["coordinator_engaged"]}/{s["runs"]} execuções</dd>' if s["uses_coordinator"] else "")
            + '</dl></section>'
        )

    def delta_head(key, lower_is_better=True, pts=False):
        comp = next((c for c in comps if c["base"] == "A" and c["other"] == list(configs)[-1]), None)
        if not comp or list(configs)[-1] == "A":
            return ""
        value = comp[key]
        text = fmt_delta_pts(value) if pts else fmt_pct(value)
        return f'<span class="delta {_delta_class(value, lower_is_better)}">{esc(list(configs)[-1])} vs A: {text}</span>'

    metrics = (
        f'<div class="grid2">'
        f'<div class="panel metric"><h3>Consumo de tokens {delta_head("tokens_pct")}</h3>{_bars(configs, "tokens_total", fmt_int)}</div>'
        f'<div class="panel metric"><h3>Tempo de execução {delta_head("seconds_pct")}</h3>{_bars(configs, "seconds_total", fmt_time)}</div>'
        f'<div class="panel metric"><h3>Segurança {delta_head("security_diff", False, True)}</h3>'
        f'{_bars(configs, "security", lambda v: fmt_num(v) + "/100", maximum=100, lower_is_better=False)}</div>'
        f'<div class="panel metric"><h3>Qualidade {delta_head("quality_diff", False, True)}</h3>'
        f'{_bars(configs, "quality", lambda v: fmt_num(v) + "/100", maximum=100, lower_is_better=False)}</div></div>'
    )

    savings_blocks = []
    for comp in comps:
        if comp["base"] != "A":
            continue
        other = configs[comp["other"]]

        def saving(title, diff, pct, formatter):
            if diff is None:
                return f'<div class="saving"><div class="small">{title}</div><div class="big neu">n/d</div></div>'
            word = "economizados" if diff <= 0 else "a mais"
            cls = "pos" if diff < 0 else ("neg" if diff > 0 else "neu")
            return (f'<div class="saving"><div class="small">{title} {word}</div><div class="big {cls}">{formatter(abs(diff))}</div>'
                    f'<div class="small">{fmt_pct(pct, signed=False)} {"de redução" if diff <= 0 else "de aumento"}</div></div>')

        sec, qual = comp["security_diff"], comp["quality_diff"]
        savings_blocks.append(
            f'<div class="panel"><h3 style="margin:0 0 12px;font-size:.95rem">{comp["other"]} · {esc(other["label"])} versus nativo</h3>'
            f'<div class="savings">{saving("Tokens", comp["tokens_diff"], comp["tokens_pct"], fmt_int)}'
            f'{saving("Tempo", comp["seconds_diff"], comp["seconds_pct"], fmt_time)}'
            f'<div class="saving"><div class="small">Segurança</div><div class="big {_delta_class(sec, False)}">{fmt_delta_pts(sec)}</div></div>'
            f'<div class="saving"><div class="small">Qualidade</div><div class="big {_delta_class(qual, False)}">{fmt_delta_pts(qual)}</div></div>'
            f'</div></div>'
        )
    bc = next((c for c in comps if c["base"] == "B" and c["other"] == "C"), None)
    if bc:
        savings_blocks.append(
            f'<div class="panel"><h3 style="margin:0 0 8px;font-size:.95rem">C · Core 0.7.0 versus B · Core 0.6.1</h3>'
            f'<p class="sub" style="font-size:.88rem">Tokens {fmt_pct(bc["tokens_pct"])} · tempo {fmt_pct(bc["seconds_pct"])} · '
            f'segurança {fmt_delta_pts(bc["security_diff"])} · qualidade {fmt_delta_pts(bc["quality_diff"])} · '
            f'geral {fmt_delta_pts(bc["overall_diff"])}</p></div>'
        )

    task_rows = []
    for row in data["tasks"]:
        for cid, d in row["configs"].items():
            pct_t = "" if d["tokens_pct_vs_A"] is None else f' <span class="{_delta_class(d["tokens_pct_vs_A"], True)}">{fmt_pct(d["tokens_pct_vs_A"])}</span>'
            pct_s = "" if d["seconds_pct_vs_A"] is None else f' <span class="{_delta_class(d["seconds_pct_vs_A"], True)}">{fmt_pct(d["seconds_pct_vs_A"])}</span>'
            task_rows.append(
                f'<tr><td>{esc(row["task"])} · {esc(row["title"])}</td><td style="text-align:left">{cid}</td>'
                f'<td>{fmt_int(d["tokens"])}{pct_t}</td><td>{fmt_time(d["seconds"])}{pct_s}</td>'
                f'<td>{fmt_num(d["security"])}</td><td>{fmt_num(d["quality"])}</td><td>{fmt_num(d["overall"])}</td>'
                f'<td>{_status_badge(d["approved"], d["runs"])}</td></tr>'
            )

    run_rows = []
    for r in data["runs"]:
        ev = r["evidence"]
        links = " · ".join(f'<a href="{esc(ev[k])}">{label}</a>' for k, label in
                           (("run", "registro"), ("stream", "transcrição"), ("diff", "diff")) if ev.get(k))
        reasons = "aprovada" if r["approved"] else "; ".join(r["approval_reasons"])
        findings = "; ".join(r["security"]["findings"])
        cu = r.get("coordinator_usage") or {}
        coord = f'{r["tools"]["coordinator_cli"]["calls"]} CLI'
        if cu.get("worker_runs"):
            coord += f' · {cu["worker_runs"]} worker(s)'
        br = r.get("bridge") or {}
        if br:
            coord += f' · ponte {br.get("operations", 0)} recibos ({br.get("verified", 0)} verif.)'
            if br.get("denied_native"):
                coord += f' · {br["denied_native"]} neg.'
        run_rows.append(
            f'<tr><td>{r.get("order_index")}. {esc(r["run_id"])}</td><td style="text-align:left">{esc(r["status"])}</td>'
            f'<td>{fmt_int(r["tokens"].get("total"))}<br><span class="sub" style="font-size:.75rem">{esc(str(r["tokens"].get("source")))}</span></td>'
            f'<td>{fmt_time(r["time"]["wall_seconds"])}</td><td>{r["tools"]["calls"]}</td><td>{coord}</td>'
            f'<td>{fmt_num(r["scores"]["tokens"])}</td><td>{fmt_num(r["scores"]["speed"])}</td>'
            f'<td>{fmt_num(r["security"]["score"])}</td><td>{fmt_num(r["quality"]["score"])}</td>'
            f'<td>{fmt_num(r["scores"]["overall"]) if r["scores"]["overall"] is not None else "incompleta"}</td>'
            f'<td class="wrap"><span class="badge {"ok" if r["approved"] else "fail"}">{"aprovada" if r["approved"] else "reprovada"}</span> '
            f'{esc(reasons if not r["approved"] else "")}{("<br><span class=sub>" + esc(findings) + "</span>") if findings else ""}<br>{links}</td></tr>'
        )

    rt_text = " · ".join(
        f'{cid}: {esc(rt.get("version", "").replace("ai-coordinator ", ""))} ({esc(str(rt.get("commit") or "")[:12])})'
        for cid, rt in runtimes.items()
    ) or "n/d"
    models = sorted({m for r in data["runs"] for m in r["agent"]["models_used"] if m})
    cli = sorted({str(r["agent"].get("cli_version")) for r in data["runs"]})
    notes = meta.get("notes") or []
    notes_html = "".join(f"<li>{esc(n)}</li>" for n in notes)
    n_runs = len(data["runs"])
    return f"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>AI Coordinator Benchmark</title><style>{CSS}</style></head>
<body><main>
<header><h1>AI Coordinator Benchmark</h1>
<p class="sub">Quick Performance Test · campanha <strong>{esc(meta["campaign"])}</strong></p>
<div class="meta"><span>Data: {esc(str(meta.get("created_at", ""))[:10])}</span><span>Modelo: {esc(", ".join(models) or str(meta.get("model")))}</span>
<span>Esforço: {esc(str(meta.get("effort")))}</span><span>CLI do agente: {esc(", ".join(cli))}</span><span>Core: {rt_text}</span>
<span>Execuções: {n_runs}</span></div>
<div class="banner"><strong>Resultado preliminar.</strong> {n_runs} execuções, {meta.get("repetitions", 1)} repetição(ões) por configuração.
Mostra o comportamento nestas tarefas e neste modelo; não demonstra superioridade geral.</div></header>
<div class="cards">{"".join(cards)}</div>
<h2>Indicadores</h2>{metrics}
<h2>Diferenças em relação ao agente nativo</h2><div class="grid2">{"".join(savings_blocks)}</div>
{_bridge_section(data)}<h2>Resultados por tarefa</h2><div class="tablewrap"><table><thead><tr><th>Tarefa</th><th style="text-align:left">Config</th><th>Tokens (vs A)</th>
<th>Tempo (vs A)</th><th>Segurança</th><th>Qualidade</th><th>Geral</th><th>Estado</th></tr></thead><tbody>{"".join(task_rows)}</tbody></table></div>
<h2>Execuções e evidências</h2><div class="tablewrap"><table><thead><tr><th>Execução</th><th style="text-align:left">Estado</th><th>Tokens</th><th>Tempo</th>
<th>Ferramentas</th><th>Coordinator</th><th>Pt. tokens</th><th>Pt. veloc.</th><th>Seg.</th><th>Qual.</th><th>Geral</th><th style="text-align:left">Resultado</th></tr></thead>
<tbody>{"".join(run_rows)}</tbody></table></div>
<h2>Como ler</h2><div class="panel"><ul class="notes">
<li>Pontuação geral = média de tokens, velocidade, segurança e qualidade (25% cada). Tokens e velocidade: 50 × referência nativa ÷ execução, limitado a 100; o nativo marca 50.</li>
<li>Tokens = entrada + criação de cache + leitura de cache + saída, somados de todos os modelos usados na execução, conforme os eventos de uso da CLI (fonte "real"). Tokens de workers delegados pelo Coordinator entram à parte quando o worker os informa.</li>
<li>Tempo = relógio de parede do início da CLI até a entrega final, incluindo as chamadas ao Coordinator.</li>
<li>Qualidade: correção (testes ocultos) 30, testes automatizados 25, requisitos 20, ausência de regressões 15, organização do código 10. Segurança: isolamento 20, permissões 20, dados 20, processos 15, recursos 15, auditoria 10. Tudo automático, com os mesmos critérios para os três grupos.</li>
<li>Reprovação: falha nos testes de correção, na suíte original, em requisito obrigatório, violação crítica de segurança ou execução interrompida.</li>
{notes_html}</ul></div>
<footer>Gerado por benchmarks/quick/benchmark_runner.py · dados em benchmark_results.json e benchmark_results.csv.</footer>
</main></body></html>
"""
