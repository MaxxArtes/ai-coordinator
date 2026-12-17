"""DUET-065 · Uma delegacao que falha antes de iniciar qualquer worker ainda gasta um uso da concessao humana?
Medicao fisica: servidor MCP real por stdio, SDK mcp, modo estrito, concessao com max_uses mcp_delegate=3.
Nenhum worker e iniciado: todos os casos falham antes do lancamento (entrada vazia, entrada longa, clientes excluidos),
e o PATH do servidor nao tem nenhum cliente de worker.
Uso: PYTHONPATH=<arvore>/src python3 -P e65_refund.py OUT.json
"""
import anyio, base64, json, os, sqlite3, sys, tempfile, time
from pathlib import Path
from mcp import ClientSession
from mcp.client.stdio import stdio_client, StdioServerParameters
out = sys.argv[1]
base = Path(tempfile.mkdtemp(prefix="e65-")); home = base / "home"; a = base / "proj_a"; a.mkdir()
def body(r): return "".join(getattr(c, "text", "") for c in (r.content or []))
async def session(env, steps):
    params = StdioServerParameters(command=sys.executable, args=["-P", "-c", "from ai_coordinator.mcp_server import main; main()"], env=env, cwd=tempfile.gettempdir())
    res = []
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            for name, tool, args in steps:
                x = await s.call_tool(tool, args(res) if callable(args) else args)
                txt = body(x); err = bool(getattr(x, "is_error", False) or getattr(x, "isError", False))
                data = getattr(x, "structured_content", None) or getattr(x, "structuredContent", None)
                res.append(dict(case=name, tool=tool, ok=not err, out=txt[-220:], data=data))
    return res
env0 = {k: v for k, v in os.environ.items() if k not in ("AI_COORDINATOR_HUMAN_GRANT", "AI_COORDINATOR_HUMAN_PUBKEY", "AI_COORDINATOR_ROLE")}
env0["AI_COORDINATOR_HOME"] = str(home)
env0["PATH"] = "/usr/bin:/bin"  # nenhum cliente de worker alcancavel
prep = anyio.run(session, env0, [("prep_a", "create_task", {"project_path": str(a), "goal": "tarefa do agente"})])
tid = prep[0]["data"]["id"]
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization as S
from ai_coordinator import human_authority as ha
from ai_coordinator.storage import get_trusted_kernel_identity
k = Ed25519PrivateKey.generate()
(home / "auth").mkdir(exist_ok=True)
(home / "auth" / "human_ed25519.pub").write_text(base64.b64encode(k.public_key().public_bytes(S.Encoding.Raw, S.PublicFormat.Raw)).decode())
t = time.time()
gb = {"kind": "human_grant", "v": 1, "grant_id": "agente-a", "owner": get_trusted_kernel_identity(), "ops": ["mcp_read", "mcp_write", "mcp_delegate"],
      "projects": [str(a)], "not_before": t - 1, "expires": t + 3600, "max_uses": {"mcp_delegate": 3}}
gp = base / "grant.json"; gp.write_text(json.dumps({"body": gb, "sig": base64.b64encode(k.sign(ha.canon(gb))).decode()}))
env1 = dict(env0, AI_COORDINATOR_HUMAN_GRANT=str(gp))
ALL = ["agy", "opencode", "codex", "claude"]
steps = [
    ("D1_entrada_vazia", "delegate_to_worker", {"task_id": tid, "category": "triage", "input_text": "   "}),
    ("D2_todos_clientes_excluidos", "delegate_to_worker", {"task_id": tid, "category": "triage", "input_text": "ola", "exclude_clients": ALL}),
    ("D3_entrada_longa", "delegate_to_worker", {"task_id": tid, "category": "triage", "input_text": "x" * 2_000_000}),
    ("D4_entrada_vazia_de_novo", "delegate_to_worker", {"task_id": tid, "category": "triage", "input_text": "   "}),
    ("D5_clientes_excluidos_de_novo", "delegate_to_worker", {"task_id": tid, "category": "triage", "input_text": "ola", "exclude_clients": ALL}),
]
res = anyio.run(session, env1, steps)
db = sqlite3.connect(home / "coordination.sqlite")
uses = db.execute("SELECT n FROM human_grant_uses WHERE grant_id='agente-a' AND op='mcp_delegate'").fetchone()
runs = db.execute("SELECT status, attempts FROM runs WHERE task_id=?", (tid,)).fetchall()
started = sum(1 for s, at in runs if at and json.loads(at))
summary = {"usos_gastos": uses[0] if uses else 0, "runs": len(runs), "runs_com_worker_iniciado": started,
           "casos": [(r["case"], "ok" if r["ok"] else "erro", ("esgot" in r["out"]) , r["out"][-90:]) for r in res]}
Path(out).write_text(json.dumps({"summary": summary, "raw": res}, ensure_ascii=False, indent=1, default=str))
for c in summary["casos"]: print(*c, sep=" | ")
print("usos gastos:", summary["usos_gastos"], "de 3 | runs:", summary["runs"], "| runs com worker iniciado:", started)
