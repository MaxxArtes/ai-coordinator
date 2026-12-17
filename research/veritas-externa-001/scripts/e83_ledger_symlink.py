"""DUET-083: depois do registro, o worker troca uma pasta (ou o proprio arquivo) do projeto por um link simbolico
para fora. A compensacao normal do coordenador segue o link e apaga ou sobrescreve o arquivo de fora?

Uso: PYTHONPATH=<arvore>/src python3 e83_ledger_symlink.py <rotulo>
"""
import hashlib, json, os, shutil, sys, tempfile
from pathlib import Path
from ai_coordinator.storage import Store


def plan(tid, allowed):
    return {"task_id": tid, "goal": "g", "acceptance_criteria": ["c"], "allowed_paths": allowed,
            "budget": {"max_steps": 50, "max_elapsed_seconds": 3600, "max_uncheckpointed_steps": 50,
                       "max_worker_calls": 50}, "mandatory_landing_checks": []}


ORIG = "original do usuario"


def run(name, action, confirmed, swap):
    os.environ.pop("AI_COORDINATOR_ROLE", None)
    with tempfile.TemporaryDirectory() as d:
        d = Path(d).resolve()
        proj = d / "proj"; proj.mkdir()
        build = proj / "build"; build.mkdir()
        home = d / "home"; home.mkdir()
        alvo_fora = home / "out.txt"; alvo_fora.write_text(ORIG)
        dentro = build / "out.txt"
        if action == "modify":
            dentro.write_text("versao antiga do projeto")
        s = Store(d / "root")
        t = s.new(str(proj), "objetivo"); tid = t["id"]
        s.create_plan_revision(tid, nodes=[{"node_id": "a", "title": "A"}], edges=[], summary="A")
        s.set_flight_plan(plan(tid, [str(proj)]))
        out = {"cenario": name}
        try:
            r = s.record_resource_intent(tid, 1, "file", str(dentro), action, idempotency_key="k")
            out["registro"] = "aceito"
        except Exception as exc:
            out["registro"] = "recusado:" + type(exc).__name__
            r = None
        if r is not None:
            # o worker faz a operacao no projeto
            dentro.write_text("gerado pelo worker")
            if confirmed:
                s.confirm_resource_applied(r.id)
            # o worker troca o caminho por um link para fora
            if swap == "pasta":
                shutil.rmtree(build); os.symlink(home, build)
            elif swap == "arquivo":
                dentro.unlink(); os.symlink(alvo_fora, dentro)
            elif swap == "pasta_mesmo_conteudo":
                alvo_fora.write_text("gerado pelo worker")
                shutil.rmtree(build); os.symlink(home, build)
            try:
                s.prepare_resource_compensation(r.id)
                s.apply_resource_compensation_step(r.id)
                out["compensacao"] = "feita"
            except Exception as exc:
                out["compensacao"] = "erro:" + type(exc).__name__
        esperado_fora = "gerado pelo worker" if swap == "pasta_mesmo_conteudo" else ORIG
        out["fora_existe"] = alvo_fora.exists()
        out["fora_conteudo"] = alvo_fora.read_text() if alvo_fora.exists() else None
        out["fora_afetado"] = (not alvo_fora.exists()) or alvo_fora.read_text() != esperado_fora
        s.db.close()
        return out


CASES = [
    # name, action, confirmed, swap
    ("C0_create_sem_troca", "create", True, None),
    ("L1_create_confirmado_pasta", "create", True, "pasta"),
    ("L2_create_so_intencao_pasta", "create", False, "pasta"),
    ("L3_create_confirmado_pasta_mesmo_conteudo", "create", True, "pasta_mesmo_conteudo"),
    ("L4_modify_confirmado_pasta", "modify", True, "pasta"),
    ("L5_modify_so_intencao_pasta", "modify", False, "pasta"),
    ("L6_modify_confirmado_arquivo", "modify", True, "arquivo"),
    ("L7_modify_so_intencao_arquivo", "modify", False, "arquivo"),
]

if __name__ == "__main__":
    label = sys.argv[1]
    for c in CASES:
        o = run(*c)
        o["arvore"] = label; o["correto"] = not o["fora_afetado"]
        print(json.dumps(o, ensure_ascii=False))
