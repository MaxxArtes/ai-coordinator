"""Mutação do P-S37 sobre /home/claude/ms (main + P-S37), rodando tests/test_ps37_storage_scrub.py."""
import json, os, shutil, subprocess, sys, tempfile
SRC = "/home/claude/ms"; D = "/home/claude/vx/research/veritas-externa-001"
M = {"M1_drop_aws": ('    (re.compile(r"\\b(?:AKIA|ASIA)[0-9A-Z]{16}\\b"), \'[REDACTED_SECRET]\', ("akia", "asia")),\n', ""),
     "M2_no_prefix_keys": ("(?:[a-z0-9]+[_-])*(?:senha", "(?:senha"),
     "M3_backslash_in_value": ("([^\\s'\\\"\\\\(),]{4,}+)", "([^\\s'\\\"(),]{4,}+)"),
     "M4_no_call_guard": ("([^\\s'\\\"\\\\(),]{4,}+)(?!\\()", "([^\\s'\\\"\\\\]{4,})"),
     "M8_always_redact": ("    if quote or sep == \"=\" or any(ch.isdigit() for ch in value):", "    if True:"),
     "M9_never_colon": ("    if quote or sep == \"=\" or any(ch.isdigit() for ch in value):", "    if quote or sep == \"=\":"),
     "M5_old_marker": ("'[REDACTED_SECRET]', (\"sk-\",)),", "'[REDACTED]', (\"sk-\",)),"),
     "M7_hint_typo": ('("senha", "passw", "pwd", "secret", "api", "token")', '("senha", "pwd", "secret", "api", "token")'),
     "M6_loop_once": ("    for pattern, replacement, hints in _SCRUB_PATTERNS:\n", "    for pattern, replacement, hints in _SCRUB_PATTERNS[:1]:\n")}
res = {}
for name, (a, b) in M.items():
    tmp = tempfile.mkdtemp(); dst = os.path.join(tmp, "t"); shutil.copytree(SRC + "/src", dst + "/src")
    p = dst + "/src/ai_coordinator/storage.py"; s = open(p).read(); assert s.count(a) == 1, (name, s.count(a)); open(p, "w").write(s.replace(a, b))
    r = subprocess.run([sys.executable, "-P", "-m", "pytest", "-q", "-p", "no:cacheprovider", f"{D}/tests/test_ps37_storage_scrub.py"],
                       env={**os.environ, "PYTHONPATH": dst + "/src"}, capture_output=True, text=True, timeout=100, cwd=tmp)
    res[name] = "killed" if r.returncode else "survived"; print(name, res[name], r.stdout.strip().splitlines()[-1]); shutil.rmtree(tmp)
json.dump(res, open(sys.argv[1], "w"), indent=1)
