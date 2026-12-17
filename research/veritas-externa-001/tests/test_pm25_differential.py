"""P-M25 x base em bases pequenas: resultados idênticos (status, conteúdos, conflitos, retidos) para 7 principais.
Env: BASE_TREE (sem P-M25) e PATCH_TREE (com P-M25); SEEDS (padrão 30)."""
import json, os, subprocess, sys, tempfile
from pathlib import Path
SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "m25e_differential.py"

def _run(tree, n):
    out = tempfile.mktemp(suffix=".json")
    subprocess.run([sys.executable, "-P", str(SCRIPT), out, str(n)], check=True,
                   env={**os.environ, "PYTHONPATH": os.path.join(tree, "src")}, timeout=600)
    return json.load(open(out))

def test_same_answers_as_base_below_window():
    n = int(os.environ.get("SEEDS", "30"))
    a, b = _run(os.environ["BASE_TREE"], n), _run(os.environ["PATCH_TREE"], n)
    diffs = [(s, q) for s in a for q in a[s] if a[s][q] != b[s][q]]
    assert not diffs, diffs[:5]
