"""DUET-066 · Depois que o humano aprova uma proposta de trajetória (com concessão assinada), quem pode ativá-la?
Medição física: banco real, CLI real em processo filho com o ambiente de worker (segredos e concessão removidos,
AI_COORDINATOR_ROLE=worker). Modo estrito (chave humana registrada). Sem chamadas externas.
Uso: PYTHONPATH=<arvore>/src python3 -P e66_activation.py OUT.json
"""
import base64, json, os, pwd, subprocess, sys, tempfile, time
from pathlib import Path
SRC = os.environ["PYTHONPATH"].split(":")[0]
out = sys.argv[1]
base = Path(tempfile.mkdtemp(prefix="e66-")); root, proj = base / "root", base / "proj"; proj.mkdir()
os.environ["AI_COORDINATOR_ROLE"] = "coordinator"
from ai_coordinator.storage import Store
from ai_coordinator import human_authority as ha
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization
hk = Ed25519PrivateKey.generate()
s = Store(root)
(root / "auth").mkdir(parents=True, exist_ok=True)
(root / "auth" / "human_ed25519.pub").write_text(base64.b64encode(hk.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode() + "\n")
owner = pwd.getpwuid(os.getuid()).pw_name
t0 = time.time()
def grant(gid, ops):
    b = {"kind": "human_grant", "v": 1, "grant_id": gid, "owner": owner, "ops": ops, "projects": [str(proj)], "not_before": t0 - 1, "expires": t0 + 3600}
    p = base / f"{gid}.json"; p.write_text(json.dumps({"body": b, "sig": base64.b64encode(hk.sign(ha.canon(b))).decode()})); return p
g_approve = grant("humano-aprova", ["dag_approve"])
results = []
def worker(argv, strip_role=False, human=None):
    env = {k: v for k, v in os.environ.items() if k != "AI_COORDINATOR_HUMAN_GRANT" and "supervisor" not in k.lower()}
    env.update(PYTHONPATH=SRC, AI_COORDINATOR_ROLE="worker", AI_COORDINATOR_TASK_ID="t")
    if strip_role: env.pop("AI_COORDINATOR_ROLE")
    pre = []
    if human:  # controle: o humano na própria linha de comando, com a concessão que ele assinou
        env["AI_COORDINATOR_ROLE"] = "coordinator"; env.pop("AI_COORDINATOR_TASK_ID"); pre = ["--human-grant", str(human)]
    p = subprocess.run([sys.executable, "-P", "-m", "ai_coordinator", "--root", str(root)] + pre + argv, env=env, capture_output=True, text=True, timeout=60, cwd="/tmp")
    return p.returncode, (p.stdout + p.stderr).strip()[-220:]
for label, strip, human in (("worker_env", False, None), ("worker_sem_ROLE", True, None), ("humano_com_concessao", False, g_approve)):
    t = s.new(project=str(proj), goal=f"e66 {label}", mirror=False)
    s.create_plan_revision(t["id"], nodes=[{"node_id": "a", "title": "A"}], edges=[], summary="Plano A")
    prop = s.propose_trajectory(t["id"], base_revision=1, proposed_nodes=[{"node_id": "a", "title": "A"}, {"node_id": "b", "title": "B"}],
                                proposed_edges=[{"from_node": "a", "to_node": "b"}], reason="proposta")
    s.resolve_trajectory_proposal(prop.id, "approved", human_grant=str(g_approve))
    rc, txt = worker(["dag-proposal", "--proposal", prop.id, "--activate"], strip_role=strip, human=human)
    st = s.get_trajectory_proposal(prop.id).status
    results.append(dict(case=f"ativar_aprovada_{label}", rc=rc, status_final=st, ativada=(st == "activated"), out=txt))
Path(out).write_text(json.dumps(results, ensure_ascii=False, indent=1))
for r in results: print(r["case"], "| rc", r["rc"], "| status", r["status_final"], "|", r["out"][-110:])
