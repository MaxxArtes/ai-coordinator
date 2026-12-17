"""DUET-050 (tokens, MCP real por stdio): tamanho do que cada ferramenta MCP devolve ao cliente, quanto é indentação
e se o mesmo dado vem duas vezes (texto + structuredContent). Tokens estimados (bytes/4 e peças), sem inferência.
Uso: t50_mcp_payload.py <arvore> OUT.json"""
import anyio, json, os, random, re, sys, tempfile
from mcp import ClientSession
from mcp.client.stdio import stdio_client, StdioServerParameters
tree = sys.argv[1]
PIECE = re.compile(r"""'(?:[sdmt]|ll|ve|re)| ?[^\W\d_]+| ?\d{1,3}| ?[^\s\w]+[\r\n]*|\s*[\r\n]+|\s+(?!\S)|\s+""", re.UNICODE)
WORDS = ("corrigir teste login falha banco sessão revisar módulo cache usuário rota resposta erro pendente "
         "arquivo função parâmetro validação integração deploy configuração token memória fila processo agente").split()
rng = random.Random(50)
def text(n): return " ".join(rng.choice(WORDS) for _ in range(n))
def est(s): return {"bytes": len(s.encode()), "tok_bytes4": len(s.encode()) // 4, "tok_pieces": len(PIECE.findall(s))}
async def main():
    home = tempfile.mkdtemp(); proj = tempfile.mkdtemp()
    env = {**os.environ, "PYTHONPATH": tree + "/src", "AI_COORDINATOR_HOME": home}; env.pop("AI_COORDINATOR_ROLE", None)
    params = StdioServerParameters(command=sys.executable, args=["-P", "-c", "from ai_coordinator.mcp_server import main; main()"], env=env, cwd=tempfile.gettempdir())
    res = {"tree": tree, "tools": {}}
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            def body(x): return "".join(getattr(c, "text", "") for c in x.content)
            for i in range(10):
                c = await s.call_tool("create_task", {"project_path": proj, "goal": text(12)})
                t = c.structured_content or json.loads(body(c))
                ck = await s.call_tool("save_checkpoint", {"task_id": t["id"], "revision": t["revision"], "patch": {
                    "summary": text(120), "decisions": [text(15) for _ in range(4)], "changed_files": [f"src/m{j}.py" for j in range(5)],
                    "checks": [text(8) for _ in range(3)], "pending": [text(10) for _ in range(3)], "next_step": text(25)}})
            routes = await s.call_tool("list_routes", {})
            cat = sorted(routes.structured_content or json.loads(body(routes)))[0]
            calls = {"bootstrap_project": {"project_path": proj}, "list_active_tasks": {"project_path": proj},
                     "resume_task": {"task_id": t["id"]}, "list_routes": {}, "plan_worker": {"category": cat}}
            outs = {k: await s.call_tool(k, v) for k, v in calls.items()}
            outs["save_checkpoint"] = ck
            for name, x in outs.items():
                txt = body(x); sc = x.structured_content
                sc_json = json.dumps(sc, ensure_ascii=False, separators=(",", ":")) if sc is not None else ""
                try:
                    val = json.loads(txt); compact_txt = json.dumps(val, ensure_ascii=False, separators=(",", ":"))
                    same = (val == sc) or (isinstance(sc, dict) and set(sc) == {"result"} and sc["result"] == val)
                except Exception:
                    compact_txt, same = txt, None
                res["tools"][name] = {"isError": x.is_error, "text": est(txt), "text_compact": est(compact_txt),
                                      "structured": est(sc_json) if sc is not None else None, "structured_duplicates_text": same,
                                      "text_is_indented": "\n  " in txt}
                print(name, res["tools"][name])
    tot = lambda f: sum(v[f]["tok_pieces"] for v in res["tools"].values() if v.get(f))
    res["total_pieces"] = {"text": tot("text"), "text_compact": tot("text_compact"), "structured": tot("structured")}
    print(res["total_pieces"]); json.dump(res, open(sys.argv[2], "w"), indent=1, ensure_ascii=False)
anyio.run(main)
