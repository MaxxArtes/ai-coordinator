"""P-M37: erros previstos do coordenador chegam ao agente pelo MCP com o motivo (SDK mcp 2.x).
PYTHONPATH=<arvore com P-M37>/src. Usa o servidor real em processo (create_server + call_tool)."""
import tempfile
import anyio
import pytest

@pytest.fixture()
def server(monkeypatch):
    monkeypatch.setenv("AI_COORDINATOR_HOME", tempfile.mkdtemp())
    monkeypatch.delenv("AI_COORDINATOR_ROLE", raising=False)
    from ai_coordinator.mcp_server import create_server
    return create_server()

def _call(server, name, args):
    from mcp.server.mcpserver.exceptions import ToolError, UnexpectedToolError
    async def go():
        try:
            return ("ok", await server.call_tool(name, args))
        except UnexpectedToolError as e:
            return ("crash", str(e))
        except ToolError as e:
            return ("anticipated", str(e))
    return anyio.run(go)

def _task(server, proj):
    kind, out = _call(server, "create_task", {"project_path": proj, "goal": "teste"})
    assert kind == "ok"
    from ai_coordinator.api import Coordinator
    with Coordinator() as c:
        return c.active_tasks(proj)[0]["id"]

def test_stale_revision_reason_reaches_agent(server):
    proj = tempfile.mkdtemp(); tid = _task(server, proj)
    kind, msg = _call(server, "save_checkpoint", {"task_id": tid, "revision": 99, "patch": {"summary": "x"}})
    assert kind == "anticipated" and "Revisao" in msg

def test_unknown_field_reason_reaches_agent(server):
    proj = tempfile.mkdtemp(); tid = _task(server, proj)
    kind, msg = _call(server, "save_checkpoint", {"task_id": tid, "revision": 1, "patch": {"resumo": "x"}})
    assert kind == "anticipated" and "campos desconhecidos" in msg

def test_unknown_task_reason_reaches_agent(server):
    kind, msg = _call(server, "resume_task", {"task_id": "nao-existe-0000"})
    assert kind == "anticipated" and "nao encontrada" in msg

def test_success_unchanged(server):
    proj = tempfile.mkdtemp(); tid = _task(server, proj)
    kind, out = _call(server, "save_checkpoint", {"task_id": tid, "revision": 1, "patch": {"summary": "ok"}})
    assert kind == "ok"

def test_tool_schemas_keep_parameters(server):
    async def go():
        return await server.list_tools()
    tools = {t.name: t for t in anyio.run(go)}
    assert set(tools["save_checkpoint"].input_schema["properties"]) == {"task_id", "revision", "patch", "status"}
    assert set(tools["delegate_to_worker"].input_schema["properties"]) >= {"task_id", "category", "input_text"}

def test_secret_in_echoed_input_is_scrubbed(server):
    # A mensagem de campo desconhecido ecoa o nome do campo; um segredo colado ali não volta ao agente.
    proj = tempfile.mkdtemp(); tid = _task(server, proj)
    kind, msg = _call(server, "save_checkpoint", {"task_id": tid, "revision": 1, "patch": {"token=SEGREDO0123456789abcdef": "x"}})
    assert kind == "anticipated" and "campos desconhecidos" in msg and "SEGREDO0123456789abcdef" not in msg
