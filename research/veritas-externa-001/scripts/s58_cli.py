"""DUET-058: o que a pessoa ve na linha de comando com um banco danificado (antes e depois de P-D57).
Uso: s58_cli.py TREE SEED KIND OUT"""
import json, os, random, subprocess, sys, tempfile
from pathlib import Path
TREE, SEED, KIND, OUT = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4]
ENV = {**os.environ, "PYTHONPATH": str(Path(TREE) / "src")}
src = open(Path(__file__).resolve().parent / "s48_corrupt.py").read()
MAKE = src.split("MAKE = r'''")[1].split("'''")[0]
with tempfile.TemporaryDirectory() as td:
    root = Path(td) / "root"
    ids = json.loads(subprocess.run([sys.executable, "-c", MAKE, str(root)], capture_output=True, text=True, env=ENV).stdout.strip().splitlines()[-1])
    dbp = root / "coordination.sqlite"; db = bytearray(dbp.read_bytes()); pages = len(db) // 4096
    rng = random.Random(SEED * 7 + (KIND == "flip"))
    if KIND == "pages":
        for pg in rng.sample(range(1, pages), 8): db[pg*4096:(pg+1)*4096] = rng.randbytes(4096)
    else:
        for pg in rng.sample(range(1, pages), 20): db[pg*4096 + rng.randrange(100, 4096)] ^= 0xFF
    dbp.write_bytes(bytes(db)); out = []
    for args in (["context", "--project", str(Path(td) / "proj")], ["resume", "--task", ids[0]], ["new", "--project", str(Path(td) / "proj"), "--goal", "nova"]):
        p = subprocess.run([sys.executable, "-P", "-m", "ai_coordinator", "--root", str(root), *args], capture_output=True, text=True, env=ENV, timeout=60)
        err = (p.stderr.strip().splitlines() or [""])[-1]
        out.append({"cmd": args[0], "exit": p.returncode, "stderr_last": err.replace(td, "<tmp>")[:400], "stdout_chars": len(p.stdout)})
json.dump(out, open(OUT, "w"), ensure_ascii=False, indent=1)
for o in out: print(o)
