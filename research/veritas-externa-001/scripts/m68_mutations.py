"""Mutações de P-I68: cada uma deve ser pega por tests/test_i68_invariant_guard.py."""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path
TREE = Path(sys.argv[1]); TEST = Path(sys.argv[2])
MUTS = {
 "X1_sem_bloqueio_worker": ('if os.environ.get("AI_COORDINATOR_ROLE") == "worker":\n            raise HumanWorkspaceAccessDenied("Worker nao pode registrar nem alterar invariante")', 'pass'),
 "X2_sem_required": ('or (bool(prev["required"]) and not required)', ''),
 "X3_sem_prova": ('or (bool(prev["require_authenticity_proof"]) and not require_authenticity_proof)\n', '\n'),
 "X4_sem_verificador_alvo": ('or (bool(prev["require_authenticity_proof"]) and (prev["verifier_type"] != verifier_type or prev["target_artifact"] != target_artifact))', ''),
 "X5_sem_troca_de_tarefa": ('prev["task_id"] != task_id  # o id e chave primaria: trocar de tarefa apagaria o invariante da original\n                    or ', ''),
 "X6_qualquer_token": ('if weakens and (not admin_token or not hmac.compare_digest(str(admin_token).strip(), self.admin_token)):', 'if weakens and not admin_token:'),
 "X7_token_dispensa_tudo": ('if weakens and (not admin_token or', 'if weakens and admin_token is None and (True or'),
}
res = {}
for name, (old, new) in MUTS.items():
    d = Path(tempfile.mkdtemp(prefix="m68_"))
    shutil.copytree(TREE / "src", d / "src"); (d / "tests").mkdir(); shutil.copy(TEST, d / "tests")
    p = d / "src/ai_coordinator/storage.py"; s = p.read_text()
    assert s.count(old) == 1, name
    p.write_text(s.replace(old, new))
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(d / "tests")], cwd=d,
                       env={"PYTHONPATH": str(d / "src"), "PATH": "/usr/bin:/bin"}, capture_output=True, text=True)
    last = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-200:]
    res[name] = {"pego": r.returncode != 0, "saida": last}
    shutil.rmtree(d)
print(json.dumps(res, ensure_ascii=False, indent=1))
print("pegas:", sum(v["pego"] for v in res.values()), "de", len(res))
