#!/usr/bin/env python3
"""Lossless output compactor used by the Bash rewrite (PreToolUse updatedInput).

Runs the original command via bash -c, keeps the full stdout/stderr in a log file under
COORD_LOG_DIR (sha256 printed), and prints a compact view: exit code preserved, stderr kept
verbatim (bounded), repetitive stdout lines collapsed, long stdout reduced to head+tail.
Exit code of the original command is returned unchanged.
"""
import hashlib
import os
import re
import subprocess
import sys
import uuid

HEAD, TAIL, MAX_ERR = 40, 40, 8000
NUM = re.compile(r"\d+")


def collapse(lines):
    out, prev, run = [], None, 0
    for line in lines:
        key = NUM.sub("#", line)
        if key == prev:
            run += 1
            continue
        if run:
            out.append(f"  [... {run} similar lines collapsed]")
        out.append(line)
        prev, run = key, 0
    if run:
        out.append(f"  [... {run} similar lines collapsed]")
    return out


def main():
    cmd = sys.argv[sys.argv.index("--") + 1:]
    proc = subprocess.run(cmd, capture_output=True)
    raw = proc.stdout + b"\n--stderr--\n" + proc.stderr
    log_dir = os.environ.get("COORD_LOG_DIR", "/tmp")
    log_id = uuid.uuid4().hex[:12]
    path = os.path.join(log_dir, f"coord-{log_id}.log")
    with open(path, "wb") as fh:
        fh.write(raw)
    lines = collapse(proc.stdout.decode("utf-8", "replace").splitlines())
    if len(lines) > HEAD + TAIL:
        lines = lines[:HEAD] + [f"  [... {len(lines) - HEAD - TAIL} lines omitted]"] + lines[-TAIL:]
    sys.stdout.write("\n".join(lines) + ("\n" if lines else ""))
    err = proc.stderr.decode("utf-8", "replace")
    if err:
        sys.stderr.write(err[:MAX_ERR] + ("\n[stderr truncated]\n" if len(err) > MAX_ERR else ""))
    sys.stdout.write(f"[coord: exit={proc.returncode} full_log={path} sha256={hashlib.sha256(raw).hexdigest()[:16]}]\n")
    sys.exit(proc.returncode)


if __name__ == "__main__":
    main()
