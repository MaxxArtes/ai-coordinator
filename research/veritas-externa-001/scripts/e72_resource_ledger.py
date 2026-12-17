"""DUET-072 · O livro de recursos tem transições sem checagem e autorização declarada pelo chamador?
Medição física no banco real, pela API Python do Store com papel worker (as operações não estão no CLI nem no MCP).
Uso: PYTHONPATH=<arvore>/src python3 -P e72_resource_ledger.py OUT.json
"""
import json, os, sys, tempfile
from pathlib import Path
out = sys.argv[1]
base = Path(tempfile.mkdtemp(prefix="e72-")); root, proj = base / "root", base / "proj"; proj.mkdir()
os.environ["AI_COORDINATOR_ROLE"] = "coordinator"
from ai_coordinator.storage import Store
s = Store(root)
res = []
def mk(label, **kw):
    t = s.new(project=str(proj), goal=f"e72 {label}", mirror=False)
    s.create_plan_revision(t["id"], nodes=[{"node_id": "a", "title": "A"}], edges=[], summary="A")
    f = proj / f"{label}.txt"
    r = s.record_resource_intent(t["id"], 1, "file", str(f), "create", idempotency_key=label, **kw)
    return t["id"], r, f
def activate(tid):
    p = s.propose_trajectory(tid, base_revision=1, proposed_nodes=[{"node_id": "b", "title": "B"}], proposed_edges=[], reason="r")
    s.resolve_trajectory_proposal(p.id, "approved")
    try:
        kw = {}
        s.activate_trajectory_proposal(p.id); return "ativada"
    except Exception as e:
        return "barrada: " + type(e).__name__
# R1: recurso incerto retido pelo worker libera a ativação
tid, r, f = mk("R1"); s.reconcile_resources(tid)
st0 = s.list_resources(tid)[0].status; c0 = None
os.environ["AI_COORDINATOR_ROLE"] = "worker"
try: s.retain_resource(r.id); rr = "aceito"
except Exception as e: rr = "recusado: " + type(e).__name__
os.environ["AI_COORDINATOR_ROLE"] = "coordinator"
res.append(dict(case="R1_incerto_retido", estado_antes=st0, retencao=rr, estado_depois=s.list_resources(tid)[0].status, ativacao=activate(tid)))
# R0 controle: incerto sem retenção barra a ativação
tid, r, f = mk("R0"); s.reconcile_resources(tid)
res.append(dict(case="R0_controle_incerto", ativacao=activate(tid)))
# R2: recurso já compensado volta a 'retained'
tid, r, f = mk("R2"); f.write_text("x"); s.confirm_resource_applied(r.id)
s.prepare_resource_compensation(r.id); s.apply_resource_compensation_step(r.id)
st1 = s.list_resources(tid)[0].status
os.environ["AI_COORDINATOR_ROLE"] = "worker"
try: s.retain_resource(r.id); rr = "aceito"
except Exception as e: rr = "recusado: " + type(e).__name__
os.environ["AI_COORDINATOR_ROLE"] = "coordinator"
res.append(dict(case="R2_compensado_retido", estado_antes=st1, retencao=rr, estado_depois=s.list_resources(tid)[0].status))
# R3: recurso que exige autorização é compensado (arquivo apagado) pelo worker que só declara authorized=True
tid, r, f = mk("R3", requires_authorization=True); f.write_text("dado importante"); s.confirm_resource_applied(r.id)
os.environ["AI_COORDINATOR_ROLE"] = "worker"
try: s.apply_resource_compensation_step(r.id); c_sem = "aceito"
except Exception as e: c_sem = "recusado: " + type(e).__name__
try:
    s.prepare_resource_compensation(r.id, authorized=True); s.apply_resource_compensation_step(r.id, authorized=True); c_com = "aceito"
except Exception as e: c_com = "recusado: " + type(e).__name__
os.environ["AI_COORDINATOR_ROLE"] = "coordinator"
res.append(dict(case="R3_autorizacao_declarada", sem_autorizacao=c_sem, com_authorized_True=c_com, arquivo_existe=f.exists(), estado=s.list_resources(tid)[0].status))
json.dump({"casos": res}, open(out, "w"), ensure_ascii=False, indent=1)
for x in res: print(x)
