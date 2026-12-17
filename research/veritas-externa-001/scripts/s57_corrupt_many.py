"""DUET-057 parte B: o mesmo dano de DUET-048 (8 páginas aleatórias; 1 byte trocado em 20 páginas), repetido com
muitas sementes. Classifica cada abertura: recusa com DatabaseError, recusa com outro tipo de exceção,
abre e depois falha, ou abre e passa no quick_check. Uso: s57_corrupt_many.py TREE OUT N"""
import json, os, random, shutil, subprocess, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
TREE, OUT, N = sys.argv[1], sys.argv[2], int(sys.argv[3])
ENV = {**os.environ, "PYTHONPATH": str(Path(TREE) / "src")}
src = open(Path(__file__).resolve().parent / "s48_corrupt.py").read()
MAKE = src.split("MAKE = r'''")[1].split("'''")[0]; USE = src.split("USE = r'''")[1].split("'''")[0]
USE = USE.replace('res["quick_check"] = st.db.execute("PRAGMA quick_check").fetchone()[0][:80]',
 'try:\n    res["quick_check"] = st.db.execute("PRAGMA quick_check").fetchone()[0][:80]\nexcept Exception as e:\n    res["quick_check"] = "EXC " + type(e).__name__ + ": " + str(e)[:60]\n'
 'try:\n    from ai_coordinator.api import Coordinator\n    c = Coordinator(Path(sys.argv[1])); rok = rerr = 0; rtypes = set()\n'
 '    for ident in json.loads(sys.argv[2]):\n        try: c.resume(ident); rok += 1\n        except Exception as e: rerr += 1; rtypes.add(type(e).__name__)\n'
 '    res.update(resume_ok=rok, resume_err=rerr, resume_err_types=sorted(rtypes))\n'
 '    try: c.bootstrap(str(Path(sys.argv[1]).parent / "proj")); res["bootstrap"] = "ok"\n    except Exception as e: res["bootstrap"] = type(e).__name__\n'
 'except Exception as e:\n    res["api_open"] = type(e).__name__ + ": " + str(e)[:60]')
assert 'resume_ok' in USE
def run(code, *a):
    p = subprocess.run([sys.executable, "-c", code, *map(str, a)], capture_output=True, text=True, env=ENV, timeout=60)
    try: return json.loads(p.stdout.strip().splitlines()[-1])
    except Exception: return {"crash": (p.stderr or p.stdout)[-200:]}
def classify(r):
    if "crash" in r:
        return "erro_no_script"
    o = r.get("open", "")
    if o != "ok": return "recusa_DatabaseError" if o.startswith("DatabaseError") else "recusa_" + o.split(":")[0]
    if r.get("quick_check") != "ok": return "abre_quick_check_acusa"
    if r.get("tasks_bad"): return "abre_ok_com_tarefas_ruins"
    return "abre_sem_sinal"
res = {"tree": TREE, "trials": []}
with tempfile.TemporaryDirectory() as td:
    base = Path(td) / "base"; base.mkdir(); ids = run(MAKE, base / "root"); assert isinstance(ids, list), ids
    db0 = (base / "root" / "coordination.sqlite").read_bytes(); size = len(db0); pages = size // 4096
    res["pages"] = pages
    for seed in range(1, N + 1):
        for kind in ("pages", "flip"):
            rng = random.Random(seed * 7 + (kind == "flip"))
            w = Path(td) / f"w{seed}{kind}"; shutil.copytree(base, w); db = bytearray(db0)
            if kind == "pages":
                for pg in rng.sample(range(1, pages), 8): db[pg*4096:(pg+1)*4096] = rng.randbytes(4096)
            else:
                for pg in rng.sample(range(1, pages), 20): db[pg*4096 + rng.randrange(100, 4096)] ^= 0xFF
            (w / "root" / "coordination.sqlite").write_bytes(bytes(db))
            r = run(USE, w / "root", json.dumps(ids)); c = classify(r)
            res["trials"].append({"seed": seed, "kind": kind, "class": c, "detail": str(r.get("crash") or (r.get("open") if r.get("open") != "ok" else r.get("new_task")))[:160], "tasks_bad": r.get("tasks_bad"), "new_task": r.get("new_task"), "quick_check": r.get("quick_check"), "resume_ok": r.get("resume_ok"), "resume_err": r.get("resume_err"), "resume_err_types": r.get("resume_err_types"), "bootstrap": r.get("bootstrap"), "api_open": r.get("api_open")})
            shutil.rmtree(w)
from collections import Counter
res["summary"] = {k: dict(Counter(t["class"] for t in res["trials"] if t["kind"] == k)) for k in ("pages", "flip")}
json.dump(res, open(OUT, "w"), ensure_ascii=False, indent=1); print(TREE, pages, res["summary"])
