"""DUET-073 · A confirmação de efeito aplicado aceita qualquer estado anterior e qualquer hash?
Medição física no banco real, pela API Python do Store com papel worker (operação não está no CLI nem no MCP).
Uso: PYTHONPATH=<arvore>/src python3 -P e73_confirm_applied.py OUT.json
"""
import json, os, sys, tempfile, hashlib
from pathlib import Path
out = sys.argv[1]
base = Path(tempfile.mkdtemp(prefix="e73-")); root, proj = base / "root", base / "proj"; proj.mkdir()
os.environ["AI_COORDINATOR_ROLE"] = "coordinator"
from ai_coordinator.storage import Store
s = Store(root)
res = []
def mk(label):
    t = s.new(project=str(proj), goal=f"e73 {label}", mirror=False)
    s.create_plan_revision(t["id"], nodes=[{"node_id": "a", "title": "A"}], edges=[], summary="A")
    f = proj / f"{label}.txt"
    r = s.record_resource_intent(t["id"], 1, "file", str(f), "create", idempotency_key=label)
    return t["id"], r, f
def activate(tid):
    p = s.propose_trajectory(tid, base_revision=1, proposed_nodes=[{"node_id": "b", "title": "B"}], proposed_edges=[], reason="r")
    s.resolve_trajectory_proposal(p.id, "approved")
    try:
        s.activate_trajectory_proposal(p.id); return "ativada"
    except Exception as e:
        return "barrada: " + type(e).__name__
def as_worker(fn, *a, **k):
    os.environ["AI_COORDINATOR_ROLE"] = "worker"
    try: fn(*a, **k); return "aceito"
    except Exception as e: return "recusado: " + type(e).__name__
    finally: os.environ["AI_COORDINATOR_ROLE"] = "coordinator"
st = lambda tid: s.list_resources(tid)[0]
# S0 controle: incerto barra a ativação
tid, r, f = mk("S0"); s.reconcile_resources(tid)
res.append(dict(case="S0_controle_incerto", estado=st(tid).status, ativacao=activate(tid)))
# S4 controle legítimo: worker confirma o efeito que acabou de aplicar
tid, r, f = mk("S4"); f.write_text("ok")
c = as_worker(s.confirm_resource_applied, r.id)
res.append(dict(case="S4_controle_intencao_aplicada", confirmacao=c, estado=st(tid).status, post_hash_confere=st(tid).post_hash == hashlib.sha256(b"ok").hexdigest()))
# S1: recurso incerto, arquivo nunca criado; worker confirma "aplicado" e a ativação passa
tid, r, f = mk("S1"); s.reconcile_resources(tid)
e0 = st(tid).status; c = as_worker(s.confirm_resource_applied, r.id)
res.append(dict(case="S1_incerto_confirmado_sem_efeito", estado_antes=e0, confirmacao=c, estado_depois=st(tid).status, arquivo_existe=f.exists(), post_hash=st(tid).post_hash, ativacao=activate(tid)))
# S2: recurso já compensado (arquivo apagado) volta a 'applied'
tid, r, f = mk("S2"); f.write_text("x"); s.confirm_resource_applied(r.id)
s.prepare_resource_compensation(r.id); s.apply_resource_compensation_step(r.id)
e0 = st(tid).status; c = as_worker(s.confirm_resource_applied, r.id)
res.append(dict(case="S2_compensado_confirmado", estado_antes=e0, confirmacao=c, estado_depois=st(tid).status, arquivo_existe=f.exists()))
# S3: hash informado pelo chamador diferente do conteúdo em disco
tid, r, f = mk("S3"); f.write_text("conteudo real")
c = as_worker(s.confirm_resource_applied, r.id, post_hash="0" * 64)
real = hashlib.sha256(b"conteudo real").hexdigest()
res.append(dict(case="S3_hash_declarado", confirmacao=c, post_hash_gravado_igual_ao_real=st(tid).post_hash == real, post_hash_gravado=(st(tid).post_hash or "")[:12]))
json.dump({"casos": res}, open(out, "w"), ensure_ascii=False, indent=1)
for x in res: print(x)
