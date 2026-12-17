"""Mutação de P-C29 contra tests/test_pc29_bootstrap.py. Uso: python3 mutate_pc29.py <arvore com P-C29>"""
import json, os, shutil, subprocess, sys, tempfile
tree = sys.argv[1]; here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MUT = {
 "M1_offset_zero": ("storage.py", "(proj, cap, shown),", "(proj, cap, 0),"),
 "M2_no_cap": ("storage.py", "LIMIT ? OFFSET ?\",\n            (proj, cap, shown),", "LIMIT ? OFFSET ?\",\n            (proj, -1, shown),"),
 "M3_count_all_status": ("storage.py", "SELECT COUNT(*) FROM tasks WHERE project=? AND status='active'", "SELECT COUNT(*) FROM tasks WHERE project=?"),
 "M4_no_goal_cut": ("storage.py", "\"goal\": r[\"goal\"] if len(r[\"goal\"]) <= 80 else r[\"goal\"][:80] + \"...\"", "\"goal\": r[\"goal\"]"),
 "M5_keys_always": ("cli.py", "if overflow[\"total\"] > len(active):", "if True:"),
 "M6_no_beyond_cap": ("cli.py", "        if overflow[\"omitted_beyond_cap\"]:\n            out[\"active_tasks_omitted_beyond_cap\"] = overflow[\"omitted_beyond_cap\"]\n", ""),
}
res = {}
for name, (f, a, b) in MUT.items():
    p0 = os.path.join(tree, "src/ai_coordinator", f); orig = open(p0).read(); assert orig.count(a) == 1, name
    tmp = tempfile.mkdtemp(); shutil.copytree(os.path.join(tree, "src"), os.path.join(tmp, "src"))
    open(os.path.join(tmp, "src/ai_coordinator", f), "w").write(orig.replace(a, b))
    r = subprocess.run([sys.executable, "-P", "-m", "pytest", "-q", "-p", "no:cacheprovider", os.path.join(here, "tests/test_pc29_bootstrap.py")],
                       cwd="/tmp", env={**os.environ, "PYTHONPATH": os.path.join(tmp, "src")}, capture_output=True, text=True, timeout=600)
    tail = [l for l in r.stdout.splitlines() if l.strip()][-1:]
    res[name] = ("killed" if r.returncode else "survived") + " | " + (tail[0] if tail else "")
    shutil.rmtree(tmp)
print(json.dumps(res, indent=1))
