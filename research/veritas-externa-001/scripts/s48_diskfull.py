"""DUET-048 parte A: primeira abertura e checkpoint com disco cheio (tmpfs pequeno), depois liberar espaço e reabrir.
Uso (root): s48_diskfull.py TREE OUT"""
import json, os, subprocess, sys, shutil
from pathlib import Path
TREE, OUT = sys.argv[1], sys.argv[2]
MNT = Path("/tmp/s48mnt")
ENV = {**os.environ, "PYTHONPATH": str(Path(TREE) / "src")}
OPEN = r'''
import json, sys
from pathlib import Path
from ai_coordinator.storage import Store
root = Path(sys.argv[1])
try:
    st = Store(root)
    out = {"open": "ok", "secret_len": len(st.supervisor_secret), "key_len": len(st.supervisor_key or "")}
    if len(sys.argv) > 2 and sys.argv[2] == "work":
        (root.parent / "proj").mkdir(exist_ok=True)
        t = st.new(str(root.parent / "proj"), "objetivo")
        out["task"] = t["id"]
except Exception as e:
    out = {"open": "error", "error": type(e).__name__ + ": " + str(e)[:200]}
auth = root / "auth"
out["files"] = {p.name: p.stat().st_size for p in auth.iterdir()} if auth.is_dir() else None
print(json.dumps(out))
'''
CKPT = r'''
import json, os, sys
from pathlib import Path
from ai_coordinator.storage import Store
root, ident, mnt = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
st = Store(root)
rev = st.db.execute("SELECT revision FROM tasks WHERE id=?", (ident,)).fetchone()[0]
res = {"rev_before": rev}
vf = os.statvfs(mnt)
with open(mnt / "filler", "wb") as f:
    try: f.write(b"\0" * (vf.f_bavail * vf.f_frsize))
    except OSError: pass
for i in range(3):
    try:
        st.checkpoint(ident, rev, {"summary": "resumo %d " % i + "x" * 4000, "pending": ["y" * 300] * 20})
        res["checkpoint_%d" % i] = "ok"; rev += 1
    except Exception as e:
        res["checkpoint_%d" % i] = type(e).__name__ + ": " + str(e)[:120]
try:
    res["rev_same_conn_full"] = st.db.execute("SELECT revision FROM tasks WHERE id=?", (ident,)).fetchone()[0]
except Exception as e:
    res["rev_same_conn_full"] = "error " + type(e).__name__
os.remove(mnt / "filler")
try:
    st.checkpoint(ident, st.db.execute("SELECT revision FROM tasks WHERE id=?", (ident,)).fetchone()[0], {"summary": "depois de liberar"})
    res["checkpoint_after_freeing_same_conn"] = "ok"
except Exception as e:
    res["checkpoint_after_freeing_same_conn"] = type(e).__name__ + ": " + str(e)[:120]
st.db.close()
st2 = Store(root)
row = st2.db.execute("SELECT revision, snapshot FROM tasks WHERE id=?", (ident,)).fetchone()
res["rev_reopen"] = row[0]
res["snapshot_summary_reopen"] = json.loads(row[1]).get("summary", "")[:30]
res["integrity_check"] = st2.db.execute("PRAGMA integrity_check").fetchone()[0]
print(json.dumps(res))
'''
def run(code, *a):
    p = subprocess.run([sys.executable, "-c", code, *map(str, a)], capture_output=True, text=True, env=ENV, timeout=60)
    try: return json.loads(p.stdout.strip().splitlines()[-1])
    except Exception: return {"crash": (p.stderr or p.stdout)[-300:]}
def mount(size):
    MNT.mkdir(exist_ok=True); subprocess.run(["umount", str(MNT)], capture_output=True)
    subprocess.run(["mount", "-t", "tmpfs", "-o", f"size={size}", "tmpfs", str(MNT)], check=True)
def fill(leave):
    st = os.statvfs(MNT); free = st.f_bavail * st.f_frsize
    with open(MNT / "filler", "wb") as f:
        f.write(b"\0" * max(0, free - leave))
res = {"first_open": [], "checkpoint": None}
for leave in (range(300 * 1024, 700 * 1024, 4096) if os.environ.get("SCAN", "1") == "1" else []):
    mount("2m"); fill(leave)
    r1 = run(OPEN, MNT / "root")
    os.remove(MNT / "filler")
    r2 = run(OPEN, MNT / "root")
    res["first_open"].append({"free_bytes": leave, "full": r1, "after_freeing": r2})
    print(leave, r1.get("open"), r1.get("error", "")[:70], r1.get("files"), "| depois:", r2.get("open"), r2.get("error", "")[:60], r2.get("files"))
    if r1.get("open") == "ok" and r2.get("open") == "ok": break
# checkpoint com disco cheio: tarefa criada com espaço, depois enche
mount("4m")
r = run(OPEN, MNT / "root", "work"); print(r); ident = r["task"]
c1 = run(CKPT, MNT / "root", ident, MNT)
c2 = None
res["checkpoint"] = {"full": c1}
print("checkpoint:", c1)
subprocess.run(["umount", str(MNT)])
json.dump({"tree": TREE, **res}, open(OUT, "w"), ensure_ascii=False, indent=1)
