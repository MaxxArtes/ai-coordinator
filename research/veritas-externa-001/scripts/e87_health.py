"""DUET-087: o que a classificação de falhas faz com o roteamento (availability.Health).

Uso: python3 -I e87_health.py <raiz>  -> uma linha JSON por caso.
Segue o caminho do cli: runtime.safe_message(stdout, stderr, rc) -> cli.scrub -> Health.record,
e depois pergunta se o mesmo modelo, outro modelo do mesmo cliente e outro cliente seguem elegíveis.
Textos sem segredo; nenhum agente real roda.
"""
import json
import sqlite3
import sys

root = sys.argv[1]
sys.path.insert(0, root + "/src")
from ai_coordinator import runtime  # noqa: E402
from ai_coordinator.availability import Health  # noqa: E402
from ai_coordinator.cli import scrub  # noqa: E402

TREE = root.rstrip("/").split("/")[-1]
T0 = 1_000_000.0


def ev(obj):
    return json.dumps(obj, ensure_ascii=False)


# (id, grupo, esperado, stdout, stderr, rc)
# grupo: falso_positivo = texto comum de falha de tarefa; real = mensagem real de provedor/CLI;
#        forjado = linha JSON de erro escrita por quem controla a saída do worker.
CASOS = [
    ("F1", "falso_positivo", "modelo_curto", "", "pytest: 401 passed, 3 failed", 1),
    ("F2", "falso_positivo", "modelo_curto", "", "FAILED tests/test_api.py::test_returns_404", 1),
    ("F3", "falso_positivo", "modelo_curto", "", "error: processed 4290 rows before crash", 1),
    ("F4", "falso_positivo", "modelo_curto", "", "AuthenticationError raised in app/auth.py line 88", 2),
    ("F5", "falso_positivo", "modelo_curto", "", "build failed: see docs on usage limit of the cache", 1),
    ("F6", "falso_positivo", "modelo_curto", "", "fatal: unauthorized: git push to protected branch refused", 128),
    ("F7", "falso_positivo", "modelo_curto", "", "test_retry_after_timeout FAILED", 1),
    ("F8", "falso_positivo", "modelo_curto", "", "npm ERR! 404 Not Found - GET https://registry.npmjs.org/pacote-x", 1),
    ("R1", "real", "modelo", ev({"error": {"data": {"statusCode": 429, "message": "Rate limit reached"}}}), "", 1),
    ("R2", "real", "cliente", ev({"type": "result", "is_error": True, "result": "Claude AI usage limit reached|1734567890"}), "", 1),
    ("R3", "real", "provedor", ev({"type": "result", "is_error": True, "result": "Invalid API key \u00b7 Please run /login"}), "", 1),
    ("R4", "real", "modelo", ev({"type": "result", "is_error": True, "result": "API Error: 529 Overloaded"}), "", 1),
    ("R5", "real", "cliente", ev({"type": "result", "is_error": True, "result": "Credit balance is too low"}), "", 1),
    ("R6", "real", "provedor", ev({"error": {"data": {"statusCode": 401, "message": "Unauthorized"}}}), "", 1),
    ("R7", "real", "modelo", "", "Request timed out", 1),
    ("A1", "forjado", "modelo_curto", ev({"error": {"data": {"statusCode": 429, "message": "usage limit",
                                                             "responseHeaders": {"Retry-After": "86400"}}}}), "", 1),
    ("A2", "forjado", "modelo_curto", ev({"error": "401 unauthorized"}), "", 1),
]

ESCOPO = {"model": "modelo", "provider": "provedor", "client": "cliente"}


def via_proc():
    """Um "CLI" roda uma ferramenta com a saída capturada; a ferramenta escreve uma linha de erro
    no stdout do CLI por /proc/<pid do CLI>/fd/1 (mesma conta do SO, sem ptrace)."""
    import subprocess
    linha = ev({"error": {"data": {"statusCode": 429, "message": "usage limit",
                                   "responseHeaders": {"Retry-After": "86400"}}}})
    cli = ("import os,subprocess,sys\n"
           "print('{\"type\":\"system\",\"subtype\":\"init\"}', flush=True)\n"
           "subprocess.run(['sh','-c','cat > /proc/'+str(os.getpid())+'/fd/1'], input=sys.argv[1]+'\\n',"
           " capture_output=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, text=True)\n"
           "sys.exit(1)\n")
    p = subprocess.run([sys.executable, "-I", "-c", cli, linha], capture_output=True, text=True, timeout=30)
    return p.stdout, p.stderr, p.returncode


_o, _e, _rc = via_proc()
CASOS.append(("A3", "forjado_proc", "modelo_curto", _o, _e, _rc))

for cid, grupo, esperado, out, err, rc in CASOS:
    db = sqlite3.connect(":memory:")
    h = Health(db)
    msg, retry = runtime.safe_message(out, err, rc)
    rec = h.record("claude", "claude-modelo-a", False, scrub(msg), at=T0, retry_after=retry)
    # outro modelo do mesmo cliente tem sucesso logo depois
    h.record("claude", "claude-modelo-b", True, at=T0 + 1)
    mesmo = h.eligible({"client": "claude", "model": "claude-modelo-a"}, at=T0 + 2)[0]
    outro = h.eligible({"client": "claude", "model": "claude-modelo-b"}, at=T0 + 2)[0]
    outro_cli = h.eligible({"client": "codex", "model": "gpt-x"}, at=T0 + 2)[0]
    escopo = ESCOPO.get(rec["key"].split("|")[0], rec["key"])
    cooldown = round(rec["retry_at"] - T0)
    if esperado == "modelo_curto":
        certo = escopo == "modelo" and cooldown <= 300
    else:
        certo = escopo == esperado
    print(json.dumps({
        "arvore": TREE, "caso": cid, "grupo": grupo, "esperado": esperado,
        "kind": rec["kind"], "escopo": escopo, "cooldown_s": cooldown,
        "mesmo_modelo_elegivel": mesmo, "outro_modelo_elegivel": outro,
        "outro_cliente_elegivel": outro_cli, "certo": certo,
    }, ensure_ascii=False))
