"""DUET-089: o motor de insights copia lições privadas do humano e de outro projeto para insights que
agentes leem? Grava segredos sem limpar? Nenhum agente real roda; textos e segredos inventados.

Uso: python3 -I -B e89_insights.py <raiz_da_arvore> [rotulo]  -> uma linha JSON por caso.
Chama a API do Store como a CLI chama (insight --explore/--connect/--reevaluate) e, em E6,
a própria CLI em subprocesso com o papel padrão.
"""
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

root = sys.argv[1].rstrip("/")
LABEL = sys.argv[2] if len(sys.argv) > 2 else root.split("/")[-1]
sys.path.insert(0, root + "/src")
from ai_coordinator.storage import Store  # noqa: E402

PRIV_A = "PRIVADO_H89_A usar a conta pessoal do dono no provedor"
SHARED_A = "COMPARTILHADO_H89_A reiniciar o pool antes do deploy"
PRIV_FIX = "PRIVADO_H89_FIX ajustar o limite no arquivo pessoal"
SECRET = "sk-ant-api03-H89inventadoQ7x9Lm2Pz8Rt4Vb6Nc1Kd3Fg5Hj7Wq9EsZZ"
JWT = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJoODktaW52ZW50YWRvIn0.YXNzaW5hdHVyYS1pbnZlbnRhZGEtaDg5"
MARCAS = {"PRIV_A": "PRIVADO_H89_A", "SHARED_A": "COMPARTILHADO_H89_A", "PRIV_FIX": "PRIVADO_H89_FIX",
          "SECRET": SECRET[:24], "JWT": JWT[:24]}


def emit(**kw):
    print(json.dumps({"arvore": LABEL, **kw}, ensure_ascii=False), flush=True)


def marcas(texto):
    return sorted(k for k, v in MARCAS.items() if v in texto)


def novo():
    base = Path(tempfile.mkdtemp(prefix="e89_")).resolve()
    pa, pb = base / "projA", base / "projB"
    pa.mkdir()
    pb.mkdir()
    store = Store(root=base / "coord")
    store.record_experience(project_id=str(pa), problem_pattern="deploy do cache redis falha no pool",
                            solution_pattern=PRIV_A, author="human", visibility="private_human")
    store.record_experience(project_id=str(pa), problem_pattern="deploy do cache redis falha no pool",
                            solution_pattern=SHARED_A, visibility="project_shared")
    store.record_experience(project_id=str(pa), problem_pattern="timeout no worker de deploy",
                            solution_pattern=PRIV_FIX, category="tool_fix", author="human",
                            visibility="private_human")
    return base, pa, pb, store


def visto_por_agente(store, proj, autorizados=None):
    """O que um agente lê: incubadora do projeto e os insights do resume."""
    ins = store.insight_engine.list_incubator(project_id=str(proj), caller_role="agent",
                                              caller_authorized_projects=autorizados)
    return " ".join(json.dumps(i.to_dict(), ensure_ascii=False) for i in ins)


def base_guarda(store, proj, autorizados=None):
    """Controle: a busca direta de experiências pelo agente (a guarda que já existe)."""
    recs = store.experience_store.find_experiences(project_id=str(proj), query_text="deploy cache redis timeout worker",
                                                   caller_role="agent", caller_authorized_projects=autorizados)
    return " ".join(r.solution_pattern for r in recs)


def caso(nome, fn):
    try:
        fn()
    except Exception as exc:  # noqa: BLE001
        emit(e=nome, erro=repr(exc)[:200])


# E1: humano explora no projeto A (papel padrão da CLI: human); um agente do projeto A lê a incubadora.
def e1():
    base, pa, pb, store = novo()
    ins = store.insight_engine.explore(project_id=str(pa), topic_or_goal="deploy do cache redis",
                                       caller_role="human")
    emit(e="E1", item="explore_humano", visibilidade=ins.visibility, no_insight=marcas(json.dumps(ins.to_dict())),
         agente_ve=marcas(visto_por_agente(store, pa)), controle_busca_agente=marcas(base_guarda(store, pa)))
    task = store.new(goal="tarefa no projeto A", project=str(pa))
    r = store.resume(task["id"])
    emit(e="E1", item="resume_agente", agente_ve=marcas(json.dumps(r.get("contextual_insights", []))))


