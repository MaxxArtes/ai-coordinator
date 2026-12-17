"""Mutation check for P-S42 on the alpha.2 tree. Each mutant must make the test file fail."""
import json, shutil, subprocess, sys, tempfile, os
from pathlib import Path
tree = Path(sys.argv[1]); test = sys.argv[2]; out = sys.argv[3]
F = "src/ai_coordinator/tool_broker.py"
M = {
 "M1_dir_follow": ('    dflags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | cloexec\n    fd = os.open(str(root_r), dflags)',
                   '    dflags = os.O_RDONLY | os.O_DIRECTORY | cloexec\n    fd = os.open(str(root_r), dflags)'),
 "M2_file_follow": ('os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0) | cloexec, dir_fd=fd)',
                    'os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | cloexec, dir_fd=fd)'),
 "M3_no_nlink": ('    if deny_hardlinks and st.st_nlink > 1:', '    if False and st.st_nlink > 1:'),
 "M4_no_private_inode": ('            if priv_id is not None and (st.st_dev, st.st_ino) == priv_id:', '            if False:'),
 "M5_listdir_follow": ('"size": item.stat(follow_symlinks=False).st_size if item.is_file(follow_symlinks=False) else 0,',
                       '"size": item.stat().st_size if item.is_file() else 0,'),
 "M6_search_plain_open": ('            if os.name == "nt" or not hasattr(os, "O_NOFOLLOW"):\n                handle = open(file_path, "rb")',
                          '            if True:\n                handle = open(file_path, "rb")'),
 "M7_open_by_path": ('    if os.name == "nt" or not hasattr(os, "O_NOFOLLOW"):\n        return safe_target.open("rb")',
                     '    if True:\n        return safe_target.open("rb")'),
 "M9_private_missing_ignored": ('        except FileNotFoundError as err:\n            # the private', '        except FileNotFoundError:\n            priv_id = None\n        if False:\n            # the private'),
 "M8_listdir_by_path": ('    if os.name == "nt" or not hasattr(os, "O_NOFOLLOW"):\n        scan_target = safe_target',
                        '    if True:\n        scan_target = safe_target'),
}
res = {}
for name, (a, b) in M.items():
    d = Path(tempfile.mkdtemp(prefix="mut42_")) / "t"
    shutil.copytree(tree, d, symlinks=True)
    src = (d / F).read_text()
    if src.count(a) != 1:
        res[name] = "pattern_count_%d" % src.count(a); continue
    (d / F).write_text(src.replace(a, b))
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", test], cwd=d,
                       env={**os.environ, "PYTHONPATH": "src"}, capture_output=True, text=True, timeout=120)
    last = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-200:]
    res[name] = {"killed": r.returncode != 0, "summary": last}
    shutil.rmtree(d.parent)
Path(out).write_text(json.dumps(res, indent=1)); print(json.dumps(res, indent=1))
