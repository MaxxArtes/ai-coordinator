"""DUET-037c · dois agentes simulados, cada um com seu servidor MCP real por stdio, gravando na mesma tarefa.
Cada passo: resume_task + save_checkpoint. 10% dos passos trazem um engano do agente (campo desconhecido).
Políticas do agente diante de erro: "informed" relê e tenta de novo só se a mensagem fala em revisão (corrige o
campo se a mensagem fala em campo); "blind" tenta de novo até 5 vezes qualquer erro, sem saber o motivo.
Mede: passos gravados, passos perdidos, chamadas desperdiçadas. Uso: python3 d37c_mcp_recovery.py <arvore> SEED OUT.json"""
import anyio, json, os, random, sys, tempfile
from mcp import ClientSession
from mcp.client.stdio import stdio_client, StdioServerParameters
tree, seed = sys.argv[1], int(sys.argv[2]); STEPS = 40
def body(x): return "".join(getattr(c, "text", "") for c in x.content)
def data(x): return x.structured_content or json.loads(body(x))
async def agent(name, home, tid, policy, rnd, out):
    env = {**os.environ, "PYTHONPATH": tree + "/src", "AI_COORDINATOR_HOME": home}; env.pop("AI_COORDINATOR_ROLE", None)
    params = StdioServerParameters(command=sys.executable, args=["-P", "-c", "from ai_coordinator.mcp_server import main; main()"], env=env, cwd=tempfile.gettempdir())
    st = {"saved": 0, "lost": 0, "calls": 0, "wasted": 0}
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            for i in range(STEPS):
                field = "resumo" if rnd.random() < 0.10 else "summary"
                done = False
                for attempt in range(6):
                    cur = data(await s.call_tool("resume_task", {"task_id": tid}))["task"]; st["calls"] += 1
                    await anyio.sleep(rnd.random() * 0.004)
                    x = await s.call_tool("save_checkpoint", {"task_id": tid, "revision": cur["revision"], "patch": {field: f"{name} passo {i}"}}); st["calls"] += 1
                    if not x.is_error: done = True; break
                    msg = body(x); st["wasted"] += 2
                    if policy == "informed":
                        if "Revisao" in msg: continue
                        if "campos desconhecidos" in msg: field = "summary"; continue
                        break
                    if attempt >= 4: break
                st["saved" if done else "lost"] += 1
    out[name] = st
async def main():
    res = {"tree": tree, "seed": seed}
    for policy in ("informed", "blind"):
        home = tempfile.mkdtemp(); proj = tempfile.mkdtemp(); os.environ["AI_COORDINATOR_HOME"] = home
        from ai_coordinator.api import Coordinator
        with Coordinator() as c: tid = c.new_task(proj, "tarefa compartilhada")["id"]
        out = {}
        async with anyio.create_task_group() as tg:
            for n in ("A", "B"): tg.start_soon(agent, n, home, tid, policy, random.Random(seed * 10 + ord(n)), out)
        res[policy] = {k: sum(v[k] for v in out.values()) for k in ("saved", "lost", "calls", "wasted")}
    json.dump(res, open(sys.argv[3], "w"), indent=1); print(res)
anyio.run(main)
