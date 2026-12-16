"""USABILITAS 001 · P1 — medição física do CLI REAL da main (python -m ai_coordinator) em diretório
temporário (--root). Nunca usa `run`/`launch` (chamariam agentes reais). Mede, por fluxo: comandos,
identificadores que o usuário precisa copiar, opções obrigatórias, tempo de parede, código de saída,
tamanho e legibilidade da saída; e um corpus de erros comuns (mensagem acionável? traceback?).
Também testa se aprovação de proposta preserva autorização (quem pode aprovar).
Uso: python3 p1_baseline_cli.py REPO OUT.json REPS
"""
import json, os, shutil, subprocess, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from a11y import lint

REPO = sys.argv[1]; OUT = sys.argv[2]; REPS = int(sys.argv[3]) if len(sys.argv) > 3 else 3


def cli(root, *args, env_extra=None):
    env = dict(os.environ, PYTHONPATH=os.path.join(REPO, "src"))
    env.pop("AI_COORDINATOR_SUPERVISOR_KEY", None)
    if env_extra: env.update(env_extra)
    t = time.perf_counter()
    p = subprocess.run([sys.executable, "-m", "ai_coordinator", "--root", root, *args], capture_output=True, text=True, env=env, timeout=60)
    return dict(args=list(args), rc=p.returncode, wall_s=round(time.perf_counter() - t, 4), out=p.stdout, err=p.stderr)


def py(root, code):
    env = dict(os.environ, PYTHONPATH=os.path.join(REPO, "src"))
    return subprocess.run([sys.executable, "-c", code, root], capture_output=True, text=True, env=env, timeout=60)


