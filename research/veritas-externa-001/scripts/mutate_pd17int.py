"""Mutação do P-D17 integrado sobre /home/claude/md, rodando tests/test_pd17_integrated.py."""
import json, os, shutil, subprocess, sys, tempfile
SRC = "/home/claude/md"; D = "/home/claude/vx/research/veritas-externa-001"
X = "external_reconcile.py"; L = "resource_ledger.py"
M = {"M1_no_lease_check": (X, "        if row and row[2] > now and row[0] != owner:\n            return LEASE_BUSY\n", ""),
     "M2_no_verify_first": (X, "        ok = bool(is_compensated(key))\n        if not ok:\n", "        ok = False\n        if not ok:\n"),
     "M3_always_resend": (X, "            if sent_at is None or clock() - sent_at > resend_after_s:\n", "            if True:\n"),
     "M4_no_fence_on_commit": (X, "        if not cur or cur[0] != token:\n            return FENCED_OUT\n        status", "        status"),
     "M5_confirm_any_state": (L, "        if rec.status not in (ResourceState.INTENT_RECORDED, ResourceState.UNCERTAIN, ResourceState.APPLIED):\n", "        if False:\n"),
     "M6_intent_on_complete": (L, '                if task_row and task_row[0] in ("complete", "cancelled"):\n', "                if False:\n"),
     "M7_shared_default_owner": (X, '        owner = f"{os.getpid()}:{threading.get_ident()}"\n', '        owner = "reconciler"\n')}
res = {}
for name, (f, a, b) in M.items():
    tmp = tempfile.mkdtemp(); dst = os.path.join(tmp, "t"); shutil.copytree(SRC + "/src", dst + "/src")
    p = f"{dst}/src/ai_coordinator/{f}"; s = open(p).read(); assert s.count(a) == 1, (name, s.count(a)); open(p, "w").write(s.replace(a, b))
    r = subprocess.run([sys.executable, "-P", "-m", "pytest", "-q", "-p", "no:cacheprovider", f"{D}/tests/test_pd17_integrated.py"],
                       env={**os.environ, "PYTHONPATH": dst + "/src"}, capture_output=True, text=True, timeout=100, cwd=tmp)
    res[name] = "killed" if r.returncode else "survived"; print(name, res[name], r.stdout.strip().splitlines()[-1]); shutil.rmtree(tmp)
json.dump(res, open(sys.argv[1], "w"), indent=1)
