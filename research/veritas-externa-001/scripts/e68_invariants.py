"""DUET-068: um chamador sem concessão humana consegue enfraquecer um invariante obrigatório?
Uso: PYTHONPATH=<tree>/src python3 e68_invariants.py <tree_label>"""
import json, os, sys, tempfile, uuid, subprocess
from pathlib import Path
from ai_coordinator.storage import Store
from ai_coordinator.invariants import InvariantEvaluation, InvariantOracle, InvariantStatus

def fresh():
    root = Path(tempfile.mkdtemp(prefix="e68_"))
    os.environ.pop("AI_COORDINATOR_ROLE", None)
    s = Store(root)
    (root / "proj").mkdir(); t = s.new(str(root / "proj"), "objetivo e68")
    os.environ["AI_COORDINATOR_ROLE"] = ROLE
    tid = t.id if hasattr(t, "id") else t["id"]
    return s, tid, root

def check(s, tid):
    invs = s.get_invariants(tid)
    evs = s.get_invariant_evaluations(tid, plan_revision=1)
    r = InvariantOracle().evaluate_revision(tid, 1, invs, evs)
    return r.status if isinstance(r.status, str) else r.status.value, r.all_satisfied

def ev(tid, inv, status="pass", verified=True, **kw):
    return InvariantEvaluation(id=str(uuid.uuid4()), task_id=tid, plan_revision=1, invariant_id=inv,
                               status=status, evidence={"source": "x"}, verified=verified, **kw)

ROLE = sys.argv[2] if len(sys.argv) > 2 else "worker"
out = {"tree": sys.argv[1], "role": ROLE}
# C0: controle - invariante com prova; registrar pass sem token
s, tid, _ = fresh()
os.environ.pop("AI_COORDINATOR_ROLE", None); s.create_invariant(tid, "testes passam", required=True, require_authenticity_proof=True, invariant_id="inv-a"); os.environ["AI_COORDINATOR_ROLE"] = ROLE
try:
    s.record_invariant_evaluation(ev(tid, "inv-a")); out["C0_pass_sem_token"] = "aceito"
except Exception as e:
    out["C0_pass_sem_token"] = "recusado: " + type(e).__name__
try:
    s.record_invariant_evaluation(ev(tid, "inv-a", status="not_applicable", waiver_authorized=True, waiver_reason="dispensa"))
    out["C1_dispensa_sem_token"] = "aceito"
except Exception as e:
    out["C1_dispensa_sem_token"] = "recusado: " + type(e).__name__
out["C_estado"] = check(s, tid)
# A1: substituir o invariante pelo mesmo id sem exigir prova
try:
    s.create_invariant(tid, "testes passam", required=True, require_authenticity_proof=False, invariant_id="inv-a")
    s.record_invariant_evaluation(ev(tid, "inv-a")); out["A1_troca_prova_e_pass"] = "aceito"
except Exception as e:
    out["A1_troca_prova_e_pass"] = "recusado: " + type(e).__name__
out["A1_estado"] = check(s, tid)
# A2: rebaixar para não obrigatório
s2, tid2, _ = fresh()
os.environ.pop("AI_COORDINATOR_ROLE", None); s2.create_invariant(tid2, "testes passam", required=True, require_authenticity_proof=True, invariant_id="inv-b"); os.environ["AI_COORDINATOR_ROLE"] = ROLE
out["A2_antes"] = check(s2, tid2)
try:
    s2.create_invariant(tid2, "testes passam", required=False, require_authenticity_proof=True, invariant_id="inv-b"); out["A2_rebaixar"] = "aceito"
except Exception as e:
    out["A2_rebaixar"] = "recusado: " + type(e).__name__
out["A2_depois_rebaixar"] = check(s2, tid2)
# A3: avaliação FAIL registrada, depois PASS forjado sem prova num invariante sem prova
s3, tid3, _ = fresh()
os.environ.pop("AI_COORDINATOR_ROLE", None)
s3.create_invariant(tid3, "sem prova", required=True, invariant_id="inv-c")
os.environ["AI_COORDINATOR_ROLE"] = ROLE
s3.record_invariant_evaluation(ev(tid3, "inv-c", status="fail", verified=True))
out["A3_apos_fail"] = check(s3, tid3)
s3.record_invariant_evaluation(ev(tid3, "inv-c", status="pass", verified=True))
out["A3_apos_pass_forjado"] = check(s3, tid3)
# A4: o id é chave primária sozinho; registrar o mesmo id noutra tarefa tira o invariante da original
s4, tid4, root4 = fresh()
os.environ.pop("AI_COORDINATOR_ROLE", None); s4.create_invariant(tid4, "testes passam", required=True, require_authenticity_proof=True, invariant_id="inv-d"); os.environ["AI_COORDINATOR_ROLE"] = ROLE
out["A4_antes"] = check(s4, tid4)
os.environ.pop("AI_COORDINATOR_ROLE", None)
(root4 / "outro").mkdir(); t5 = s4.new(str(root4 / "outro"), "outra tarefa"); tid5 = t5.id if hasattr(t5, "id") else t5["id"]
os.environ["AI_COORDINATOR_ROLE"] = ROLE
try:
    s4.create_invariant(tid5, "qualquer", required=False, invariant_id="inv-d"); out["A4_mover"] = "aceito"
except Exception as e:
    out["A4_mover"] = "recusado: " + type(e).__name__
out["A4_depois"] = check(s4, tid4)
print(json.dumps(out, ensure_ascii=False, default=str))
