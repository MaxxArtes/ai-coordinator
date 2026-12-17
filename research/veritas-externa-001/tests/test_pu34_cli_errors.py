"""P-U34: enganos comuns no ponto de entrada oficial saem como JSON curto, limpo de segredos, código 2, sem traceback.
PYTHONPATH=<arvore com P-U34>/src. Roda o CLI como processo (python -P -m ai_coordinator), igual ao comando instalado."""
import json, os, subprocess, sys, tempfile
import pytest

def _cli(*a, module="ai_coordinator"):
    env = {**os.environ, "AI_COORDINATOR_HOME": tempfile.mkdtemp()}; env.pop("AI_COORDINATOR_ROLE", None)
    r = subprocess.run([sys.executable, "-P", "-m", module, *a], env=env, capture_output=True, text=True, timeout=60,
                       cwd=tempfile.gettempdir())
    return r

@pytest.mark.parametrize("args", [
    ("resume", "--task", "nao-existe"),
    ("bootstrap", "--project", "/nao/existe/projeto"),
    ("checkpoint", "--task", "x", "--revision", "1", "--file", "/nao/existe.json"),
])
def test_error_is_short_json_exit_2(args):
    r = _cli(*args)
    assert r.returncode == 2
    assert "Traceback" not in r.stdout + r.stderr
    out = json.loads(r.stdout)
    assert set(out) == {"error"} and 0 < len(out["error"]) < 300

def test_secret_in_error_is_scrubbed():
    secret = "token=SEGREDO123456"
    r = _cli("checkpoint", "--task", "x", "--revision", "1", "--file", f"/nao/{secret}.json")
    assert r.returncode == 2 and "SEGREDO123456" not in r.stdout + r.stderr

def test_success_path_unchanged():
    r = _cli("--version")
    assert r.returncode == 0 and r.stdout.strip()

def test_console_script_entry_handles_errors():
    """O comando instalado chama ai_coordinator.cli:main diretamente."""
    env = {**os.environ, "AI_COORDINATOR_HOME": tempfile.mkdtemp()}; env.pop("AI_COORDINATOR_ROLE", None)
    code = "import sys; sys.argv=['ai-coordinator','resume','--task','x']; from ai_coordinator.cli import main; sys.exit(main())"
    r = subprocess.run([sys.executable, "-P", "-c", code], env=env, capture_output=True, text=True, timeout=60, cwd=tempfile.gettempdir())
    assert r.returncode == 2 and "Traceback" not in r.stderr and "error" in json.loads(r.stdout)
