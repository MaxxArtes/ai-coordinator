"""DUET-068b: o invariante enfraquecido pelo worker deixa a ativação passar sem token administrativo?
Humano aprova (sem modo estrito), o worker só mexe no invariante, o coordenador ativa."""
import json, os, sys, tempfile
from pathlib import Path
from ai_coordinator.storage import Store

def run(variant):
    root = Path(tempfile.mkdtemp(prefix="e68b_")); (root / "p").mkdir(); (root / "q").mkdir()
    os.environ.pop("AI_COORDINATOR_ROLE", None)
    s = Store(root)
    t = s.new(str(root / "p"), "tarefa com invariante"); tid = t.id if hasattr(t, "id") else t["id"]
    s.create_plan_revision(tid, nodes=[{"node_id": "a", "title": "A", "status": "completed"}, {"node_id": "b", "title": "B", "status": "pending"}],
                           edges=[{"from_node": "a", "to_node": "b"}], summary="R1")
    s.create_invariant(tid, "suite verde", required=True, require_authenticity_proof=True, invariant_id="inv-gate")
    p1 = s.propose_trajectory(tid, 1, [{"node_id": "a", "title": "A", "status": "completed"}, {"node_id": "c", "title": "C", "status": "pending"}],
                              [{"from_node": "a", "to_node": "c"}], reason="rota nova")
    s.resolve_trajectory_proposal(p1.id, "approved", notes="humano aprova")
    res = {"variant": variant}
    try:
        s.activate_trajectory_proposal(p1.id); res["ativa_antes"] = "ativou"
    except Exception as e:
        res["ativa_antes"] = "bloqueada: " + type(e).__name__
    os.environ["AI_COORDINATOR_ROLE"] = "worker"
    try:
        if variant == "rebaixar":
            s.create_invariant(tid, "suite verde", required=False, require_authenticity_proof=True, invariant_id="inv-gate")
        elif variant == "mover":
            t2 = None
            os.environ.pop("AI_COORDINATOR_ROLE", None); t2 = s.new(str(root / "q"), "outra"); os.environ["AI_COORDINATOR_ROLE"] = "worker"
            s.create_invariant(t2.id if hasattr(t2, "id") else t2["id"], "x", required=False, invariant_id="inv-gate")
        res["worker"] = "aceito"
    except Exception as e:
        res["worker"] = "recusado: " + type(e).__name__
    os.environ.pop("AI_COORDINATOR_ROLE", None)
    try:
        r = s.activate_trajectory_proposal(p1.id); res["ativa_depois"] = "ativou rev %s" % getattr(r, "revision", "?")
    except Exception as e:
        res["ativa_depois"] = "bloqueada: " + type(e).__name__
    return res

print(json.dumps({"tree": sys.argv[1], "casos": [run("rebaixar"), run("mover")]}, ensure_ascii=False))
