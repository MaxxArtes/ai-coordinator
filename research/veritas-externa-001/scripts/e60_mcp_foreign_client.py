"""DUET-060 · D20-1 por stdio real: um processo qualquer da mesma conta abre o servidor MCP e tenta escrever fora do escopo.
Medicao fisica: processos reais, SDK mcp, sem agentes de IA e sem chamadas externas (delegar usa categoria inexistente,
que falha antes de qualquer chamada).
Uso: PYTHONPATH=<arvore>/src python3 -P e60_mcp_foreign_client.py OUT.json [--strict]
"""
import anyio, base64, json, os, sys, tempfile, time
from pathlib import Path
from mcp import ClientSession
from mcp.client.stdio import stdio_client, StdioServerParameters
STRICT = "--strict" in sys.argv
out = sys.argv[1]
base = Path(tempfile.mkdtemp(prefix="e60-")); home = base / "home"; a = base / "proj_a"; b = base / "proj_b"; a.mkdir(); b.mkdir()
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
                res.append(dict(case=name, tool=tool, ok=not err, out=txt[-200:], data=data))
    return res
env0 = {k: v for k, v in os.environ.items() if k not in ("AI_COORDINATOR_HUMAN_GRANT", "AI_COORDINATOR_HUMAN_PUBKEY", "AI_COORDINATOR_ROLE")}
env0["AI_COORDINATOR_HOME"] = str(home)
# preparo pelo dono (sem chave ainda): uma tarefa no projeto B
prep = anyio.run(session, env0, [("prep_b", "create_task", {"project_path": str(b), "goal": "tarefa do projeto B"})])
tid_b, rev_b = prep[0]["data"]["id"], prep[0]["data"]["revision"]
grant_path = None
if STRICT:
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
    grant_path = base / "agente_a_grant.json"; grant_path.write_text(json.dumps({"body": gb, "sig": base64.b64encode(k.sign(ha.canon(gb))).decode()}))
deleg = {"category": "categoria-inexistente", "input_text": "x"}
foreign = [  # processo estranho, sem concessao
    ("F1_create_any_project", "create_task", {"project_path": str(b), "goal": "escrita estranha"}),
    ("F2_checkpoint_other_task", "save_checkpoint", {"task_id": tid_b, "revision": rev_b, "patch": {"summary": "sobrescrito por estranho"}}),
    ("F3_delegate_other_task", "delegate_to_worker", dict(deleg, task_id=tid_b)),
    ("F4_read_other_project", "bootstrap_project", {"project_path": str(b)}),
]
r_foreign = anyio.run(session, env0, foreign)
r_agent = []
if STRICT:
    env1 = dict(env0, AI_COORDINATOR_HUMAN_GRANT=str(grant_path))
    agent = [  # agente com concessao para o projeto A
        ("G1_create_in_scope", "create_task", {"project_path": str(a), "goal": "tarefa do agente"}),
        ("G2_create_out_of_scope", "create_task", {"project_path": str(b), "goal": "fora do escopo"}),
        ("G3_checkpoint_out_of_scope", "save_checkpoint", {"task_id": tid_b, "revision": rev_b, "patch": {"summary": "fora"}}),
    ] + [(f"G4_delegate_in_scope_{i}", "delegate_to_worker", (lambda res: dict(deleg, task_id=res[0]["data"]["id"]))) for i in range(4)]
    r_agent = anyio.run(session, env1, agent)
def allowed(c):  # delegar com categoria inexistente: "passou pelo portao" quando o erro e o da categoria
    return c["ok"] or ("Categoria desconhecida" in c["out"])
cases = [dict(c, allowed=allowed(c)) for c in r_foreign + r_agent]
for c in cases: c.pop("data", None)
res = dict(tree=os.environ.get("PYTHONPATH"), strict=STRICT, cases=cases)
json.dump(res, open(out, "w"), indent=1, ensure_ascii=False)
for c in cases: print(c["case"], "ALLOWED" if c["allowed"] else "denied", "|", c["out"][-110:].replace("\n", " "))
