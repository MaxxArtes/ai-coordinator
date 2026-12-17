"""DUET-061: dano que aparece com o banco ja aberto. Mesmo dano de DUET-048/057 (8 paginas aleatorias; 1 byte trocado
em 20 paginas), mas a abertura roda com AI_COORDINATOR_DB_CHECK=off, o que equivale a um Store aberto antes do dano
(a checagem so roda na abertura). Depois chama as leituras da API e anota o tipo de cada excecao.
Esperado com P-D57.1: toda falha por dano vira StoreIntegrityError. Uso: s61_post_open.py TREE OUT N"""
import json, os, random, shutil, subprocess, sys, tempfile
from collections import Counter
from pathlib import Path
TREE, OUT, N = sys.argv[1], sys.argv[2], int(sys.argv[3])
ENV = {**os.environ, "PYTHONPATH": str(Path(TREE) / "src"), "AI_COORDINATOR_DB_CHECK": "off"}
src = open(Path(__file__).resolve().parent / "s48_corrupt.py").read()
MAKE = src.split("MAKE = r'''")[1].split("'''")[0]
USE = r'''
import sys, json, traceback
from pathlib import Path
root = Path(sys.argv[1]); proj = root.parent / "proj"; ids = json.loads(sys.argv[2])
out = {"ops": {}}
def rec(op, fn):
    d = out["ops"].setdefault(op, {})
    try:
        fn(); d["ok"] = d.get("ok", 0) + 1
    except Exception as e:
        k = type(e).__name__
        if k == "ValueError" and "nao encontrada" in str(e): k = "ValueError_nao_encontrada"
        d[k] = d.get(k, 0) + 1
try:
    from ai_coordinator.api import Coordinator
    c = Coordinator(root)
    out["open"] = "ok"
except Exception as e:
    out["open"] = type(e).__name__ + ": " + str(e)[:80]; print(json.dumps(out)); sys.exit()
for ident in ids:
    rec("resume", lambda: c.resume(ident))
rec("active_tasks", lambda: c.active_tasks(proj))
rec("bootstrap", lambda: c.bootstrap(proj))
rec("new_task", lambda: c.new_task(proj, "nova depois do dano"))
for ident in ids[:10]:
    def cp():
        t = c.store.task(ident); c.checkpoint(ident, t["revision"], {"summary": "x"})
    rec("checkpoint", cp)
print(json.dumps(out))
'''
def run(code, *a):
    p = subprocess.run([sys.executable, "-c", code, *map(str, a)], capture_output=True, text=True, env=ENV, timeout=120)
    try: return json.loads(p.stdout.strip().splitlines()[-1])
    except Exception: return {"crash": (p.stderr or p.stdout)[-300:]}
CLEAN = {"ok", "StoreIntegrityError", "ValueError_nao_encontrada"}
res = {"tree": TREE, "trials": []}
with tempfile.TemporaryDirectory() as td:
    base = Path(td) / "base"; base.mkdir()
    p = subprocess.run([sys.executable, "-c", MAKE, str(base / "root")], capture_output=True, text=True,
                       env={**ENV, "AI_COORDINATOR_DB_CHECK": "quick"}, timeout=120)
    ids = json.loads(p.stdout.strip().splitlines()[-1])
    db0 = (base / "root" / "coordination.sqlite").read_bytes(); pages = len(db0) // 4096; res["pages"] = pages
    for seed in range(1, N + 1):
        for kind in ("pages", "flip"):
            rng = random.Random(seed * 7 + (kind == "flip"))
            w = Path(td) / f"w{seed}{kind}"; shutil.copytree(base, w); db = bytearray(db0)
            if kind == "pages":
                for pg in rng.sample(range(1, pages), 8): db[pg*4096:(pg+1)*4096] = rng.randbytes(4096)
            else:
                for pg in rng.sample(range(1, pages), 20): db[pg*4096 + rng.randrange(100, 4096)] ^= 0xFF
            (w / "root" / "coordination.sqlite").write_bytes(bytes(db))
            r = run(USE, w / "root", json.dumps(ids))
            raw = sorted({k for op in r.get("ops", {}).values() for k in op} - CLEAN)
            if "crash" in r: cls = "erro_no_script"
            elif r.get("open") != "ok": cls = "recusa_" + r["open"].split(":")[0]
            elif raw: cls = "erro_cru"
            else: cls = "limpo"
            res["trials"].append({"seed": seed, "kind": kind, "class": cls, "raw_types": raw, "r": r})
            shutil.rmtree(w)
res["summary"] = {k: dict(Counter(t["class"] for t in res["trials"] if t["kind"] == k)) for k in ("pages", "flip")}
res["raw_types"] = dict(Counter(x for t in res["trials"] for x in t["raw_types"]))
json.dump(res, open(OUT, "w"), ensure_ascii=False, indent=1); print(TREE, pages, res["summary"], res["raw_types"])
