"""Isolated process and package helpers for MODULARITAS."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import time


def environment(root):
    home = root / "home"
    home.mkdir(exist_ok=True)
    return dict(PATH=os.environ["PATH"], HOME=str(home), LANG="C.UTF-8",
                AI_COORDINATOR_HOME=str(root / "state"), PYTHONIOENCODING="utf-8",
                PIP_CONFIG_FILE=os.devnull, PIP_NO_INDEX="1",
                PIP_DISABLE_PIP_VERSION_CHECK="1", PYTHONHASHSEED="0",
                SOURCE_DATE_EPOCH="1700000000")


def run(args, env, cwd, *, ok=True):
    result = subprocess.run([str(x) for x in args], env=env, cwd=cwd,
                            capture_output=True, text=True, encoding="utf-8", timeout=50)
    if ok and result.returncode:
        raise RuntimeError(f"{Path(str(args[0])).name} exited {result.returncode}: {result.stderr[-800:]}")
    return result


def bootstrap_venv(root, env, *, system=False, python=sys.executable):
    venv = root / "venv"
    flags = ["--system-site-packages"] if system else []
    run([python, "-m", "venv", *flags, venv], env, root)
    return venv / "bin" / "python"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def measure(call):
    start = time.perf_counter_ns()
    result = call()
    return result, (time.perf_counter_ns() - start) / 1e6
