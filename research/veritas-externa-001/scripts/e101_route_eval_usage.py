"""DUET-101: uso informado pelo worker e avaliação de rotas (runtime.usage, aggregate_usage, validate_output, benchmark_report).
R1 runtime.usage/aggregate_usage com custo e tokens NaN, infinitos, negativos ou booleanos.
R2 benchmark_report: dois candidatos com a mesma nota; quem fica em primeiro quando um custo é NaN ou negativo.
R3 validate_output em formato json: NaN, Infinity e chave repetida.
R4 ponta a ponta pelo run_worker real com opencode de mentira que informa custo NaN.
Sem rede; nenhum CLI real. Uso: python3 -I -B e101_route_eval_usage.py <raiz> [rotulo]"""
import json, math, sys, tempfile
from pathlib import Path
root = sys.argv[1].rstrip("/")
LABEL = sys.argv[2] if len(sys.argv) > 2 else root.split("/")[-1]
sys.path.insert(0, root + "/src")
from ai_coordinator import cli, runtime  # noqa: E402
from ai_coordinator.storage import Store  # noqa: E402

def show(v):
    if isinstance(v, float) and not math.isfinite(v):
        return str(v)
    return v

def out(**k):
    print(json.dumps({"arvore": LABEL, **{a: show(b) for a, b in k.items()}}, ensure_ascii=False))

def step(cost, tokens=10):
    return json.dumps({"type": "step_finish", "part": {"tokens": {"total": tokens}, "cost": cost, "reason": "stop"}}, allow_nan=True)

# R1
for caso, lines in (
    ("opencode_custo_nan", [step(float("nan"))]),
    ("opencode_custo_negativo", [step(-5.0)]),
    ("opencode_custo_inf", [step(float("inf"))]),
    ("opencode_tokens_bool", [step(0.01, True)]),
    ("opencode_tokens_negativos", [step(0.01, -1000)]),
    ("opencode_controle", [step(0.01, 10), step(0.02, 20)]),
):
    u = runtime.usage("opencode", "\n".join(lines))
    a = runtime.aggregate_usage([{"usage": u}, {"usage": {"total_tokens": 5, "cost": 0.001}}])
    out(rodada="R1", caso=caso, usage_cost=u.get("cost"), usage_tokens=u.get("total_tokens"), agregado_cost=a.get("cost"),
        agregado_tokens=a.get("total_tokens"), status=a.get("accounting_status"))
for caso, usage in (("claude_custo_nan", {"total_tokens": 10, "cost": float("nan")}), ("claude_custo_negativo", {"total_tokens": 10, "cost": -3}),
                    ("claude_controle", {"total_tokens": 10, "cost": 0.01})):
    u = runtime.usage("claude", json.dumps({"result": "ok", "usage": usage}, allow_nan=True))
    a = runtime.aggregate_usage([{"usage": u}])
    out(rodada="R1", caso=caso, usage_cost=u.get("cost"), agregado_cost=a.get("cost"), status=a.get("accounting_status"))

# R2
tmp = Path(tempfile.mkdtemp(prefix="e101_"))
def ranking(caso, rows):
    rep = {"schema_version": 1, "benchmark_id": "e101", "results": rows}
    src = tmp / f"{caso}.json"; src.write_text(json.dumps(rep, allow_nan=True))
    try:
        cli.benchmark_report(str(src), str(tmp / f"{caso}.md"))
    except ValueError as e:
        out(rodada="R2", caso=caso, recusado=str(e)); return
    md = (tmp / f"{caso}.md").read_text().splitlines()
    rows_md = [l for l in md if l.startswith("| ") and not l.startswith("| Cliente")]
    out(rodada="R2", caso=caso, primeiro=rows_md[0].split("|")[1].strip(), linhas=[r[:90] for r in rows_md])
def row(cand, cost, score=4, el=1.0, tokens=100):
    return {"candidate": cand, "case_id": "c1", "quality_score": score, "elapsed_seconds": el, "usage": {"total_tokens": tokens, "cost": cost}}
ranking("controle_mais_barato_primeiro", [row("caro/x", 0.05), row("barato/y", 0.01)])
ranking("custo_negativo_passa_na_frente", [row("honesto/x", 0.01), row("negativo/y", -1.0)])
ranking("custo_nan_depois", [row("honesto/x", 0.01), row("nan/y", float("nan"))])
ranking("custo_nan_antes", [row("nan/y", float("nan")), row("honesto/x", 0.01)])
ranking("custo_nan_tres", [row("caro/z", 0.05), row("nan/y", float("nan")), row("barato/x", 0.01)])
ranking("tempo_negativo", [row("honesto/x", 0.01, el=2.0), row("tempo/y", 0.01, el=-50.0)])
ranking("tokens_bool", [row("honesto/x", 0.01, tokens=100), row("bool/y", 0.01, tokens=True)])

# R3
for caso, body, keys in (("json_nan", '{"nota": NaN}', []), ("json_infinity", '{"limite": Infinity}', []),
                         ("json_chave_repetida", '{"aprovado": true, "aprovado": false}', ["aprovado"]),
                         ("json_controle", '{"aprovado": true}', ["aprovado"])):
    try:
        r = runtime.validate_output(body, {"response_format": "json", "required_keys": keys}, {})
        try:
            json.loads(r, parse_constant=lambda c: (_ for _ in ()).throw(ValueError(c))); estrito = True
        except ValueError:
            estrito = False
        out(rodada="R3", caso=caso, resultado="aceito", saida=r, json_estrito=estrito)
    except ValueError as e:
        out(rodada="R3", caso=caso, resultado="recusado", erro=str(e))

# R4
base = Path(tempfile.mkdtemp(prefix="e101r4_")).resolve()
project = base / "project"; project.mkdir()
store = Store(root=base / "coord")
for caso, cost in (("E2E_custo_nan", "float('nan')"), ("E2E_controle", "0.002")):
    worker = base / f"fake_{caso}.py"
    worker.write_text("import json,sys\nprint(json.dumps({'type':'text','part':{'text':'resposta ok'}}))\n"
                      f"print(json.dumps({{'type':'step_finish','part':{{'tokens':{{'total':12}},'cost':{cost},'reason':'stop'}}}}))\n", encoding="utf-8")
    task = store.new(goal="DUET-101 " + caso, project=str(project))
    inp = base / f"in_{caso}.md"; inp.write_text("Resuma.", encoding="utf-8")
    cfg = {"limits": {"input_chars": 5000, "output_chars": 5000, "worker_calls_per_task": 5, "attempts_per_run": 1,
                      "timeout_seconds": 30, "max_memory_bytes": 512 * 1024 * 1024, "max_processes": 16},
           "security": {}, "availability": {"enabled": False, "opencode_cli_major": 2},
           "routes": {"general": {"candidates": [{"client": "opencode", "model": "openai/m-e101"}]}},
           "launchers": {"opencode": [sys.executable, str(worker)]}}
    res = cli.run_worker(store=store, config=cfg, ident=task["id"], category="general", input_file=str(inp))
    u = res.get("usage") or {}
    out(rodada="R4", caso=caso, status=res.get("status"), cost=u.get("cost"), tokens=u.get("total_tokens"),
        contabilidade=u.get("accounting_status"))
