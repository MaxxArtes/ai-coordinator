"""Mutação do P-E48 sobre /home/claude/me48, rodando tests/test_pe48_credentials.py."""
import json, os, shutil, subprocess, sys, tempfile
SRC = "/home/claude/me48"; D = "/home/claude/vx/research/veritas-externa-001"; F = "src/ai_coordinator/storage.py"
M = {
 "M1_no_min_secret": ("            if len(self.supervisor_secret) < SUPERVISOR_SECRET_MIN_BYTES:\n", "            if False:\n"),
 "M2_no_empty_key_check": ("            if not canonical_key:\n                raise _credential_state_error", "            if False:\n                raise _credential_state_error"),
 "M3_no_one_sided_check": ("        if secret_exists != key_exists:\n", "        if False:\n"),
 "M4_min_1_byte": ("SUPERVISOR_SECRET_MIN_BYTES = 32\n", "SUPERVISOR_SECRET_MIN_BYTES = 1\n"),
 "M5_publish_secret_before_staging_key": ("        staged.append((_stage_secret_file(secret_file, secret), secret_file))\n",
                                          "        _publish_secret_file(_stage_secret_file(secret_file, secret), secret_file)\n"),
 "M6_double_close_masks_error": ("        os.close(fd)\n        _unlink_quiet(tmp)\n        raise\n", "        os.close(fd)\n        os.close(fd)\n        _unlink_quiet(tmp)\n        raise\n"),
 "M7_tmp_left_on_error": ("        os.close(fd)\n        _unlink_quiet(tmp)\n        raise\n", "        os.close(fd)\n        raise\n"),
 "M8_no_leftover_cleanup": ("            _unlink_quiet(leftover)  #", "            pass  #"),
 "M9_overwrite_with_replace": ("            os.link(tmp, path)\n", "            os.replace(tmp, path)\n"),
 "M10_no_exists_precheck": ("    if os.path.lexists(path):\n        raise FileExistsError(17, \"Arquivo de credencial ja existe\", str(path))\n    tmp =", "    tmp ="),
 "M11_no_fsync": ("        os.fsync(fd)\n", "        pass\n"),
}
res = {}
for name, (a, b) in M.items():
    tmp = tempfile.mkdtemp(); dst = os.path.join(tmp, "t"); shutil.copytree(SRC + "/src", dst + "/src")
    p = os.path.join(dst, F); s = open(p).read(); assert s.count(a) == 1, (name, s.count(a)); open(p, "w").write(s.replace(a, b))
    r = subprocess.run([sys.executable, "-P", "-m", "pytest", "-q", "-p", "no:cacheprovider", f"{D}/tests/test_pe48_credentials.py"],
                       env={**os.environ, "PYTHONPATH": dst + "/src"}, capture_output=True, text=True, timeout=100, cwd=tmp)
    res[name] = {"result": "killed" if r.returncode else "survived", "tail": r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-200:]}
    print(name, res[name], flush=True); shutil.rmtree(tmp)
json.dump(res, open(sys.argv[1], "w"), indent=1)
