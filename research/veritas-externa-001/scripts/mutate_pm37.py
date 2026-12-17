"""Mutação do P-M37 sobre /home/claude/mm (main + P-M37), rodando tests/test_pm37_mcp_errors.py."""
import json, os, shutil, subprocess, sys, tempfile
SRC = "/home/claude/mm"; D = "/home/claude/vx/research/veritas-externa-001"
M = {"M1_no_wrap": ("    @server.tool()\n    @anticipated\n", "    @server.tool()\n", True),
     "M2_no_wraps": ("        @functools.wraps(fn)\n", "", False),
     "M3_no_scrub": ("raise ToolError(scrub(str(exc))) from exc", "raise ToolError(str(exc)) from exc", False),
     "M4_catch_nothing": ("except (ValueError, KeyError, PermissionError) as exc:", "except () as exc:", False),
     "M5_generic_message": ("raise ToolError(scrub(str(exc))) from exc", "raise ToolError('erro') from exc", False)}
res = {}
for name, (a, b, allc) in M.items():
    tmp = tempfile.mkdtemp(); dst = os.path.join(tmp, "t"); shutil.copytree(SRC + "/src", dst + "/src")
    p = dst + "/src/ai_coordinator/mcp_server.py"; s = open(p).read()
    assert (s.count(a) >= 1 if allc else s.count(a) == 1), name
    open(p, "w").write(s.replace(a, b) if allc else s.replace(a, b, 1))
    r = subprocess.run([sys.executable, "-P", "-m", "pytest", "-q", "-p", "no:cacheprovider", f"{D}/tests/test_pm37_mcp_errors.py"],
                       env={**os.environ, "PYTHONPATH": dst + "/src"}, capture_output=True, text=True, timeout=100, cwd=tmp)
    res[name] = "killed" if r.returncode else "survived"; print(name, res[name], r.stdout.strip().splitlines()[-1]); shutil.rmtree(tmp)
json.dump(res, open(sys.argv[1], "w"), indent=1)
