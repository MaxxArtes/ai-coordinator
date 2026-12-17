"""Mutações de P-D71: cada uma deve ser pega por tests/test_d71_drift_reset.py."""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path
TREE = Path(sys.argv[1]); TEST = Path(sys.argv[2])
ST = "src/ai_coordinator/storage.py"; CL = "src/ai_coordinator/cli.py"; MI = "src/ai_coordinator/mission.py"
MUTS = {
 "W1_sem_manter_bloqueio": (MI, 'if violated:\n                new_drift = DriftStatus.BLOCKED', 'if violated:\n                pass'),
 "W2_ancora_conta_tentativa_bloqueada": (MI, '"checkpoint_recorded_still_blocked"', '"checkpoint_recorded"'),
 "W3_vale_para_todos": (MI, 'DriftStatus.BLOCKED and os.environ.get("AI_COORDINATOR_ROLE") == "worker":', 'DriftStatus.BLOCKED:'),
 "W4_sem_ancora": (MI, 'AND event_type=? AND rowid>? LIMIT 1', 'AND event_type=? AND rowid>?*0 LIMIT 1'),
 "W5_sem_return": (MI, '"Checkpoint do worker nao limpa desvio de rota; resolucao cabe ao coordenador"\n            )\n            return', '"Checkpoint do worker nao limpa desvio de rota; resolucao cabe ao coordenador"\n            )'),
}
res = {}
for name, (rel, old, new) in MUTS.items():
    d = Path(tempfile.mkdtemp(prefix="m71_"))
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
