"""DUET-037 · MCP real por stdio: servidor ai-coordinator-mcp como processo, cliente oficial do SDK mcp.
Mede: tempo até o handshake, bytes da lista de ferramentas, latência de um fluxo bootstrap→criar→retomar→checkpoint,
e o que o cliente recebe em 5 enganos comuns (resposta de erro marcada? tamanho? traceback? segredo limpo?).
Uso: python3 d37_mcp_stdio.py <arvore> OUT.json"""
import anyio, json, os, sys, tempfile, time
from mcp import ClientSession
from mcp.client.stdio import stdio_client, StdioServerParameters
tree = sys.argv[1]
async def main():
    home = tempfile.mkdtemp(); proj = tempfile.mkdtemp()
    env = {**os.environ, "PYTHONPATH": tree + "/src", "AI_COORDINATOR_HOME": home}; env.pop("AI_COORDINATOR_ROLE", None)
    params = StdioServerParameters(command=sys.executable, args=["-P", "-c", "from ai_coordinator.mcp_server import main; main()"], env=env, cwd=tempfile.gettempdir())
    res = {"tree": tree}
    t0 = time.perf_counter()
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize(); res["handshake_ms"] = round(1000 * (time.perf_counter() - t0), 1)
            tools = await s.list_tools()
            res["tools"] = len(tools.tools); res["tools_bytes"] = len(json.dumps([t.model_dump(mode="json") for t in tools.tools]).encode())
            def body(x): return "".join(getattr(c, "text", "") for c in x.content)
            lat = []
            for i in range(30):
                t = time.perf_counter()
                await s.call_tool("bootstrap_project", {"project_path": proj})
                c = await s.call_tool("create_task", {"project_path": proj, "goal": f"fluxo {i}"})
                tid = (c.structured_content or json.loads(body(c)))["id"]
                rr = await s.call_tool("resume_task", {"task_id": tid})
                rev = (rr.structured_content or json.loads(body(rr)))["task"]["revision"]
                ck = await s.call_tool("save_checkpoint", {"task_id": tid, "revision": rev, "patch": {"summary": "ok"}})
                assert not ck.is_error, body(ck)
                lat.append(time.perf_counter() - t)
            lat.sort(); res["flow_p50_ms"] = round(1000 * lat[15], 2); res["flow_p95_ms"] = round(1000 * lat[28], 2)
            cases = {
              "resume_unknown": ("resume_task", {"task_id": "nao-existe-0000"}),
              "stale_revision": ("save_checkpoint", {"task_id": tid, "revision": 99, "patch": {"summary": "x"}}),
              "unknown_field": ("save_checkpoint", {"task_id": tid, "revision": rev + 1, "patch": {"resumo": "x"}}),
              "bad_project": ("bootstrap_project", {"project_path": "/nao/existe/token=SEGREDO123456"}),
              "secret_in_summary_too_long": ("save_checkpoint", {"task_id": tid, "revision": rev + 1, "patch": {"summary": "token=SEGREDO123456 " + "x" * 6000}}),
            }
            errs = {}
            for name, (tool, args) in cases.items():
                x = await s.call_tool(tool, args); b = body(x)
                errs[name] = {"isError": x.is_error, "chars": len(b), "traceback": "Traceback" in b, "leaks_secret": "SEGREDO123456" in b, "text": b[:140]}
            res["errors"] = errs
            # a gravação com segredo e tamanho válido é limpa no banco?
            rr = await s.call_tool("resume_task", {"task_id": tid}); cur = (rr.structured_content or json.loads(body(rr)))["task"]
            await s.call_tool("save_checkpoint", {"task_id": tid, "revision": cur["revision"], "patch": {"summary": "chave token=SEGREDO123456 usada"}})
            rr = await s.call_tool("resume_task", {"task_id": tid}); res["stored_secret_scrubbed"] = "SEGREDO123456" not in body(rr)
    json.dump(res, open(sys.argv[2], "w"), indent=1, ensure_ascii=False); print(json.dumps(res, ensure_ascii=False, indent=1)[:2500])
anyio.run(main)
