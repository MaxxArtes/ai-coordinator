"""Mutações de P-E63: devolve cada import ao topo do módulo; test_e63_lazy_stdlib.py deve reprovar."""
import shutil, subprocess, sys, tempfile
from pathlib import Path
TREE, TEST = Path(sys.argv[1]), sys.argv[2]
MUT = {
 "Y1_urllib_no_topo": ("ai_memory_adapter.py", "import uuid\n", "import urllib.request\nimport uuid\n"),
 "Y2_tomllib_no_topo": ("cli.py", "import json\n", "import json\nimport tomllib\n"),
 "Y3_scope_sem_import": ("cli.py", "            import tomllib  # so quando ha marcador (D63-1)\n", ""),
 "Y4_http_sem_import": ("ai_memory_adapter.py", "        import urllib.request  # so quem consulta o servico remoto paga o custo de urllib/http/email (D63-1)\n", ""),
}
caught = 0
for name, (fn, a, b) in MUT.items():
    with tempfile.TemporaryDirectory() as td:
        t = Path(td) / "t"; shutil.copytree(TREE / "src", t / "src")
        f = t / "src/ai_coordinator" / fn; s = f.read_text()
        assert s.count(a) >= 1, name
        f.write_text(s.replace(a, b, 1))
        p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", TEST], cwd=t,
                           env={"PYTHONPATH": str(t / "src"), "PATH": "/usr/bin:/bin"}, capture_output=True, text=True, timeout=120)
        last = (p.stdout.strip().splitlines() or ["?"])[-1]
        ok = p.returncode != 0; caught += ok
        print(name, "PEGA" if ok else "ESCAPA", "|", last)
print(f"{caught}/{len(MUT)} pegas")
