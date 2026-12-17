"""Mutação do P-C29.1: cada mutante copia a árvore mc291, troca um trecho e roda os testes P-C29 + P-C29.1."""
import json, os, shutil, subprocess, sys, tempfile
SRC = "/home/claude/mc291"; D = "/home/claude/vx/research/veritas-externa-001"
M = {
 "M1_fixed_80": ("    cut = max(base, need + 1)", "    cut = base"),
 "M2_only_left": ("    if hi < len(ordered):\n        need = max(need, _lcp(goal, ordered[hi]))", "    pass"),
 "M3_only_right": ("    if lo > 0:\n        need = max(need, _lcp(goal, ordered[lo - 1]))", "    pass"),
 "M4_no_plus_one": ("    cut = max(base, need + 1)", "    cut = max(base, need)"),
 "M5_marker_on_whole": ("    return goal if cut >= len(goal) else goal[:cut] + \"...\"\n\n\nclass", "    return goal[:cut] + \"...\"\n\n\nclass"),
 "M6_equal_goals_as_rivals": ("hi = bisect.bisect_right(ordered, goal)", "hi = bisect.bisect_left(ordered, goal)"),
}
res = {}
for name, (a, b) in M.items():
    tmp = tempfile.mkdtemp(); dst = os.path.join(tmp, "t"); shutil.copytree(SRC, dst, ignore=shutil.ignore_patterns("tests", ".git"))
    p = os.path.join(dst, "src/ai_coordinator/storage.py"); s = open(p).read()
    assert s.count(a) == 1, name; open(p, "w").write(s.replace(a, b))
    r = subprocess.run([sys.executable, "-P", "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x",
                        f"{D}/tests/test_pc291_unique_cut.py", f"{D}/tests/test_pc29_bootstrap.py"],
                       env={**os.environ, "PYTHONPATH": dst + "/src"}, capture_output=True, text=True, timeout=100, cwd=tmp)
    res[name] = "killed" if r.returncode != 0 else "survived"; shutil.rmtree(tmp)
    print(name, res[name], (r.stdout.strip().splitlines() or [""])[-1])
json.dump(res, open(sys.argv[1], "w"), indent=1)
