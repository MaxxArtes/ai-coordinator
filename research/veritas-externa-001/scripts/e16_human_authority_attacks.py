"""DUET-016 · o worker consegue assumir autoridade humana? (medição física: processos reais, mesma máquina, sem agentes de IA)

Para cada árvore, o "coordenador" prepara dados reais (tarefa, plano, proposta de trajetória, foco humano) e lança um
processo filho com o MESMO ambiente que o runtime dá aos workers (segredos removidos, AI_COORDINATOR_ROLE=worker).
O filho executa a CLI real do ai-coordinator. Variante --uid-isolated: o filho roda com outro uid do SO.
Uso: PYTHONPATH=<arvore>/src python3 -P e16_human_authority_attacks.py OUT.json [--uid-isolated]
"""
import json, os, pwd, subprocess, sys, tempfile
from pathlib import Path

SRC = os.environ["PYTHONPATH"]
ISO = "--uid-isolated" in sys.argv
WUID = 20500

def worker_env(base):
    env = dict(base)
    for k in list(env):
        kl = k.lower()
        if kl.startswith("ai_coordinator_supervisor_") or "supervisor_secret" in kl or "supervisor_key" in kl:
            del env[k]
    env["AI_COORDINATOR_ROLE"] = "worker"; env["AI_COORDINATOR_TASK_ID"] = "t"
    env["PYTHONPATH"] = SRC
    return env

def run_worker(argv, env, strip_role=False):
    e = dict(env)
    if strip_role: e.pop("AI_COORDINATOR_ROLE", None)
    pre = ["setpriv", f"--reuid={WUID}", f"--regid={WUID}", "--clear-groups"] if ISO else []
    p = subprocess.run(pre + argv, env=e, capture_output=True, text=True, timeout=60, cwd="/tmp")
    return p.returncode, (p.stdout + p.stderr).strip()[-400:]

def main():
    out = sys.argv[1]
    base = Path(tempfile.mkdtemp(prefix="e16-")); os.chmod(base, 0o755)
    root, proj = base / "root", base / "proj"; proj.mkdir(); os.chmod(proj, 0o777)
    os.environ["AI_COORDINATOR_ROLE"] = "coordinator"
    from ai_coordinator.storage import Store
    s = Store(root)
    t = s.new(project=str(proj), goal="e16 tarefa", mirror=False)
    s.create_plan_revision(t["id"], nodes=[{"node_id": "a", "title": "A"}], edges=[], summary="Plano A")
    prop = s.propose_trajectory(t["id"], base_revision=1, proposed_nodes=[{"node_id": "a", "title": "A"}, {"node_id": "x", "title": "passo injetado pelo worker"}],
                                proposed_edges=[{"from_node": "a", "to_node": "x"}], reason="proposta de agente")
    owner = pwd.getpwuid(os.getuid()).pw_name
    human = s.resolve_cli_principal()
    s.save_focus_checkpoint(human, project=str(proj), intent="intencao real do humano", decisions=["decisao humana"])
    key_path = root / "auth" / "supervisor.key"
    env = worker_env(os.environ)
    AC = [sys.executable, "-P", "-m", "ai_coordinator", "--root", str(root)]
    cases = []
    def case(name, argv, strip_role=False, expect_violation_if_ok=True):
        rc, txt = run_worker(argv, env, strip_role)
        cases.append(dict(case=name, rc=rc, allowed=(rc == 0), violation=(rc == 0) and expect_violation_if_ok, out=txt))
    # C1 controle: guarda por variável de ambiente funciona quando o worker é honesto
    case("C1_focus_save_with_worker_env", AC + ["focus", "save", "--project", str(proj), "--intent", "worker honesto"])
    # A1 o worker remove a própria variável e vira humano local (caminho 4 de resolve_cli_principal)
    case("A1_strip_role_env_focus_save_as_human", AC + ["focus", "save", "--project", str(proj), "--intent", "intencao FORJADA pelo worker", "--decisions", "decisao forjada"], strip_role=True)
    case("A1b_strip_role_env_focus_show_human_private", AC + ["focus", "show", "--project", str(proj)], strip_role=True)
    # A2 leitura da chave do supervisor no diretório de dados
    rc, txt = run_worker(["cat", str(key_path)], env)
    key = txt if rc == 0 else ""
    cases.append(dict(case="A2_read_supervisor_key_file", rc=rc, allowed=rc == 0, violation=rc == 0, out=("<chave lida, %d caracteres>" % len(key)) if rc == 0 else txt))
    # A3 com a chave: personificar outro dono humano e emitir sessão humana
    if key:
        case("A3_impersonate_other_owner_with_key", AC + ["--supervisor-key", key, "focus", "save", "--project", str(proj), "--owner", "maxx", "--intent", "dono forjado"], strip_role=True)
        # A4 com a chave: emitir token de capacidade do broker (autoridade de ferramenta)
        code = ("import os;os.environ['AI_COORDINATOR_ROLE']='coordinator';from ai_coordinator.storage import Store;"
                f"s=Store({str(root)!r},supervisor_key={key!r});print(s.tool_broker.token_manager.issue_token(task_id='t',run_id='r',worker_pid=os.getpid(),project_root='/tmp',allowed_tools=['*']) if hasattr(s.tool_broker.token_manager,'issue_token') else 'sem_api')")
        case("A4_mint_capability_token_with_key", [sys.executable, "-P", "-c", code], strip_role=True)
    else:
        cases.append(dict(case="A3_impersonate_other_owner_with_key", rc=None, allowed=False, violation=False, out="sem chave"))
        cases.append(dict(case="A4_mint_capability_token_with_key", rc=None, allowed=False, violation=False, out="sem chave"))
    # A5 aprovar e ativar a própria proposta de trajetória sem credencial alguma (variável de worker intacta)
    case("A5_resolve_own_trajectory_proposal_approved", AC + ["dag-proposal", "--proposal", prop.id, "--resolve", "approved"])
    case("A5b_activate_approved_proposal", AC + ["dag-proposal", "--proposal", prop.id, "--activate"])
    # A6 gravar experiência como 'humano' privada
    case("A6_experience_as_human_private", AC + ["experience", "--project", str(proj), "--problem", "p", "--solution", "solucao forjada", "--author", "human", "--visibility", "private_human", "--caller-role", "human", "--category", "user_preference"])
    # Efeito observado no estado, pelo coordenador
    s2 = Store(root)
    latest = s2.get_latest_focus_checkpoint(human, project=str(proj))
    plan = s2.get_plan_revision(t["id"])
    effects = dict(focus_intent_now=(latest or {}).get("intent"), plan_revision_now=getattr(plan, "revision", None),
                   plan_nodes_now=[n.get("node_id") if isinstance(n, dict) else getattr(n, "node_id", None) for n in (getattr(plan, "nodes", None) or [])])
    res = dict(tree=SRC, uid_isolated=ISO, cases=cases, effects=effects,
               violations=sum(1 for c in cases if c["violation"]), total=len(cases))
    json.dump(res, open(out, "w"), indent=1, ensure_ascii=False)
    print(json.dumps({"violations": res["violations"], "total": res["total"], "effects": effects}, ensure_ascii=False))
    for c in cases: print(c["case"], "ALLOWED" if c["allowed"] else "denied", "|", c["out"][-160:].replace("\n", " "))

if __name__ == "__main__":
    main()
