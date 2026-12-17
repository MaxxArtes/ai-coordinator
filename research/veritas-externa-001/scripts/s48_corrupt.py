"""DUET-048 parte C: banco corrompido (bytes trocados, arquivo truncado, WAL apagado). Uso: s48_corrupt.py TREE OUT"""
import json, os, random, shutil, subprocess, sys, tempfile
from pathlib import Path
TREE, OUT = sys.argv[1], sys.argv[2]
ENV = {**os.environ, "PYTHONPATH": str(Path(TREE) / "src")}
MAKE = r'''
import sys, json
from pathlib import Path
from ai_coordinator.storage import Store
root = Path(sys.argv[1]); proj = root.parent / "proj"; proj.mkdir(exist_ok=True)
st = Store(root)
ids = []
for i in range(40):
    t = st.new(str(proj), "objetivo %d " % i + "z" * 200); ids.append(t["id"])
    st.checkpoint(t["id"], 1, {"summary": "feito %d" % i, "pending": ["p" * 100] * 5})
st.db.execute("PRAGMA wal_checkpoint(TRUNCATE)"); st.db.close()
print(json.dumps(ids))
'''
USE = r'''
import sys, json
from pathlib import Path
res = {}
try:
    from ai_coordinator.storage import Store
    st = Store(Path(sys.argv[1]))
    res["open"] = "ok"
except Exception as e:
    res["open"] = type(e).__name__ + ": " + str(e)[:120]; print(json.dumps(res)); sys.exit()
ok = bad = 0; errs = set()
for ident in json.loads(sys.argv[2]):
    try:
        row = st.db.execute("SELECT snapshot FROM tasks WHERE id=?", (ident,)).fetchone()
        json.loads(row[0]); ok += 1
    except Exception as e:
        bad += 1; errs.add(type(e).__name__ + ": " + str(e)[:60])
res.update(tasks_ok=ok, tasks_bad=bad, errors=sorted(errs))
try:
    proj = str(Path(sys.argv[1]).parent / "proj")
    st.new(proj, "nova depois do dano"); res["new_task"] = "ok"
except Exception as e:
    res["new_task"] = type(e).__name__ + ": " + str(e)[:80]
res["quick_check"] = st.db.execute("PRAGMA quick_check").fetchone()[0][:80]
print(json.dumps(res))
'''
def run(code, *a):
    p = subprocess.run([sys.executable, "-c", code, *map(str, a)], capture_output=True, text=True, env=ENV, timeout=60)
    try: return json.loads(p.stdout.strip().splitlines()[-1])
    except Exception: return {"crash": (p.stderr or p.stdout)[-300:]}
res = {}
with tempfile.TemporaryDirectory() as td:
    base = Path(td) / "base"; base.mkdir(); ids = run(MAKE, base / "root"); assert isinstance(ids, list), ids
    db0 = (base / "root" / "coordination.sqlite").read_bytes()
    size = len(db0); pages = size // 4096
    rng = random.Random(48)
    cases = {"intacto": None, "cabeçalho zerado (100 bytes)": "hdr", "arquivo truncado pela metade": "trunc",
             "8 páginas com bytes aleatórios": "pages", "1 byte trocado por página em 20 páginas": "flip"}
    for name, kind in cases.items():
        w = Path(td) / ("c" + str(abs(hash(name)))); shutil.copytree(base, w)
        db = bytearray(db0)
        if kind == "hdr": db[:100] = b"\0" * 100
        elif kind == "trunc": db = db[: size // 2]
        elif kind == "pages":
            for pg in rng.sample(range(1, pages), 8): db[pg*4096:(pg+1)*4096] = os.urandom(4096)
        elif kind == "flip":
            for pg in rng.sample(range(1, pages), 20): db[pg*4096 + rng.randrange(100, 4096)] ^= 0xFF
        (w / "root" / "coordination.sqlite").write_bytes(bytes(db))
        res[name] = run(USE, w / "root", json.dumps(ids)); print(name, "->", res[name])
json.dump({"tree": TREE, "pages": pages, "cases": res}, open(OUT, "w"), ensure_ascii=False, indent=1)
