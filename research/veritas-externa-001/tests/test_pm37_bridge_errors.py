"""P-M37 (variante alpha.2): recusas da ponte chegam ao agente com o código (invalid_session, broker_denied,
session_budget_exhausted) por MCP real em stdio. Árvore em PM37_TREE (padrão /tmp/a2m)."""
import json, os, subprocess, sys, tempfile
from pathlib import Path
import pytest
TREE = os.environ.get("PM37_TREE", "/tmp/a2m")
SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "d37d_bridge_errors.py"
@pytest.fixture(scope="module")
def res():
    out = Path(tempfile.mkdtemp()) / "r.json"
    subprocess.run([sys.executable, str(SCRIPT), TREE, str(out)], capture_output=True, timeout=100, cwd=tempfile.gettempdir())
    return json.loads(out.read_text())
def test_unknown_session_code_visible(res):
    assert all(c["code_visivel"] == "invalid_session" for c in res["sessao_inexistente"]["calls"])
def test_path_escape_reason_visible(res):
    assert res["sessao_real"]["calls"][1]["code_visivel"] == "broker_denied"
def test_budget_reason_visible(res):
    assert res["sessao_real"]["calls"][2]["code_visivel"] == "session_budget_exhausted"
def test_success_unchanged(res):
    assert res["sessao_real"]["calls"][0]["isError"] is False
