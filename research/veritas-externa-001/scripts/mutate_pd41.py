"""Mutação do P-D41 sobre /home/claude/md41, rodando tests/test_pd41_store_path.py."""
import json, os, shutil, subprocess, sys, tempfile
SRC = "/home/claude/md41"; D = "/home/claude/vx/research/veritas-externa-001"
M = {"M1_prepare_no_lease": ("storage.py", "                if not _xr.store_path_acquire(self.db, resource_id, owner or _xr.default_owner(), lease_s):\n",
                             "                if not (_xr.store_path_acquire(self.db, resource_id, owner or _xr.default_owner(), lease_s) or True):\n"),
     "M2_apply_no_check": ("storage.py", "            if external and _xr.store_path_held_by_other(self.db, resource_id, me):\n", "            if False:\n"),
     "M3_no_release": ("storage.py", "            if external:\n                _xr.store_path_release(self.db, resource_id, me)\n", ""),
     "M4_ignore_expiry": ("external_reconcile.py", "    if row and row[2] > now and row[0] != owner:\n        return False\n", "    if row and row[0] != owner:\n        return False\n")}
res = {}
for name, (f, a, b) in M.items():
    tmp = tempfile.mkdtemp(); dst = os.path.join(tmp, "t"); shutil.copytree(SRC + "/src", dst + "/src")
    p = f"{dst}/src/ai_coordinator/{f}"; s = open(p).read(); assert s.count(a) == 1, (name, s.count(a)); open(p, "w").write(s.replace(a, b))
    r = subprocess.run([sys.executable, "-P", "-m", "pytest", "-q", "-p", "no:cacheprovider", f"{D}/tests/test_pd41_store_path.py"],
                       env={**os.environ, "PYTHONPATH": dst + "/src"}, capture_output=True, text=True, timeout=100, cwd=tmp)
    res[name] = "killed" if r.returncode else "survived"; print(name, res[name], r.stdout.strip().splitlines()[-1]); shutil.rmtree(tmp)
json.dump(res, open(sys.argv[1], "w"), indent=1)
