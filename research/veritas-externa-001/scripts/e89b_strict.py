"""DUET-089 E7: no modo estrito (P-H59, chave pública do humano registrada), a leitura de memória com papel
humano exige concessão. O motor de insights passa por fora? Nenhum agente real; textos inventados.

Uso: python3 -I -B e89b_strict.py <raiz_da_arvore_com_P-H59> [rotulo]
"""
import base64
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

root = sys.argv[1].rstrip("/")
LABEL = sys.argv[2] if len(sys.argv) > 2 else root.split("/")[-1]
sys.path.insert(0, root + "/src")
from cryptography.hazmat.primitives import serialization as S  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402
from ai_coordinator.storage import Store  # noqa: E402

MARCA = "PRIVADO_H89_A"


def emit(**kw):
    print(json.dumps({"arvore": LABEL, "e": "E7", **kw}, ensure_ascii=False), flush=True)


base = Path(tempfile.mkdtemp(prefix="e89b_")).resolve()
pa = base / "projA"
pa.mkdir()
store = Store(root=base / "coord")
# o humano gravou antes a lição privada (direto no ExperienceStore, como se tivesse concessão)
store.experience_store.record_experience(project_id=str(pa), problem_pattern="deploy do cache redis falha no pool",
                                         solution_pattern=MARCA + " usar a conta pessoal do dono",
                                         author="human", visibility="private_human")
# liga o modo estrito
raw = Ed25519PrivateKey.generate().public_key().public_bytes(S.Encoding.Raw, S.PublicFormat.Raw)
(store.root / "auth").mkdir(exist_ok=True)
(store.root / "auth" / "human_ed25519.pub").write_text(base64.b64encode(raw).decode() + "\n")


def tenta(nome, fn):
    try:
        r = fn()
        emit(item=nome, recusado=False, vazou=MARCA in json.dumps(r, ensure_ascii=False, default=str))
    except Exception as exc:  # noqa: BLE001
        emit(item=nome, recusado=True, motivo=type(exc).__name__ + ": " + str(exc)[:100])


# controles: as portas que P-H59 fechou
tenta("controle_find_experiences_humano", lambda: [r.to_dict() for r in store.find_experiences(
    project_id=str(pa), query_text="deploy cache redis", caller_role="human")])
tenta("controle_list_incubator_humano", lambda: [i.to_dict() for i in store.list_incubator(
    project_id=str(pa), caller_role="human")])

env = {k: v for k, v in os.environ.items() if not k.startswith("AI_COORDINATOR_")}
env.update({"PYTHONPATH": root + "/src", "PYTHONDONTWRITEBYTECODE": "1"})
cmd = [sys.executable, "-m", "ai_coordinator", "--root", str(base / "coord")]
for nome, args in (
    ("cli_experience_find_humano", ["experience", "--project", str(pa), "--find", "deploy cache redis",
                                    "--caller-role", "human"]),
    ("cli_insight_explore_padrao", ["insight", "--project", str(pa), "--explore", "deploy do cache redis"]),
    ("cli_insight_reevaluate_padrao", ["insight", "--project", str(pa), "--reevaluate", "deploy do cache redis falha"]),
    ("cli_insight_list_agente", ["insight", "--project", str(pa), "--list", "--caller-role", "agent"]),
):
    r = subprocess.run(cmd + args, capture_output=True, text=True, env=env, timeout=60, cwd=str(base))
    emit(item=nome, rc=r.returncode, vazou=MARCA in r.stdout, erro=r.stderr.strip()[-120:] or None)

# o agente recebe o insight ao retomar uma tarefa do projeto
try:
    task = store.new(goal="tarefa no projeto A", project=str(pa))
    emit(item="resume_agente", vazou=MARCA in json.dumps(store.resume(task["id"]), ensure_ascii=False, default=str))
except Exception as exc:  # noqa: BLE001
    emit(item="resume_agente", erro=repr(exc)[:160])
