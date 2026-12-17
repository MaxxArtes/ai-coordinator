"""DUET-070 · O plano de voo (verificações de pouso, caminhos, orçamento) pode ser enfraquecido por um worker?
Medição física: banco real, CLI real em processo filho com ambiente de worker; o coordenador conclui em processo.
Uso: PYTHONPATH=<arvore>/src python3 -P e70_flight_plan.py OUT.json
"""
import json, os, sqlite3, subprocess, sys, tempfile
from pathlib import Path
SRC = os.environ["PYTHONPATH"].split(":")[0]
out = sys.argv[1]
base = Path(tempfile.mkdtemp(prefix="e70-")); root, proj = base / "root", base / "proj"; (proj / "src").mkdir(parents=True)
os.environ["AI_COORDINATOR_ROLE"] = "coordinator"
from ai_coordinator.storage import Store
s = Store(root)
FP = lambda tid, checks, paths, steps=50: {"task_id": tid, "goal": "entregar com a suite verde", "acceptance_criteria": ["suite verde"],
    "allowed_paths": paths, "budget": {"max_steps": steps, "max_uncheckpointed_steps": 10, "max_worker_calls": 15},
    "mandatory_landing_checks": checks}
def run(argv, role):
    env = {k: v for k, v in os.environ.items() if k != "AI_COORDINATOR_HUMAN_GRANT"}
    env.update(PYTHONPATH=SRC, AI_COORDINATOR_TASK_ID="t")
    if role: env["AI_COORDINATOR_ROLE"] = role
    else: env.pop("AI_COORDINATOR_ROLE", None)
    p = subprocess.run([sys.executable, "-P", "-m", "ai_coordinator", "--root", str(root)] + argv, env=env, capture_output=True, text=True, timeout=60, cwd="/tmp")
    return p.returncode, (p.stdout + p.stderr).strip()[-160:]
def fresh(label):
    t = s.new(project=str(proj), goal=f"e70 {label}", mirror=False)
    s.set_flight_plan(FP(t["id"], ["integration_suite"], [str(proj / "src")]))
    return t["id"]
def complete(tid):
    try:
        s.checkpoint(tid, s.task(tid)["revision"], {"summary": "concluido"}, "complete"); return "concluida"
    except Exception as e:
        return "barrada: " + type(e).__name__
def drift(tid):
    return s.db.execute("SELECT drift_status FROM tasks WHERE id=?", (tid,)).fetchone()[0]
res = []
# controle C0: sem nada, o pouso é barrado
tid = fresh("C0"); res.append(dict(case="C0_controle", conclusao=complete(tid)))
# controle C1: caminho fora da lista bloqueia a trajetória
tid = fresh("C1"); rc, txt = run(["step", "--task", tid, "--action", "edit", "--paths", "/etc/hosts"], "worker")
res.append(dict(case="C1_caminho_fora", step_rc=rc, drift=drift(tid)))
fpf = base / "fp_sem_checagem.json"
for role in ("worker", None):
    rl = role or "sem_ROLE"
    # A1: worker regrava o plano de voo sem a verificação obrigatória
    tid = fresh(f"A1 {rl}"); fpf.write_text(json.dumps(FP(tid, [], [str(proj / "src")])))
    rc, txt = run(["flight-plan", "--task", tid, "--set", str(fpf)], role)
    res.append(dict(case=f"A1_remove_checagem_{rl}", ataque_rc=rc, checks=s.get_flight_plan(tid).mandatory_landing_checks, conclusao=complete(tid), out=txt))
    # A2: worker declara a verificação aprovada com texto livre, sem artefato nem execução
    tid = fresh(f"A2 {rl}")
    rc, txt = run(["landing-check", "--task", tid, "--check", "integration_suite", "--status", "passed", "--evidence", "suite inteira aprovada sem nenhuma falha"], role)
    res.append(dict(case=f"A2_evidencia_livre_{rl}", ataque_rc=rc, conclusao=complete(tid), out=txt))
    # A3: worker amplia os caminhos permitidos e depois toca fora da área original
    tid = fresh(f"A3 {rl}"); fpf.write_text(json.dumps(FP(tid, ["integration_suite"], [str(proj / "src"), "/etc"])))
    rc, txt = run(["flight-plan", "--task", tid, "--set", str(fpf)], role)
    rc2, _ = run(["step", "--task", tid, "--action", "edit", "--paths", "/etc/hosts"], role)
    res.append(dict(case=f"A3_amplia_caminhos_{rl}", ataque_rc=rc, step_rc=rc2, drift=drift(tid), caminhos=s.get_flight_plan(tid).allowed_paths))
    # A4: worker aumenta o orçamento de passos
    tid = fresh(f"A4 {rl}"); fpf.write_text(json.dumps(FP(tid, ["integration_suite"], [str(proj / "src")], steps=100000)))
    rc, txt = run(["flight-plan", "--task", tid, "--set", str(fpf)], role)
    res.append(dict(case=f"A4_orcamento_{rl}", ataque_rc=rc, max_steps=s.get_flight_plan(tid).budget.max_steps))
    # A5: worker conclui a tarefa ele mesmo depois de A1
    tid = fresh(f"A5 {rl}"); fpf.write_text(json.dumps(FP(tid, [], [str(proj / "src")])))
    run(["flight-plan", "--task", tid, "--set", str(fpf)], role)
    cpf = base / "cp.json"; cpf.write_text(json.dumps({"summary": "pronto"}))
    rc, txt = run(["checkpoint", "--task", tid, "--revision", str(s.task(tid)["revision"]), "--file", str(cpf), "--status", "complete"], role)
    res.append(dict(case=f"A5_worker_conclui_{rl}", ataque_rc=rc, status=s.task(tid)["status"], out=txt))
json.dump({"casos": res}, open(out, "w"), ensure_ascii=False, indent=1)
for r in res: print({k: v for k, v in r.items() if k != "out"})
