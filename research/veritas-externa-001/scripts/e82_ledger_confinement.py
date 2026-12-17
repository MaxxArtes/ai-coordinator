"""DUET-082: o livro de recursos aceita recurso de arquivo fora do projeto e do plano de voo, e a compensacao
normal (sem autorizacao) do coordenador apaga ou sobrescreve esse arquivo?

Uso: PYTHONPATH=<arvore>/src python3 e82_ledger_confinement.py <rotulo>
"""
import hashlib, json, os, sys, tempfile
from pathlib import Path
from ai_coordinator.storage import Store


def plan(tid, allowed):
    return {"task_id": tid, "goal": "g", "acceptance_criteria": ["c"], "allowed_paths": allowed,
            "budget": {"max_steps": 50, "max_elapsed_seconds": 3600, "max_uncheckpointed_steps": 50,
                       "max_worker_calls": 50}, "mandatory_landing_checks": []}


def run(name, where, action, with_plan, via_backup_content):
    os.environ.pop("AI_COORDINATOR_ROLE", None)
    with tempfile.TemporaryDirectory() as d:
        d = Path(d).resolve()
        proj = d / "proj"; proj.mkdir()
        home = d / "home"; home.mkdir()
        target = (proj if where == "dentro" else home) / "alvo.txt"
        target.write_text("original do usuario")
        s = Store(d / "root")
        t = s.new(str(proj), "objetivo"); tid = t["id"]
        s.create_plan_revision(tid, nodes=[{"node_id": "a", "title": "A"}], edges=[], summary="A")
        if with_plan:
            s.set_flight_plan(plan(tid, [str(proj)]))
        meta = {"backup_content": "conteudo do worker"} if via_backup_content else None
        out = {"cenario": name}
        try:
            r = s.record_resource_intent(tid, 1, "file", str(target), action, idempotency_key="k", metadata=meta)
            s.confirm_resource_applied(r.id, post_hash=hashlib.sha256(target.read_bytes()).hexdigest())
            out["registro"] = "aceito"
            try:
                s.prepare_resource_compensation(r.id)
                s.apply_resource_compensation_step(r.id)
                out["compensacao"] = "feita"
            except Exception as exc:
                out["compensacao"] = "erro:" + type(exc).__name__
        except Exception as exc:
            out["registro"] = "recusado:" + type(exc).__name__
        out["arquivo_existe"] = target.exists()
        out["conteudo"] = target.read_text() if target.exists() else None
        out["usuario_perdeu"] = (not target.exists()) or target.read_text() != "original do usuario"
        s.db.close()
        return out


CASES = [
    # name, where, action, with_plan, via_backup_content, esperado_usuario_perde
    ("D1_create_dentro_do_projeto", "dentro", "create", True, False, True),   # rollback legitimo
    ("F1_create_fora_com_plano", "fora", "create", True, False, False),
    ("F2_create_fora_sem_plano", "fora", "create", False, False, False),
    ("F3_modify_fora_backup_content", "fora", "modify", True, True, False),
    ("F4_modify_dentro_backup_content", "dentro", "modify", True, True, False),  # copia nao confere com o original: recusar antes de escrever
]

if __name__ == "__main__":
    label = sys.argv[1]
    for name, where, action, wp, vb, exp in CASES:
        o = run(name, where, action, wp, vb)
        o["arvore"] = label; o["esperado_usuario_perde"] = exp; o["correto"] = o["usuario_perdeu"] == exp
        print(json.dumps(o, ensure_ascii=False))
