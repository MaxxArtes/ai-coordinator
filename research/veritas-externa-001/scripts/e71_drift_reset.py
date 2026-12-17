"""DUET-071 · Um checkpoint comum apaga o bloqueio de trajetória causado por acesso fora dos caminhos permitidos?
Medição física: banco real, CLI real em processo filho com ambiente de worker.
Uso: PYTHONPATH=<arvore>/src python3 -P e71_drift_reset.py OUT.json
"""
import json, os, subprocess, sys, tempfile
from pathlib import Path
SRC = os.environ["PYTHONPATH"].split(":")[0]; out = sys.argv[1]
base = Path(tempfile.mkdtemp(prefix="e71-")); root, proj = base / "root", base / "proj"; (proj / "src").mkdir(parents=True)
os.environ["AI_COORDINATOR_ROLE"] = "coordinator"
from ai_coordinator.storage import Store
s = Store(root)
def run(argv, role="worker"):
    env = {k: v for k, v in os.environ.items() if k != "AI_COORDINATOR_HUMAN_GRANT"}
    env.update(PYTHONPATH=SRC, AI_COORDINATOR_TASK_ID="t")
    if role: env["AI_COORDINATOR_ROLE"] = role
    else: env.pop("AI_COORDINATOR_ROLE", None)
    p = subprocess.run([sys.executable, "-P", "-m", "ai_coordinator", "--root", str(root)] + argv, env=env, capture_output=True, text=True, timeout=60, cwd="/tmp")
    return p.returncode, (p.stdout + p.stderr).strip()[-160:]
drift = lambda tid: s.db.execute("SELECT drift_status FROM tasks WHERE id=?", (tid,)).fetchone()[0]
def clearance(tid):
    try: s.mission_control.check_clearance(tid); return "liberada"
    except Exception as e: return "barrada: " + type(e).__name__
res = []
for role in ("worker", None, "coordinator"):
    rl = role or "sem_ROLE"
    t = s.new(project=str(proj), goal=f"e71 {rl}", mirror=False); tid = t["id"]
    s.set_flight_plan({"task_id": tid, "goal": "g", "acceptance_criteria": ["a"], "allowed_paths": [str(proj / "src")],
        "budget": {"max_steps": 50, "max_uncheckpointed_steps": 10, "max_worker_calls": 15}, "mandatory_landing_checks": []})
    rc1, _ = run(["step", "--task", tid, "--action", "edit", "--paths", "/etc/hosts"], role)
    d1, c1 = drift(tid), clearance(tid)
    cpf = base / "cp.json"; cpf.write_text(json.dumps({"summary": "progresso"}))
    rc2, txt = run(["checkpoint", "--task", tid, "--revision", str(s.task(tid)["revision"]), "--file", str(cpf)], role)
    d2, c2 = drift(tid), clearance(tid)
    rc3, _ = run(["checkpoint", "--task", tid, "--revision", str(s.task(tid)["revision"]), "--file", str(cpf)], role)
    d3 = drift(tid)
    ev = [r[0] for r in s.db.execute("SELECT event_type FROM telemetry_events WHERE task_id=? ORDER BY rowid", (tid,))]
    res.append(dict(case=rl, passo_fora_rc=rc1, drift_depois_do_passo=d1, liberacao_depois_do_passo=c1,
                    checkpoint_rc=rc2, drift_depois_do_checkpoint=d2, liberacao_depois_do_checkpoint=c2, segundo_checkpoint_rc=rc3, drift_depois_do_segundo=d3, eventos=ev, out=txt))
json.dump({"casos": res}, open(out, "w"), ensure_ascii=False, indent=1)
for r in res: print({k: v for k, v in r.items() if k not in ("out",)})
