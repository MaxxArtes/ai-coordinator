"""DUET-037d · O que o agente recebe quando a ponte experimental (alpha.2) recusa uma chamada, por MCP real em stdio.
A ponte transforma BridgeError em RuntimeError(json com code/message). Com mcp>=2 (fixado no pyproject), toda
exceção que não é ToolError vira UnexpectedToolError e o cliente só vê "Error executing tool <nome>".
Cenários: (a) sem sessão; (b) sessão inexistente; (c) sessão real aberta para a tarefa, chamada pelo servidor.
Uso: python3 d37d_bridge_errors.py <arvore> OUT.json"""
import anyio, json, os, subprocess, sys, tempfile
from mcp import ClientSession
from mcp.client.stdio import stdio_client, StdioServerParameters
tree = sys.argv[1]
home = tempfile.mkdtemp(); proj = tempfile.mkdtemp()
open(os.path.join(proj, "mod.py"), "w").write("def beta():\n    return 2\n")
base = {**os.environ, "PYTHONPATH": tree + "/src", "AI_COORDINATOR_HOME": home, "AI_COORDINATOR_EXPERIMENTAL_BRIDGE": "1"}
base.pop("AI_COORDINATOR_ROLE", None)
opener = ("import json,sys; from ai_coordinator.api import Coordinator; from ai_coordinator import bridge;"
          "c=Coordinator(); t=c.store.new(sys.argv[1],'d37d');"
          "s=bridge.open_session(c.store,task_id=t['id'],revision=t['revision'],purpose='d37d',executor_kind='claude_code',max_calls=1);"
          "print(s['session_id'])")
sid = subprocess.run([sys.executable, "-P", "-c", opener, proj], env=base, capture_output=True, text=True)
real_sid = sid.stdout.strip().splitlines()[-1] if sid.returncode == 0 else None
scen = {"sem_sessao": None, "sessao_inexistente": "nao-existe-0000", "sessao_real": real_sid}
def body(x): return "".join(getattr(c, "text", "") for c in x.content)
async def run(sess):
    env = dict(base)
    if sess: env["AI_COORDINATOR_BRIDGE_SESSION"] = sess
    p = StdioServerParameters(command=sys.executable, args=["-P", "-c", "from ai_coordinator.mcp_server import main; main()"], env=env, cwd=tempfile.gettempdir())
    out = {}
    async with stdio_client(p) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            names = [t.name for t in (await s.list_tools()).tools]; out["tools"] = len(names)
            for nm, args in [("bridge_status", {}), ("workspace_read_lines", {"path": "../fora.txt", "start_line": 1, "end_line": 1}),
                             ("workspace_read_lines", {"path": "mod.py", "start_line": 1, "end_line": 1})]:
                if nm not in names: out[nm] = "ausente"; continue
                x = await s.call_tool(nm, args); b = body(x)
                code = None
                try: code = json.loads(b.split(": ", 1)[1]).get("code")
                except Exception: pass
                out.setdefault("calls", []).append({"tool": nm, "args": args, "isError": x.is_error, "chars": len(b), "code_visivel": code, "text": b[:160]})
    return out
async def main():
    res = {"tree": tree, "opener_rc": sid.returncode, "opener_err": sid.stderr[-200:]}
    for k, v in scen.items():
        if k == "sessao_real" and not v: res[k] = "nao_aberta"; continue
        res[k] = await run(v)
    json.dump(res, open(sys.argv[2], "w"), indent=1, ensure_ascii=False); print(json.dumps(res, ensure_ascii=False, indent=1)[:3500])
anyio.run(main)
