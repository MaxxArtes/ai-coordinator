"""P-T50: o servidor MCP devolve o texto em JSON compacto e num bloco só, com structuredContent igual ao de antes.
Rodar com PYTHONPATH=<arvore>/src; precisa do pacote mcp."""
import json, os, sys, tempfile
import pytest
anyio = pytest.importorskip("anyio"); pytest.importorskip("mcp")
from mcp import ClientSession
from mcp.client.stdio import stdio_client, StdioServerParameters

def call_all():
    async def main():
        env = {**os.environ, "AI_COORDINATOR_HOME": tempfile.mkdtemp()}; env.pop("AI_COORDINATOR_ROLE", None)
        env["PYTHONPATH"] = os.pathsep.join(os.path.abspath(x) for x in os.environ.get("PYTHONPATH", "").split(os.pathsep) if x)
        proj = tempfile.mkdtemp()
        p = StdioServerParameters(command=sys.executable, args=["-c", "from ai_coordinator.mcp_server import main; main()"], env=env, cwd=tempfile.gettempdir())
        out = {}
        async with stdio_client(p) as (r, w):
            async with ClientSession(r, w) as s:
                await s.initialize()
                out["tools"] = (await s.list_tools()).tools
                for i in range(3):
                    t = await s.call_tool("create_task", {"project_path": proj, "goal": f"objetivo {i}"})
                out["create_task"] = t
                tid = t.structured_content["id"]
                out["save_checkpoint"] = await s.call_tool("save_checkpoint", {"task_id": tid, "revision": 1, "patch": {"summary": "ok", "pending": ["a", "b"]}})
                out["resume_task"] = await s.call_tool("resume_task", {"task_id": tid})
                out["bootstrap_project"] = await s.call_tool("bootstrap_project", {"project_path": proj})
                out["list_active_tasks"] = await s.call_tool("list_active_tasks", {"project_path": proj})
                out["list_routes"] = await s.call_tool("list_routes", {})
                out["missing"] = await s.call_tool("resume_task", {"task_id": "nao-existe-0000"})
        return out
    return anyio.run(main)

@pytest.fixture(scope="module")
def results():
    return call_all()

@pytest.mark.parametrize("name", ["create_task", "save_checkpoint", "resume_task", "bootstrap_project", "list_routes"])
def test_dict_tools_compact_single_block(results, name):
    x = results[name]
    assert not x.is_error and len(x.content) == 1
    text = x.content[0].text
    assert "\n" not in text, "texto deveria vir compacto"
    assert json.loads(text) == x.structured_content

def test_list_tool_single_block_matches_structured(results):
    x = results["list_active_tasks"]
    assert len(x.content) == 1, "a lista deveria vir num bloco so, nao um bloco por tarefa"
    assert json.loads(x.content[0].text) == x.structured_content["result"]
    assert len(x.structured_content["result"]) == 3

def test_output_schemas_still_published(results):
    assert all(t.output_schema for t in results["tools"])

def test_errors_still_flagged(results):
    assert results["missing"].is_error
