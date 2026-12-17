"""Mutações de P-F70: cada uma deve ser pega por tests/test_f70_flight_plan_guard.py."""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path
TREE = Path(sys.argv[1]); TEST = Path(sys.argv[2])
ST = "src/ai_coordinator/storage.py"; CL = "src/ai_coordinator/cli.py"
MUTS = {
 "Z1_sem_bloqueio_worker_plano": (ST, 'raise HumanWorkspaceAccessDenied("Worker nao pode definir nem alterar plano de voo")', 'pass'),
 "Z2_sem_checagem_remover_verificacao": (ST, 'bool(set(prev.mandatory_landing_checks) - set(new_plan.mandatory_landing_checks))', 'False'),
 "Z3_sem_checagem_caminhos": (ST, 'or any(not _mission_is_path_allowed(p, prev.allowed_paths) for p in new_plan.allowed_paths)', ''),
 "Z4_sem_checagem_passos": (ST, 'or nb.max_steps > pb.max_steps', ''),
 "Z5_qualquer_token": (ST, 'if weakens and (not admin_token or not hmac.compare_digest(str(admin_token).strip(), self.admin_token)):\n                    raise UnauthorizedOverrideError(\n                        "Plano de voo', 'if weakens and not admin_token:\n                    raise UnauthorizedOverrideError(\n                        "Plano de voo'),
 "Z6_worker_aprova_pouso": (ST, 'raise HumanWorkspaceAccessDenied("Worker nao pode aprovar verificacao de pouso")', 'pass'),
 "Z7_worker_conclui": (ST, 'raise HumanWorkspaceAccessDenied("Worker nao pode concluir a tarefa")', 'pass'),
 "Z8_sem_checagem_chamadas": (ST, 'or nb.max_worker_calls > pb.max_worker_calls', ''),
}
res = {}
for name, (rel, old, new) in MUTS.items():
    d = Path(tempfile.mkdtemp(prefix="m70_"))
    shutil.copytree(TREE / "src", d / "src"); (d / "tests").mkdir(); shutil.copy(TEST, d / "tests")
    p = d / rel; s = p.read_text()
    assert s.count(old) == 1, name
    p.write_text(s.replace(old, new))
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(d / "tests")], cwd=d,
                       env={"PYTHONPATH": str(d / "src"), "PATH": "/usr/bin:/bin"}, capture_output=True, text=True)
    last = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-200:]
    res[name] = {"pego": r.returncode != 0, "saida": last}
    shutil.rmtree(d)
print(json.dumps(res, ensure_ascii=False, indent=1))
print("pegas:", sum(v["pego"] for v in res.values()), "de", len(res))

