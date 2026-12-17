"""Mutações de P-R69: cada uma deve ser pega por tests/test_r69_plan_revision_guard.py."""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path
TREE = Path(sys.argv[1]); TEST = Path(sys.argv[2])
ST = "src/ai_coordinator/storage.py"; CL = "src/ai_coordinator/cli.py"
MUTS = {
 "Y1_sem_bloqueio_worker": (ST, 'if os.environ.get("AI_COORDINATOR_ROLE") == "worker":\n            raise HumanWorkspaceAccessDenied("Worker nao pode criar revisao de plano")', 'pass'),
 "Y2_sem_concessao": (ST, '''            self._require_human_grant(
                _human_authority.OP_DAG_APPROVE,
                project=(task_row["project"] if task_row else None),
                grant=human_grant,
            )
            has_required''', '''            has_required'''),
 "Y3_sem_regra_de_invariante": (ST, 'if has_required is not None and (', 'if False and ('),
 "Y4_qualquer_token": (ST, '''            if has_required is not None and (
                not admin_token or not hmac.compare_digest(str(admin_token).strip(), self.admin_token)
            ):''', '''            if has_required is not None and not admin_token:'''),
 "Y5_ativacao_pelo_caminho_publico": (ST, 'new_rev = self._create_plan_revision(\n                task_id=task_id,', 'new_rev = self.create_plan_revision(\n                task_id=task_id,'),
 "Y6_sempre_tratar_como_troca": (ST, 'if active is not None:\n            task_row', 'if True:\n            task_row'),
 "Y7_cli_sem_concessao": (CL, 'parent_revision=args.parent_revision, human_grant=getattr(args, "human_grant", None))', 'parent_revision=args.parent_revision)'),
}
res = {}
for name, (rel, old, new) in MUTS.items():
    d = Path(tempfile.mkdtemp(prefix="m69_"))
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
