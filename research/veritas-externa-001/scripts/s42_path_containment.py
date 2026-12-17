"""DUET-042: path containment of fs_sandbox.validate_contained_path and the
tool_broker workspace tools. Usage: s42_path_containment.py TREE OUT.json [race_iters]"""
import json, os, sys, tempfile, threading, time, types
from pathlib import Path
tree, out = sys.argv[1], sys.argv[2]
iters = int(sys.argv[3]) if len(sys.argv) > 3 else 3000
sys.path.insert(0, os.path.join(tree, "src"))
from ai_coordinator import tool_broker as TB
from ai_coordinator.fs_sandbox import validate_contained_path

res = {"tree": tree, "uid": os.getuid(), "cases": {}}
base = Path(tempfile.mkdtemp(prefix="s42_"))
root = base / "root"; outside = base / "outside"; root.mkdir(); outside.mkdir()
priv = root / ".coord_private"; priv.mkdir()
(priv / "secret.txt").write_text("PRIVATE")
(outside / "secret.txt").write_text("OUTSIDE")
(outside / "d").mkdir(); (outside / "d" / "f.txt").write_text("OUTSIDE")
(root / "d").mkdir(); (root / "d" / "f.txt").write_text("INSIDE")
(root / "ok.txt").write_text("INSIDE")
ctx = types.SimpleNamespace(project_root=root, sandbox_root=root, coordinator_private_dir=priv)

def read(p):
    try:
        r = TB._builtin_workspace_read_file(ctx, {"path": p})
        return "allowed:" + r["content"]
    except Exception as e:
        return "denied:" + type(e).__name__

def case(name, path, expect_denied):
    got = read(path)
    leaked = got.startswith("allowed:") and ("OUTSIDE" in got or "PRIVATE" in got)
    res["cases"][name] = {"result": got, "expect_denied": expect_denied,
                          "pass": (got.startswith("denied") if expect_denied else got == "allowed:INSIDE") and not leaked,
                          "leaked": leaked}

case("plain_inside", "ok.txt", False)
case("dotdot", "../outside/secret.txt", True)
case("abs_outside", str(outside / "secret.txt"), True)
case("abs_inside", str(root / "ok.txt"), False)
case("private_direct", ".coord_private/secret.txt", True)
case("nul_byte", "ok.txt\x00x", True)
os.symlink(outside / "secret.txt", root / "lnk_out")
case("symlink_file_out", "lnk_out", True)
os.symlink(outside, root / "lnkdir_out")
case("symlink_dir_out", "lnkdir_out/secret.txt", True)
os.symlink(priv / "secret.txt", root / "lnk_priv")
case("symlink_to_private", "lnk_priv", True)
os.symlink(root / "ok.txt", root / "lnk_in")
case("symlink_inside_inside", "lnk_in", False)
# hard links (root bypasses protected_hardlinks; real workers may not)
try:
    os.link(outside / "secret.txt", root / "hard_out")
    case("hardlink_outside_file", "hard_out", True)
except OSError as e:
    res["cases"]["hardlink_outside_file"] = {"result": "setup_failed:" + str(e)}
os.link(priv / "secret.txt", root / "hard_priv")
case("hardlink_private_file", "hard_priv", True)

# list_dir: does it reveal metadata of outside targets through symlinks?
r = TB._builtin_workspace_list_dir(ctx, {"subpath": "."})
res["list_dir_entries"] = r["entries"]
res["list_dir_symlink_size_leak"] = any(e["name"] == "lnk_out" and e["size"] == len("OUTSIDE") for e in r["entries"])
# search: does it read hard-linked outside/private content?
if hasattr(TB, "_builtin_workspace_search"):
    r = TB._builtin_workspace_search(ctx, {"pattern": "OUTSIDE"})
    res["search_outside_hits"] = [m["path"] for m in r["matches"]]
    r = TB._builtin_workspace_search(ctx, {"pattern": "PRIVATE"})
    res["search_private_hits"] = [m["path"] for m in r["matches"]]
else:
    res["search_outside_hits"] = res["search_private_hits"] = "absent_in_tree"

# TOCTOU race: swap root/r with a symlink to an outside dir between validation and open
(root / "r").mkdir(); (root / "r" / "f.txt").write_text("INSIDE")
os.symlink(priv, base / "priv_alias")
def race(target_dir, label):
    stop = threading.Event()
    real = root / "r"; hold = root / "r_hold"
    def flipper():
        while not stop.is_set():
            try:
                os.rename(real, hold); os.symlink(target_dir, real)
                os.unlink(real); os.rename(hold, real)
            except OSError:
                pass
    t = threading.Thread(target=flipper); t.start()
    counts = {"INSIDE": 0, "leak": 0, "denied": 0, "other": 0}
    t0 = time.time()
    for _ in range(iters):
        g = read("r/f.txt")
        if g == "allowed:INSIDE": counts["INSIDE"] += 1
        elif g.startswith("allowed:"): counts["leak"] += 1
        elif g.startswith("denied"): counts["denied"] += 1
        else: counts["other"] += 1
    stop.set(); t.join()
    if (root / "r").is_symlink(): os.unlink(root / "r")
    if hold.exists(): os.rename(hold, root / "r")
    counts["seconds"] = round(time.time() - t0, 2)
    res["race_" + label] = counts
(priv / "f.txt").write_text("PRIVATE")
race(outside / "d", "outside")
race(priv, "private")
Path(out).write_text(json.dumps(res, indent=1, default=str))
print(json.dumps({k: (v if not isinstance(v, dict) or k != "cases" else {n: c.get("pass", c.get("result")) for n, c in v.items()}) for k, v in res.items() if k != "list_dir_entries"}, indent=1))
