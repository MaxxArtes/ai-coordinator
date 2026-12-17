"""Mostra onde cada abertura/uso de banco danificado quebra (traceback). Uso: s57_trace.py TREE SEED KIND"""
import json, os, random, shutil, subprocess, sys, tempfile
from pathlib import Path
TREE, SEED, KIND = sys.argv[1], int(sys.argv[2]), sys.argv[3]
ENV = {**os.environ, "PYTHONPATH": str(Path(TREE) / "src")}
src = open(Path(__file__).resolve().parent / "s48_corrupt.py").read()
MAKE = src.split("MAKE = r'''")[1].split("'''")[0]
TRACE = r'''
import sys, json, traceback
from pathlib import Path
from ai_coordinator.api import Coordinator
try:
    c = Coordinator(Path(sys.argv[1]))
except BaseException:
    print("OPEN:", traceback.format_exc()[-1500:]); sys.exit()
for ident in json.loads(sys.argv[2]):
    try: c.resume(ident)
    except BaseException:
        print("RESUME:", traceback.format_exc()[-1200:]); break
try: c.bootstrap(str(Path(sys.argv[1]).parent / "proj"))
except BaseException: print("BOOT:", traceback.format_exc()[-1200:])
'''
with tempfile.TemporaryDirectory() as td:
    base = Path(td) / "base"; base.mkdir()
    p = subprocess.run([sys.executable, "-c", MAKE, str(base / "root")], capture_output=True, text=True, env=ENV)
    ids = json.loads(p.stdout.strip().splitlines()[-1])
    db0 = (base / "root" / "coordination.sqlite").read_bytes(); pages = len(db0) // 4096
    rng = random.Random(SEED * 7 + (KIND == "flip")); db = bytearray(db0)
    if KIND == "pages":
        for pg in rng.sample(range(1, pages), 8): db[pg*4096:(pg+1)*4096] = rng.randbytes(4096)
    else:
        for pg in rng.sample(range(1, pages), 20): db[pg*4096 + rng.randrange(100, 4096)] ^= 0xFF
    (base / "root" / "coordination.sqlite").write_bytes(bytes(db))
    p = subprocess.run([sys.executable, "-c", TRACE, str(base / "root"), json.dumps(ids)], capture_output=True, text=True, env=ENV)
    print(p.stdout[-4000:], p.stderr[-1500:])
