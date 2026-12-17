"""Mutações de P-L72: cada uma deve ser pega por tests/test_l72_resource_ledger_guard.py."""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path
TREE = Path(sys.argv[1]); TEST = Path(sys.argv[2])
ST = "src/ai_coordinator/storage.py"; CL = "src/ai_coordinator/cli.py"
MUTS = {
 "V1_worker_retem": (ST, 'raise HumanWorkspaceAccessDenied("Worker nao pode reter recurso")', 'pass'),
 "V2_qualquer_estado": (ST, 'if st not in (ResourceState.APPLIED, ResourceState.RETAINED, ResourceState.UNCERTAIN):', 'if False:'),
 "V3_compensado_permitido": (ST, '(ResourceState.APPLIED, ResourceState.RETAINED, ResourceState.UNCERTAIN)', '(ResourceState.APPLIED, ResourceState.RETAINED, ResourceState.UNCERTAIN, ResourceState.COMPENSATED)'),
 "V4_prepare_sem_guarda": (ST, 'raise HumanWorkspaceAccessDenied("Worker nao pode autorizar compensacao de recurso protegido")\n        with self.transaction():\n            return self.resource_ledger.prepare_compensation', 'pass\n        with self.transaction():\n            return self.resource_ledger.prepare_compensation'),
 "V5_apply_sem_guarda": (ST, 'raise HumanWorkspaceAccessDenied("Worker nao pode autorizar compensacao de recurso protegido")\n        with self.transaction():\n            return self.resource_ledger.apply_compensation_step', 'pass\n        with self.transaction():\n            return self.resource_ledger.apply_compensation_step'),
}
res = {}
for name, (rel, old, new) in MUTS.items():
    d = Path(tempfile.mkdtemp(prefix="m72_"))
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