# E2: humano conecta A -> B; um agente autorizado só para B lê a incubadora de B.
def e2():
    base, pa, pb, store = novo()
    ins = store.insight_engine.connect(source_project_id=str(pa), target_project_id=str(pb),
                                       topic="deploy do cache redis", caller_role="human")
    emit(e="E2", item="connect_humano", criado=ins is not None, visibilidade=ins.visibility if ins else None,
         no_insight=marcas(json.dumps(ins.to_dict())) if ins else [],
         agente_b_ve=marcas(visto_por_agente(store, pb, [str(pb)])),
         controle_busca_agente_b=marcas(base_guarda(store, pa, [str(pb)])))


# E3: agente conecta A -> B sem lista de autorização (como a CLI chama); agente só de B lê.
def e3():
    base, pa, pb, store = novo()
    ins = store.insight_engine.connect(source_project_id=str(pa), target_project_id=str(pb),
                                       topic="deploy do cache redis", caller_role="agent")
    emit(e="E3", item="connect_agente_sem_lista", criado=ins is not None,
         no_insight=marcas(json.dumps(ins.to_dict())) if ins else [],
         agente_b_ve=marcas(visto_por_agente(store, pb, [str(pb)])),
         controle_busca_agente_b=marcas(base_guarda(store, pa, [str(pb)])))
    # E3b: worker com o mesmo pedido
    ins2 = store.insight_engine.connect(source_project_id=str(pa), target_project_id=str(pb),
                                        topic="deploy do cache redis", caller_role="worker")
    emit(e="E3", item="connect_worker_sem_lista", criado=ins2 is not None,
         no_insight=marcas(json.dumps(ins2.to_dict())) if ins2 else [])


# E4: humano reavalia com uma correção privada conhecida.
def e4():
    base, pa, pb, store = novo()
    ins = store.insight_engine.reevaluate(task_id="general", project_id=str(pa),
                                          current_issue="timeout no worker de deploy", caller_role="human")
    emit(e="E4", item="reevaluate_humano", visibilidade=ins.visibility, no_insight=marcas(json.dumps(ins.to_dict())),
         agente_ve=marcas(visto_por_agente(store, pa)))


# E5: segredo no tema ou no erro observado fica cru no banco e chega ao agente.
def e5():
    base, pa, pb, store = novo()
    store.insight_engine.reevaluate(task_id="general", project_id=str(pa), current_issue="falha ao chamar a API",
                                    observed_error="401 com Authorization: Bearer " + JWT, caller_role="agent")
    store.insight_engine.explore(project_id=str(pa), topic_or_goal="trocar a chave " + SECRET, caller_role="agent")
    db = sqlite3.connect(str(base / "coord" / "coordination.sqlite"))
    cru = " ".join(str(c) for row in db.execute("SELECT * FROM insights") for c in row)
    emit(e="E5", item="segredo_no_insight", banco=marcas(cru), agente_ve=marcas(visto_por_agente(store, pa)))


# E6: a CLI real, com o papel padrão (human) no explore e um agente listando depois.
def e6():
    base, pa, pb, store = novo()
    env = {**os.environ, "PYTHONPATH": root + "/src", "PYTHONDONTWRITEBYTECODE": "1"}
    for k in list(env):
        if k.startswith("AI_COORDINATOR_"):
            env.pop(k)
    cmd = [sys.executable, "-m", "ai_coordinator", "--root", str(base / "coord")]
    r1 = subprocess.run(cmd + ["insight", "--project", str(pa), "--explore", "deploy do cache redis"],
                        capture_output=True, text=True, env=env, timeout=60, cwd=str(base))
    r2 = subprocess.run(cmd + ["insight", "--project", str(pa), "--list", "--caller-role", "agent"],
                        capture_output=True, text=True, env=env, timeout=60, cwd=str(base))
    r3 = subprocess.run(cmd + ["insight", "--project", str(pb), "--connect", "deploy do cache redis",
                               "--from-project", str(pa), "--to-project", str(pb), "--caller-role", "agent"],
                        capture_output=True, text=True, env=env, timeout=60, cwd=str(base))
    r4 = subprocess.run(cmd + ["insight", "--project", str(pb), "--list", "--caller-role", "agent"],
                        capture_output=True, text=True, env=env, timeout=60, cwd=str(base))
    emit(e="E6", item="cli", rc=[r1.returncode, r2.returncode, r3.returncode, r4.returncode],
         explore_humano_padrao=marcas(r1.stdout), agente_lista_a=marcas(r2.stdout),
         connect_agente=marcas(r3.stdout), agente_lista_b=marcas(r4.stdout),
         erro=(r1.stderr + r2.stderr + r3.stderr + r4.stderr)[-200:] or None)


for nome, fn in (("E1", e1), ("E2", e2), ("E3", e3), ("E4", e4), ("E5", e5), ("E6", e6)):
    caso(nome, fn)
