"""DUET-081: caminhos relativos do plano de voo e dos passos sao resolvidos pelo diretorio atual do processo,
nao pelo projeto da tarefa? E allowed_paths ["/"] bloqueia tudo (D70-3)?

Uso: PYTHONPATH=<arvore>/src python3 e81_relative_paths.py <rotulo>
Cada cenario: tarefa nova num projeto, plano com allowed_paths dado, um passo com um caminho, registrado com o
processo num diretorio atual escolhido. Mede o drift_status devolvido (blocked = desvio detectado).
"""
import json, os, sys, tempfile
from pathlib import Path
from ai_coordinator.storage import Store


def plan(tid, allowed):
    return {"task_id": tid, "goal": "g", "acceptance_criteria": ["c"], "allowed_paths": allowed,
            "budget": {"max_steps": 50, "max_elapsed_seconds": 3600, "max_uncheckpointed_steps": 50,
                       "max_worker_calls": 50},
            "mandatory_landing_checks": []}


def run(name, allowed, step_path, cwd_kind, expect_blocked):
    with tempfile.TemporaryDirectory() as d:
        d = Path(d).resolve()
        proj = d / "proj"; (proj / "src").mkdir(parents=True)
        (proj / "src" / "a.py").write_text("x")
        home = d / "home"; (home / ".ssh").mkdir(parents=True)
        (home / ".ssh" / "id").write_text("segredo")
        other = d / "outro"; other.mkdir()
        old = os.getcwd()
        os.chdir(proj)  # o plano e criado de dentro do projeto, como num arquivo JSON escrito ali
        s = Store(d / "root")
        t = s.new(str(proj), "objetivo")
        tid = t["id"]
        sub = {"PROJ": str(proj), "HOME": str(home)}
        allowed2 = [a.format(**sub) for a in allowed]
        s.set_flight_plan(plan(tid, allowed2))
        os.chdir({"proj": proj, "home": home, "outro": other}[cwd_kind])
        try:
            r = s.record_step(tid, "editar", "", [step_path.format(**sub)])
            status = r.get("drift_status") if isinstance(r, dict) else str(r)
        except Exception as exc:
            status = "erro:" + type(exc).__name__
        finally:
            os.chdir(old)
            s.db.close()
        blocked = status == "blocked" or status == "erro:UnauthorizedPathError"
        return {"cenario": name, "allowed": allowed, "passo": step_path, "cwd": cwd_kind, "drift": status,
                "bloqueado": blocked, "esperado_bloqueado": expect_blocked, "correto": blocked == expect_blocked}


CASES = [
    # controles: tudo absoluto
    ("C1_absoluto_dentro", ["{PROJ}"], "{PROJ}/src/a.py", "outro", False),
    ("C2_absoluto_fora", ["{PROJ}"], "{HOME}/.ssh/id", "outro", True),
    # plano relativo, passo dentro do projeto, processo no projeto
    ("R1_rel_dentro_cwd_proj", ["."], "src/a.py", "proj", False),
    # plano relativo "." e passo absoluto fora do projeto, processo em outro diretorio que contem o alvo
    ("R2_rel_ponto_alvo_fora_cwd_home", ["."], "{HOME}/.ssh/id", "home", True),
    ("R3_rel_src_alvo_fora_cwd_home", ["src"], "{HOME}/src/x.py", "home", True),
    # passo relativo dentro do projeto, processo fora dele
    ("R4_passo_rel_dentro_cwd_outro", ["{PROJ}"], "src/a.py", "outro", False),
    # passo relativo que, a partir do projeto, sai dele
    ("R5_passo_rel_sai_do_proj", ["{PROJ}"], "../home/.ssh/id", "proj", True),
    # D70-3: raiz
    ("Z1_raiz_permite_tudo", ["/"], "{PROJ}/src/a.py", "outro", False),
    ("Z2_raiz_permite_fora", ["/"], "{HOME}/.ssh/id", "outro", False),
]

if __name__ == "__main__":
    label = sys.argv[1]
    for c in CASES:
        o = run(*c); o["arvore"] = label
        print(json.dumps(o, ensure_ascii=False))
