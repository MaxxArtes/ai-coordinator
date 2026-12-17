"""Mutação do P-A46 (material privado) sobre /home/claude/a2a46, rodando tests/test_pa46_approvals_mailbox.py."""
import json, os, shutil, subprocess, sys, tempfile
SRC = "/home/claude/a2a46"; D = "/home/claude/vx/research/veritas-externa-001"; F = "src/ai_coordinator/tool_broker.py"
M = {
 "M1_read_whole_file": ("                                data = rf.read(MAILBOX_REQUEST_MAX_BYTES + 1)\n", "                                data = rf.read()\n"),
 "M2_no_size_refusal": ("                                if len(data) > MAILBOX_REQUEST_MAX_BYTES:\n", "                                if False:\n"),
 "M3_not_bound_to_params": (' and req.get("digest") == digest', ""),
 "M4_not_bound_to_run": (' and req["run_id"] == run_id', ""),
 "M5_not_spent": ('                    req["status"] = "consumed"\n', "                    pass\n"),
 "M6_no_expiry": (' or a.get("expires_monotonic", now + 1) <= now', ""),
 "M7_no_per_task_cap": ("                if open_for_task >= APPROVAL_PENDING_MAX_PER_TASK:\n", "                if False:\n"),
 "M8_store_oversized": ("            and len(json.dumps(parameters)) <= tool_def.max_payload_bytes\n", ""),
 "M9_reapprove": ('            if not req or req["status"] != "pending":\n', "            if not req:\n"),
 "M10_spend_pending": ('if (req["status"] == "approved" and', 'if (req["status"] in ("approved", "pending") and'),
}
res = {}
for name, (a, b) in M.items():
    tmp = tempfile.mkdtemp(); dst = os.path.join(tmp, "t"); shutil.copytree(SRC + "/src", dst + "/src")
    p = os.path.join(dst, F); s = open(p).read(); assert s.count(a) == 1, (name, s.count(a)); open(p, "w").write(s.replace(a, b))
    r = subprocess.run([sys.executable, "-P", "-m", "pytest", "-q", "-p", "no:cacheprovider", f"{D}/tests/test_pa46_approvals_mailbox.py"],
                       env={**os.environ, "PYTHONPATH": dst + "/src"}, capture_output=True, text=True, timeout=100, cwd=tmp)
    res[name] = {"result": "killed" if r.returncode else "survived", "tail": r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-200:]}
    print(name, res[name], flush=True); shutil.rmtree(tmp)
json.dump(res, open(sys.argv[1], "w"), indent=1)
