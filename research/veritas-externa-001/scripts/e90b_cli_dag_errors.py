"""DUET-090 E10: erros de plano (DagError) pelo comando oficial (`python -m ai_coordinator`, igual a `ai-coordinator`).
Uso: python3 -I -B e90b_cli_dag_errors.py <raiz_da_arvore> [rotulo] -> uma linha JSON por caso.
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

root = sys.argv[1].rstrip("/")
LABEL = sys.argv[2] if len(sys.argv) > 2 else root.split("/")[-1]
sys.path.insert(0, root + "/src")
os.environ.pop("AI_COORDINATOR_ROLE", None)
from ai_coordinator.storage import Store  # noqa: E402

base = Path(tempfile.mkdtemp(prefix="e90b_")).resolve()
proj = base / "proj"
proj.mkdir()
s = Store(root=base / "coord")
t = s.new(project=str(proj), goal="e90b", mirror=False)
s.create_plan_revision(t["id"], nodes=[{"node_id": "a", "title": "A"}, {"node_id": "f", "title": "F"}],
                       edges=[{"from_node": "a", "to_node": "f"}], summary="base")
prop = s.propose_trajectory(t["id"], 1, [{"node_id": "a", "title": "A"}], [], reason="x")
ciclo = base / "ciclo.json"
ciclo.write_text(json.dumps({"nodes": {"a": {"title": "A"}, "b": {"title": "B"}},
                             "edges": [{"from_node": "a", "to_node": "b"}, {"from_node": "b", "to_node": "a"}]}))
env = dict(os.environ, PYTHONPATH=root + "/src")
casos = {
    "no_inexistente": ["route-reconstruct", "--task", t["id"], "--failed-node", "zzz",
                       "--replacement-nodes", '[{"node_id": "r", "title": "R"}]', "--propose"],
    "proposta_nao_aprovada": ["dag-proposal", "--task", t["id"], "--proposal", prop.id, "--activate"],
    "plano_com_ciclo": ["dag-revision", "--task", t["id"], "--set", str(ciclo)],
}
for nome, argv in casos.items():
    p = subprocess.run([sys.executable, "-B", "-m", "ai_coordinator", "--root", str(base / "coord")] + argv,
                       env=env, capture_output=True, text=True, timeout=60, cwd="/tmp")
    saida = p.stdout + p.stderr
    print(json.dumps({"arvore": LABEL, "e": "E10", "item": nome, "rc": p.returncode,
                      "traceback": "Traceback" in saida, "caracteres": len(saida),
                      "json_erro": p.stdout.strip().startswith("{\"error\"")}, ensure_ascii=False), flush=True)
