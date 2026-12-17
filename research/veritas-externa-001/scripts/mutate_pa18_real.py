"""Mutation test of the real P-A18 patch (adaptive_dispatch.py) against tests/test_adaptive_dispatch.py.
Usage: python3 mutate_pa18_real.py <tree with P-A18 applied>"""
import json, os, shutil, subprocess, sys, tempfile
tree = sys.argv[1]
src = os.path.join(tree, "src/ai_coordinator/adaptive_dispatch.py")
orig = open(src).read()
MUT = {
 "M1_newest_blocked": ("old = min(blocked, key=lambda t: (t.arrival, t.id))", "old = max(blocked, key=lambda t: (t.arrival, t.id))"),
 "M2_no_hold": ("                else:\n                    return None\n            if local_load > 0:", "            if local_load > 0:"),
 "M3_never_reserve": ("if now - old.arrival >= self.reserve_after:", "if False:"),
 "M4_no_pin": ("                        self.pinned = old.id\n", ""),
 "M5_threshold_doubled": ("if now - old.arrival >= self.reserve_after:", "if now - old.arrival >= 2 * self.reserve_after:"),
 "M6_ignore_fit_check": ("elif local_load == 0 or local_load + self.weight(pt) <= self.cap:", "elif True:"),
}
res = {}
for name, (a, b) in MUT.items():
    assert orig.count(a) == 1, name
    tmp = tempfile.mkdtemp()
    shutil.copytree(tree, tmp, dirs_exist_ok=True)
    p = os.path.join(tmp, "src/ai_coordinator/adaptive_dispatch.py")
    open(p, "w").write(orig.replace(a, b))
    r = subprocess.run([sys.executable, "-P", "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "tests/test_adaptive_dispatch.py"],
                       cwd=tmp, env={**os.environ, "PYTHONPATH": os.path.join(tmp, "src")}, capture_output=True, text=True, timeout=300)
    res[name] = "killed" if r.returncode != 0 else "survived"
    last = [l for l in r.stdout.splitlines() if l.strip()][-1:]
    res[name + "_tail"] = last[0] if last else ""
    shutil.rmtree(tmp)
print(json.dumps(res, indent=1))
