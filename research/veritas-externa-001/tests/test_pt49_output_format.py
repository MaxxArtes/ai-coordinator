"""P-T49: saída compacta quando o agente lê por pipe, indentada no terminal, mesmo JSON nos dois.
Rodar com PYTHONPATH=<arvore>/src (a árvore é lida de PYTHONPATH)."""
import json, os, pty, subprocess, sys
import pytest

def run(args, env_extra=None, tty=False, tmp=None):
    env = {**os.environ, **(env_extra or {})}
    env.pop("AI_COORDINATOR_OUTPUT", None) if not env_extra or "AI_COORDINATOR_OUTPUT" not in env_extra else None
    cmd = [sys.executable, "-m", "ai_coordinator", "--root", str(tmp / "root"), *args]
    if not tty:
        return subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=60).stdout
    master, slave = pty.openpty()
    p = subprocess.Popen(cmd, stdout=slave, stderr=subprocess.DEVNULL, env=env)
    os.close(slave); chunks = []
    while True:
        try:
            b = os.read(master, 65536)
        except OSError:
            break
        if not b:
            break
        chunks.append(b)
    p.wait(timeout=60); os.close(master)
    return b"".join(chunks).decode().replace("\r\n", "\n")

def test_pipe_is_compact_and_same_json(tmp_path):
    out = run(["routes"], tmp=tmp_path)
    pretty = run(["routes"], {"AI_COORDINATOR_OUTPUT": "pretty"}, tmp=tmp_path)
    assert out.strip().count("\n") == 0, "por pipe a saida deveria ser uma linha compacta"
    assert "\n  " in pretty
    assert json.loads(out) == json.loads(pretty)

def test_terminal_stays_pretty(tmp_path):
    out = run(["routes"], tty=True, tmp=tmp_path)
    assert "\n  " in out and json.loads(out)

def test_env_forces_compact_in_terminal(tmp_path):
    out = run(["routes"], {"AI_COORDINATOR_OUTPUT": "compact"}, tty=True, tmp=tmp_path)
    assert out.strip().count("\n") == 0 and json.loads(out)

def test_task_commands_parse_in_both_modes(tmp_path):
    proj = tmp_path / "proj"; proj.mkdir()
    t = json.loads(run(["new", "--project", str(proj), "--goal", "objetivo"], tmp=tmp_path))
    for mode in ("compact", "pretty"):
        b = json.loads(run(["bootstrap", "--project", str(proj)], {"AI_COORDINATOR_OUTPUT": mode}, tmp=tmp_path))
        r = json.loads(run(["resume", "--task", t["id"]], {"AI_COORDINATOR_OUTPUT": mode}, tmp=tmp_path))
        assert r["task"]["id"] == t["id"] and b["active_tasks"][0]["id"] == t["id"]
