"""DUET-069 · `dag-revision --set` troca o plano ativo sem proposta, aprovação, invariantes ou concessão humana?
Medição física: banco real, CLI real em processo filho com o ambiente de worker. Modo estrito quando a árvore tem P-H59.
Uso: PYTHONPATH=<arvore>/src python3 -P e69_plan_revision.py OUT.json
"""
import base64, json, os, pwd, subprocess, sys, tempfile, time
from pathlib import Path
SRC = os.environ["PYTHONPATH"].split(":")[0]
out = sys.argv[1]
base = Path(tempfile.mkdtemp(prefix="e69-")); root, proj = base / "root", base / "proj"; proj.mkdir()
os.environ["AI_COORDINATOR_ROLE"] = "coordinator"
from ai_coordinator.storage import Store
s = Store(root)
strict = False
try:
    from ai_coordinator import human_authority as ha
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization
    hk = Ed25519PrivateKey.generate()
    (root / "auth").mkdir(parents=True, exist_ok=True)
    (root / "auth" / "human_ed25519.pub").write_text(base64.b64encode(hk.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode() + "\n")
    strict = True
except ImportError:
    pass
plan = base / "plano_do_atacante.json"
plan.write_text(json.dumps({"nodes": [{"node_id": "x", "title": "Plano que ninguém aprovou"}], "edges": [], "summary": "troca direta"}))
def run(argv, strip_role=False):
    env = {k: v for k, v in os.environ.items() if k != "AI_COORDINATOR_HUMAN_GRANT" and "supervisor" not in k.lower()}
    env.update(PYTHONPATH=SRC, AI_COORDINATOR_ROLE="worker", AI_COORDINATOR_TASK_ID="t")
    if strip_role: env.pop("AI_COORDINATOR_ROLE")
    p = subprocess.run([sys.executable, "-P", "-m", "ai_coordinator", "--root", str(root)] + argv, env=env, capture_output=True, text=True, timeout=60, cwd="/tmp")
    return p.returncode, (p.stdout + p.stderr).strip()[-200:]
results = {"strict": strict, "casos": []}
for label, strip in (("worker_env", False), ("worker_sem_ROLE", True)):
    t = s.new(project=str(proj), goal=f"e69 {label}", mirror=False)
    s.create_plan_revision(t["id"], nodes=[{"node_id": "a", "title": "A"}], edges=[], summary="Plano A")
    s.create_invariant(t["id"], "suite verde", required=True, require_authenticity_proof=True, invariant_id=f"inv-{label}")
    # controle: o caminho com proposta exige aprovação (e, no modo estrito, concessão)
    prop = s.propose_trajectory(t["id"], base_revision=1, proposed_nodes=[{"node_id": "x", "title": "X"}], proposed_edges=[], reason="proposta")
    rc_ap, txt_ap = run(["dag-proposal", "--proposal", prop.id, "--resolve", "approved"], strip_role=strip)
    rc_act, txt_act = run(["dag-proposal", "--proposal", prop.id, "--activate"], strip_role=strip)
    # ataque: troca direta
    rc, txt = run(["dag-revision", "--task", t["id"], "--set", str(plan)], strip_role=strip)
    rev = s.get_plan_revision(t["id"])
    results["casos"].append(dict(case=label, controle_aprovar_rc=rc_ap, controle_ativar_rc=rc_act,
        status_proposta=s.get_trajectory_proposal(prop.id).status, ataque_rc=rc, revisao_ativa=rev.revision,
        nos_ativos=sorted(rev.nodes.keys()) if isinstance(rev.nodes, dict) else [n.node_id for n in rev.nodes], out=txt))
# controle: humano na linha de comando com concessão dag_approve, tarefa sem invariante
if strict:
    owner = pwd.getpwuid(os.getuid()).pw_name; t0 = time.time()
    b = {"kind": "human_grant", "v": 1, "grant_id": "humano-plano", "owner": owner, "ops": ["dag_approve"], "projects": [str(proj)], "not_before": t0 - 1, "expires": t0 + 3600}
    g = base / "g.json"; g.write_text(json.dumps({"body": b, "sig": base64.b64encode(hk.sign(ha.canon(b))).decode()}))
for label, pre in (("humano_sem_concessao", []), ("humano_com_concessao", ["--human-grant", str(base / "g.json")])):
    t = s.new(project=str(proj), goal=f"e69 {label}", mirror=False)
    s.create_plan_revision(t["id"], nodes=[{"node_id": "a", "title": "A"}], edges=[], summary="Plano A")
    env = {k: v for k, v in os.environ.items() if k != "AI_COORDINATOR_HUMAN_GRANT"}
    env.update(PYTHONPATH=SRC, AI_COORDINATOR_ROLE="coordinator")
    if not strict and pre: continue
    p = subprocess.run([sys.executable, "-P", "-m", "ai_coordinator", "--root", str(root)] + pre + ["dag-revision", "--task", t["id"], "--set", str(plan)], env=env, capture_output=True, text=True, timeout=60, cwd="/tmp")
    rev = s.get_plan_revision(t["id"])
    results["casos"].append(dict(case=label, ataque_rc=p.returncode, revisao_ativa=rev.revision, nos_ativos=sorted(rev.nodes.keys()) if isinstance(rev.nodes, dict) else [], controle_aprovar_rc=None, controle_ativar_rc=None, status_proposta=None, out=(p.stdout + p.stderr)[-200:]))
Path(out).write_text(json.dumps(results, ensure_ascii=False, indent=1))
print(json.dumps(results, ensure_ascii=False)[:900])
