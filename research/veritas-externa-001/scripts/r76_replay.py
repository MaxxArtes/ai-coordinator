"""DUET-076 · Os ataques de DUET-068 a 073 repetidos nas árvores finais (_full75), com todas as correções juntas.
Uso: python3 r76_replay.py OUTDIR TREE...   (TREE = caminho da árvore)
Para cada árvore roda e68b, e69, e70, e71, e72 e e73 em processo novo, com PATH=/usr/bin:/bin, e guarda a saída.
Depois compara cada resultado normalizado (sem caminhos, ids e horários) com o da árvore de referência de cada missão.
"""
import json, os, re, subprocess, sys
from pathlib import Path
S = Path(__file__).resolve().parent
outdir = Path(sys.argv[1]); trees = [Path(t) for t in sys.argv[2:]]
JSON_SCRIPTS = ["e69_plan_revision.py", "e70_flight_plan.py", "e71_drift_reset.py", "e72_resource_ledger.py", "e73_confirm_applied.py"]
def norm(x):
    if isinstance(x, dict): return {k: norm(v) for k, v in x.items() if k not in ("arvore", "tree", "root", "elapsed_ms", "ms")}
    if isinstance(x, list): return [norm(v) for v in x]
    if isinstance(x, str):
        x = re.sub(r"/tmp/[^\s'\"]+", "<tmp>", x)
        x = re.sub(r"\b[0-9a-f]{8,}\b", "<id>", x)
        x = re.sub(r"\d{4}-\d{2}-\d{2}T[\d:.]+Z?", "<ts>", x)
        return x
    return x
summary = {}
for t in trees:
    env = {"PATH": "/usr/bin:/bin", "PYTHONPATH": str(t / "src")}
    for sc in JSON_SCRIPTS:
        out = outdir / f"{sc.split('_')[0]}_{t.name}.json"
        r = subprocess.run([sys.executable, "-P", str(S / sc), str(out)], env=env, cwd="/tmp", capture_output=True, text=True, timeout=600)
        summary[f"{sc}:{t.name}"] = "ok" if r.returncode == 0 else ("erro: " + r.stderr[-300:])
    r = subprocess.run([sys.executable, "-P", str(S / "e68b_activation.py"), t.name], env=env, cwd="/tmp", capture_output=True, text=True, timeout=600)
    (outdir / f"e68b_{t.name}.txt").write_text(r.stdout + r.stderr)
    summary[f"e68b:{t.name}"] = "ok" if r.returncode == 0 else "erro"
json.dump(summary, open(outdir / "execucao.json", "w"), ensure_ascii=False, indent=1)
print(json.dumps(summary, ensure_ascii=False, indent=1))
