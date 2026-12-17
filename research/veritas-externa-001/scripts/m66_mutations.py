"""Mutações de P-H66: cada uma enfraquece a regra de ativação; test_h66_activation.py deve reprovar.
Uso: python3 m65_mutations.py ARVORE TESTE"""
import shutil, subprocess, sys, tempfile
from pathlib import Path
TREE, TEST = Path(sys.argv[1]), sys.argv[2]
MUT = {
 "W1_sem_regra_de_worker": ("storage.py", '        if os.environ.get("AI_COORDINATOR_ROLE") == "worker":\n            raise HumanWorkspaceAccessDenied("Worker nao pode ativar proposta de trajetoria")\n', ""),
 "W2_sem_concessao": ("storage.py", "            self._require_human_grant(\n                _human_authority.OP_DAG_APPROVE,\n                project=(task_row[\"project\"] if task_row else None),\n                grant=human_grant,\n            )\n        with self.transaction():", "        with self.transaction():"),
 "W3_operacao_errada": ("storage.py", "            self._require_human_grant(\n                _human_authority.OP_DAG_APPROVE,\n                project=(task_row[\"project\"] if task_row else None),\n                grant=human_grant,\n            )\n        with self.transaction():", "            self._require_human_grant(\n                _human_authority.OP_HUMAN_WORKSPACE,\n                project=(task_row[\"project\"] if task_row else None),\n                grant=human_grant,\n            )\n        with self.transaction():"),
 "W4_cli_ignora_concessao": ("cli.py", ', human_grant=getattr(args, "human_grant", None))\n                emit(new_rev.to_dict())', ')\n                emit(new_rev.to_dict())'),
}
caught = 0
for name, (fn, a, b) in MUT.items():
    with tempfile.TemporaryDirectory() as td:
        t = Path(td) / "t"; shutil.copytree(TREE / "src", t / "src"); shutil.copytree(TREE / "tests", t / "tests")
        f = t / "src/ai_coordinator" / fn; s = f.read_text()
        assert s.count(a) == 1, name
        f.write_text(s.replace(a, b, 1))
        p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(t / "tests" / TEST)], cwd=t,
                           env={"PYTHONPATH": str(t / "src"), "PATH": "/usr/bin:/bin", "HOME": td}, capture_output=True, text=True, timeout=120)
        last = (p.stdout.strip().splitlines() or ["?"])[-1]
        ok = p.returncode != 0; caught += ok
        print(name, "PEGA" if ok else "ESCAPA", "|", last)
print(f"{caught}/{len(MUT)} pegas")
