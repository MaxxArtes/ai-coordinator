"""Mutação do P-U34 sobre /home/claude/mu (main + P-U34), rodando tests/test_pu34_cli_errors.py."""
import json, os, shutil, subprocess, sys, tempfile
SRC = "/home/claude/mu"; D = "/home/claude/vx/research/veritas-externa-001"
M = {"M1_exit_1": ("        return 2\n\n\ndef _main", "        return 1\n\n\ndef _main"),
     "M2_no_scrub": ('        emit({"error": scrub(str(exc))})\n        return 2', '        emit({"error": str(exc)})\n        return 2'),
     "M3_no_handler": ("        return _main()\n    except _CLI_HANDLED_ERRORS", "        return _main()\n    except KeyboardInterrupt"),
     "M4_stderr_text": ('        emit({"error": scrub(str(exc))})\n        return 2', '        print(scrub(str(exc)), file=sys.stderr)\n        return 2')}
res = {}
for name, (a, b) in M.items():
    tmp = tempfile.mkdtemp(); dst = os.path.join(tmp, "t"); shutil.copytree(SRC + "/src", dst + "/src")
    p = dst + "/src/ai_coordinator/cli.py"; s = open(p).read(); assert s.count(a) == 1, name; open(p, "w").write(s.replace(a, b))
    r = subprocess.run([sys.executable, "-P", "-m", "pytest", "-q", "-p", "no:cacheprovider", f"{D}/tests/test_pu34_cli_errors.py"],
                       env={**os.environ, "PYTHONPATH": dst + "/src"}, capture_output=True, text=True, timeout=100, cwd=tmp)
    res[name] = "killed" if r.returncode else "survived"; print(name, res[name], r.stdout.strip().splitlines()[-1]); shutil.rmtree(tmp)
json.dump(res, open(sys.argv[1], "w"), indent=1)
