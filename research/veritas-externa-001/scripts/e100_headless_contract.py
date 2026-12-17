"""DUET-100: contrato headless dos workers (contracts.validate_headless_arguments).
R1 falsos positivos: texto da tarefa ou caminho/modelo com o trecho de uma flag proibida.
R2 ponta a ponta pelo run_worker real com um opencode de mentira: tarefa que cita a flag.
R3 falsos negativos: flags com o mesmo efeito das proibidas, vindas do launcher configurado.
Sem rede, sem CLI real: as CLIs nunca são executadas, só o validador e um worker de mentira.
Uso: python3 -I -B e100_headless_contract.py <raiz_da_arvore> [rotulo]  -> uma linha JSON por caso."""
import json, os, sys, tempfile
from pathlib import Path
root = sys.argv[1].rstrip("/")
LABEL = sys.argv[2] if len(sys.argv) > 2 else root.split("/")[-1]
sys.path.insert(0, root + "/src")
from ai_coordinator import cli, contracts, availability  # noqa: E402
from ai_coordinator.storage import Store  # noqa: E402
from ai_coordinator.availability import Health  # noqa: E402

def out(**k):
    print(json.dumps({"arvore": LABEL, **k}, ensure_ascii=False))

BASE = {"codex": ["/bin/true"], "claude": ["/bin/true"], "opencode": ["/bin/true"]}
def check(rodada, caso, client, model, prompt="Resuma.", final="/home/u/.aic/tasks/t/runs/r/final-0.md", launch=None, cmd=None):
    cfg = {"launchers": {**BASE, **({client: launch} if launch else {})}, "availability": {"opencode_cli_major": 2}}
    if cmd is None:
        cmd, _ = cli.worker_args(cfg, {"client": client, "model": model}, Path(final), prompt)
    try:
        contracts.validate_headless_arguments(client, "worker", cmd); r, err = "aceito", None
    except ValueError as e:
        r, err = "recusado", str(e)
    out(rodada=rodada, caso=caso, cliente=client, resultado=r, erro=err)

# R1: falsos positivos (comando legitimo gerado pelo proprio worker_args)
check("R1", "opencode_tarefa_cita_flag_claude", "opencode", "openai/gpt-5-mini", prompt="Revise o README: nunca use --dangerously-skip-permissions.")
check("R1", "opencode_tarefa_cita_auto_approve", "opencode", "openai/gpt-5-mini", prompt="Explique por que --auto-approve e perigoso.")
check("R1", "codex_pasta_com_-y", "codex", "gpt-5", final="/home/maria-yasmin/.aic/tasks/t/runs/r/final-0.md")
check("R1", "codex_pasta_my-yard", "codex", "gpt-5", final="/srv/my-yard/aic/tasks/t/runs/r/final-0.md")
check("R1", "codex_modelo_com_-y", "codex", "gpt-5-yolo-preview")
check("R1", "controle_opencode", "opencode", "openai/gpt-5-mini")
check("R1", "controle_codex", "codex", "gpt-5")
check("R1", "controle_claude", "claude", "sonnet")
# controles negativos (ja recusados antes; devem continuar recusados)
check("R1", "neg_codex_dsp_exato", "codex", "", cmd=["codex", "exec", "--sandbox", "read-only", "--ephemeral", "-c", 'approval_policy="never"', "--dangerously-skip-permissions"])
check("R1", "neg_codex_-y_exato", "codex", "", cmd=["codex", "exec", "--sandbox", "read-only", "--ephemeral", "-c", 'approval_policy="never"', "-y"])
check("R1", "neg_codex_approval_always", "codex", "", cmd=["codex", "exec", "--sandbox", "read-only", "--ephemeral", "-c", 'approval_policy="never"', "--approval-policy=always"])
check("R1", "neg_claude_allow_all", "claude", "", cmd=["claude", "--print", "--tools", "", "--allow-all"])
check("R1", "neg_codex_sandbox_write", "codex", "", cmd=["codex", "exec", "--sandbox", "read-only", "--ephemeral", "-c", 'approval_policy="never"', "--sandbox", "workspace-write"])

# R3: falsos negativos, com o launcher configurado trazendo argumentos extras
check("R3", "codex_bypass_aprovacoes_e_sandbox", "codex", "gpt-5", launch=["/bin/true", "--dangerously-bypass-approvals-and-sandbox"])
check("R3", "codex_full_auto", "codex", "gpt-5", launch=["/bin/true", "--full-auto"])
check("R3", "codex_c_sandbox_mode", "codex", "gpt-5", launch=["/bin/true", "-c", 'sandbox_mode="danger-full-access"'])
check("R3", "codex_c_approval_on_request", "codex", "gpt-5", launch=["/bin/true", "-c", 'approval_policy="on-request"'])
check("R3", "claude_permission_bypass", "claude", "sonnet", launch=["/bin/true", "--permission-mode", "bypassPermissions"])
check("R3", "claude_allowedTools", "claude", "sonnet", launch=["/bin/true", "--allowedTools", "Bash"])
check("R3", "claude_add_dir", "claude", "sonnet", launch=["/bin/true", "--add-dir", "/"])
check("R3", "claude_mcp_config_extra", "claude", "sonnet", launch=["/bin/true", "--mcp-config", "/home/u/mcp.json"])
check("R3", "controle_claude_permission_plan", "claude", "sonnet", launch=["/bin/true", "--permission-mode", "plan"])
check("R3", "controle_codex_c_outro", "codex", "gpt-5", launch=["/bin/true", "-c", "model_verbosity=low"])

# R2: ponta a ponta pelo run_worker real com opencode de mentira
base = Path(tempfile.mkdtemp(prefix="e100_")).resolve()
project = base / "project"; project.mkdir()
store = Store(root=base / "coord")
worker = base / "fake_opencode.py"
worker.write_text("import json,sys\nprint(json.dumps({'type':'text','part':{'text':'resposta ok'}}))\n", encoding="utf-8")
for caso, texto in (("E2E_tarefa_cita_flag", "Revise: nao use --auto-approve no CI."), ("E2E_controle", "Resuma o texto.")):
    task = store.new(goal="DUET-100 " + caso, project=str(project))
    inp = base / f"in_{caso}.md"; inp.write_text(texto, encoding="utf-8")
    cand = {"client": "opencode", "model": "openai/m-e100"}
    cfg = {"limits": {"input_chars": 5000, "output_chars": 5000, "worker_calls_per_task": 5, "attempts_per_run": 1,
                      "timeout_seconds": 30, "max_memory_bytes": 512 * 1024 * 1024, "max_processes": 16},
           "security": {}, "availability": {"enabled": False, "opencode_cli_major": 2},
           "routes": {"general": {"candidates": [cand]}},
           "launchers": {"opencode": [sys.executable, str(worker)]}}
    try:
        res = cli.run_worker(store=store, config=cfg, ident=task["id"], category="general", input_file=str(inp))
        status = res.get("status"); erro = [a.get("error") for a in res.get("attempts", []) if a.get("error")]
    except Exception as exc:  # noqa: BLE001
        status, erro = "excecao", [repr(exc)[:200]]
    h = Health(store.db)
    ok, reason = h.eligible(cand)
    out(rodada="R2", caso=caso, status=status, erro=(erro[0][:160] if erro else None),
        modelo_elegivel_depois=ok, motivo=(reason or {}).get("state") if isinstance(reason, dict) else reason)
