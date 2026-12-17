"""P-E63: abrir o Store e rodar um comando comum nao carrega urllib/http/email nem tomllib.
Quem precisa deles (servico remoto de memoria, marcador .ai-memory.toml) continua funcionando."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SRC = str(Path(__import__("ai_coordinator").__file__).resolve().parents[1])

PROBE = r'''
import sys, json
sys.argv = ["ai-coordinator", "context", "--project", sys.argv[1]]
import ai_coordinator.cli as c
try:
    c.main()
except SystemExit:
    pass
heavy = sorted(m for m in sys.modules if m.split(".")[0] in ("urllib", "http", "email", "tomllib") and m not in ("urllib", "urllib.parse"))
# No Python 3.11 e 3.12 o pathlib importa urllib.parse (e o pacote urllib) ao carregar; isso nao e rede.
print(json.dumps(heavy))
'''


def _run(tmp_path, code, *args):
    env = {**os.environ, "PYTHONPATH": SRC, "AI_COORDINATOR_HOME": str(tmp_path / "home")}
    p = subprocess.run([sys.executable, "-c", code, *args], capture_output=True, text=True, env=env, cwd=tmp_path, timeout=60)
    assert p.returncode == 0, p.stderr[-500:]
    return p.stdout.strip().splitlines()


def test_context_does_not_load_network_or_toml_modules(tmp_path):
    proj = tmp_path / "proj"; proj.mkdir()
    heavy = json.loads(_run(tmp_path, PROBE, str(proj))[-1])
    assert heavy == [], heavy


def test_scope_with_marker_still_reads_toml(tmp_path):
    from ai_coordinator import cli
    proj = tmp_path / "p"; proj.mkdir()
    (proj / ".ai-memory.toml").write_text('workspace = "w1"\nproject = "p1"\n', encoding="utf-8")
    got = cli.scope(str(proj))
    assert got["workspace"] == "w1" and got["project"] == "p1"


def test_remote_memory_query_still_uses_urlopen(monkeypatch):
    import urllib.request
    from ai_coordinator import ai_memory_adapter as A
    calls = []

    class Resp:
        status = 200
        def read(self):
            return b'{"memories": []}'
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False

    def fake(req, timeout=None):
        calls.append(req.full_url)
        return Resp()

    monkeypatch.setattr(urllib.request, "urlopen", fake)
    src = Path(A.__file__).read_text(encoding="utf-8")
    assert "\nimport urllib.request\n" not in src.split("class ")[0]
    ad = object.__new__(A.AIMemoryAdapter)
    ad.endpoint = "http://memoria.invalid:9"
    ad.api_token = None
    assert ad._fetch_from_http("proj", "ws", "q", 3) == []
    assert calls == ["http://memoria.invalid:9/query"]
