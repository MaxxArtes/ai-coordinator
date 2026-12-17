"""Mutações de P-C73: cada uma deve ser pega por tests/test_c73_confirm_applied_guard.py."""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path
TREE = Path(sys.argv[1]); TEST = Path(sys.argv[2])
ST = "src/ai_coordinator/storage.py"; CL = "src/ai_coordinator/cli.py"
MUTS = {
 "U1_worker_resolve_incerto": (ST, 'raise HumanWorkspaceAccessDenied("Worker nao pode resolver recurso incerto confirmando aplicacao")', 'pass'),
 "U2_qualquer_estado": (ST, 'elif st not in (ResourceState.INTENT_RECORDED, ResourceState.APPLIED):', 'elif False:'),
 "U3_compensado_permitido": (ST, '(ResourceState.INTENT_RECORDED, ResourceState.APPLIED)', '(ResourceState.INTENT_RECORDED, ResourceState.APPLIED, ResourceState.COMPENSATED)'),
 "U4_sem_arquivo_aceito": (ST, 'if not os.path.isfile(path):', 'if False:'),
 "U5_hash_nao_conferido": (ST, 'if post_hash is not None and compute_sha256(path) != post_hash:', 'if False:'),
 "U6_aplicado_recusado": (ST, '(ResourceState.INTENT_RECORDED, ResourceState.APPLIED)', '(ResourceState.INTENT_RECORDED,)'),
 "U7_coordenador_barrado": (ST, 'if os.environ.get("AI_COORDINATOR_ROLE") == "worker":\n                        raise HumanWorkspaceAccessDenied("Worker nao pode resolver', 'if True:\n                        raise HumanWorkspaceAccessDenied("Worker nao pode resolver'),
}
res = {}
for name, (rel, old, new) in MUTS.items():
    d = Path(tempfile.mkdtemp(prefix="m73_"))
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