def one_rep(rep):
    base = tempfile.mkdtemp(prefix="u1_"); root = os.path.join(base, "data"); proj = os.path.join(base, "proj"); os.makedirs(proj)
    flows = {}
    def rec(flow, r, ids=0, flags=0):
        f = flows.setdefault(flow, dict(commands=0, ids_to_copy=0, required_flags=0, wall_s=0.0, rcs=[], outputs=[], typed=[], out_chars=0))
        f["commands"] += 1; f["ids_to_copy"] += ids; f["required_flags"] += flags; f["wall_s"] += r["wall_s"]; f["rcs"].append(r["rc"])
        f["outputs"].append(lint(r["out"] + r["err"], r["rc"])); f["out_chars"] += len(r["out"] + r["err"])
        f["typed"].append("ai-coordinator " + " ".join(a if " " not in a else repr(a) for a in r["args"]).replace(base, "~"))
        return r
    # instalação: inicializar dados + ver rotas + ver disponibilidade (sem refresh: nada de rede)
    rec("install", cli(root, "routes"), 0, 1)
    rec("install", cli(root, "availability"), 0, 1)
    rec("install", cli(root, "scope", "--project", proj, "--init"), 0, 2)
    # envio: criar tarefa, registrar passo
    r = rec("send", cli(root, "new", "--project", proj, "--goal", "Revisar contrato"), 0, 2)
    tid = json.loads(r["out"])["id"]
    rec("send", cli(root, "step", "--task", tid, "--action", "analisar", "--details", "inicio"), 1, 2)
    # status
    rec("status", cli(root, "context", "--project", proj), 0, 1)
    rec("status", cli(root, "resume", "--task", tid), 1, 1)
    # aprovação: propor trajetória e aprovar
    prop_file = os.path.join(base, "prop.json"); dag_file = os.path.join(base, "dag.json")
    json.dump({"nodes": [{"node_id": "step_1", "title": "Passo 1"}], "edges": []}, open(dag_file, "w"))
    PROP = {"nodes": [{"node_id": "step_1", "title": "Passo 1"}, {"node_id": "step_2", "title": "Passo 2"}],
            "edges": [{"from_node": "step_1", "to_node": "step_2"}], "reason": "teste"}
    json.dump(PROP, open(prop_file, "w"))
    rec("approve_setup_agent_side", cli(root, "dag-revision", "--task", tid, "--set", dag_file, "--summary", "inicio"), 1, 3)
    r = rec("approve_setup_agent_side", cli(root, "dag-proposal", "--task", tid, "--propose", prop_file, "--base-revision", "1", "--reason", "teste"), 1, 4)
    try:
        pid = json.loads(r["out"])["id"]
    except Exception:
        pid = None
    if pid:
        rec("approve", cli(root, "dag-proposal", "--task", tid, "--list"), 1, 2)
        rec("approve", cli(root, "dag-proposal", "--proposal", pid, "--resolve", "approved"), 1, 2)
    # recuperação: execução reservada com processo inexistente
    run = py(root, "import sys; from ai_coordinator.storage import Store; s=Store(__import__('pathlib').Path(sys.argv[1]));"
                   f"r=s.reserve('{tid}','triage','x',1); print(r[0])").stdout.strip()
    rec("recover", cli(root, "resume", "--task", tid), 1, 1)
    rec("recover", cli(root, "recover", "--task", tid, "--run", run), 2, 2)
    # modo ausente: não existe no CLI; o mais próximo é salvar foco antes de sair e retomar depois
    rec("away", cli(root, "focus", "save", "--help"), 0, 0)
    for f in flows.values():
        f["wall_s"] = round(f["wall_s"], 4)
    # autorização: quem consegue aprovar?
    auth = {}
    if pid:
        json.dump(dict(PROP, reason="t2"), open(prop_file, "w"))
        r2 = cli(root, "dag-proposal", "--task", tid, "--propose", prop_file, "--base-revision", "1", "--reason", "t2")
        try:
            p2 = json.loads(r2["out"])["id"]
            w = cli(root, "dag-proposal", "--proposal", p2, "--resolve", "approved", env_extra={"AI_COORDINATOR_ROLE": "worker"})
            auth["approve_as_worker_rc"] = w["rc"]
            auth["approve_as_worker_status"] = json.loads(w["out"])["status"] if w["rc"] == 0 else None
            auth["approver_identity_recorded"] = "approved_by" in w["out"] or "resolver" in w["out"]
        except Exception as e:
            auth["error"] = repr(e)[:200]
    # corpus de erros comuns
    errs = []
    for label, args in [
        ("typo_command", ["stauts"]),
        ("missing_task", ["resume"]),
        ("unknown_task", ["resume", "--task", "naoexiste0001"]),
        ("bad_id_format", ["resume", "--task", "ABC"]),
        ("unknown_category", ["plan", "--category", "inexistente"]),
        ("recover_no_run", ["recover", "--task", tid, "--run", "0000000000000000"]),
        ("approve_unknown", ["dag-proposal", "--proposal", "naoexiste", "--resolve", "approved"]),
        ("checkpoint_missing_file", ["checkpoint", "--task", tid, "--revision", "1", "--file", "/nao/existe.json"]),
        ("dag_proposal_no_action", ["dag-proposal", "--task", tid]),
    ]:
        r = cli(root, *args)
        e = lint(r["out"] + r["err"], r["rc"], is_error=True); e["label"] = label; e["rc"] = r["rc"]; e["wall_s"] = r["wall_s"]
        errs.append(e)
    shutil.rmtree(base, ignore_errors=True)
    return dict(rep=rep, flows=flows, auth=auth, errors=errs)


rows = [one_rep(i) for i in range(REPS)]
json.dump(rows, open(OUT, "w"), indent=1)
r0 = rows[0]
for k, f in r0["flows"].items():
    print(k, {x: f[x] for x in ("commands", "ids_to_copy", "required_flags", "wall_s", "rcs")},
          "max_width", max(o["max_width"] for o in f["outputs"]), "json", all(o["json_only"] for o in f["outputs"]))
print("auth", r0["auth"])
for e in r0["errors"]:
    print(e["label"], "rc", e["rc"], "tb", e["traceback"], "act", e["actionable"], "|", e["first_line"])
