"""M21 - the product's own Core tests on several interpreters present on the host.

Usage: python3 -m experiments.interpreter_lab <alpha2-root> <relocatable-python>   (JSON to stdout)
pytest is not installed anywhere: an overlay of symlinks to the pure-Python pytest found on the
host is prepended for interpreters that lack it. Nothing is downloaded.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

SUBSET = ["test_core.py", "test_invariants_and_resource_ledger.py", "test_mission_control.py",
          "test_phase4b_multiplatform_regression.py", "test_phase4b_worker_audit.py",
          "test_launcher_project_identity.py", "test_dag_versioning.py"]
PURE = ["pytest", "_pytest", "pluggy", "iniconfig", "packaging", "pygments", "py.py"]
HOST_SITE = Path("/usr/local/lib/python3.13/dist-packages")


def run(python, alpha, overlay):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    path = [str(Path(alpha) / "src")]
    has = subprocess.run([python, "-c", "import pytest"], capture_output=True).returncode == 0
    if not has:
        path.append(str(overlay))
    env["PYTHONPATH"] = os.pathsep.join(path)
    with tempfile.TemporaryDirectory(prefix="mod-interp-") as home:
        env["AI_COORDINATOR_HOME"] = home
        env["HOME"] = home
        t = time.monotonic()
        r = subprocess.run([python, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--maxfail=50",
                            *[str(Path(alpha) / "tests" / f) for f in SUBSET]],
                           cwd=alpha, env=env, capture_output=True, text=True, timeout=900)
    tail = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr.strip()[-300:]
    counts = {k: int(v) for v, k in re.findall(r"(\d+) (passed|failed|error|errors|skipped|xfailed)", tail)}
    failed = sorted(set(re.findall(r"^FAILED (\S+)", r.stdout, re.M)))[:20]
    errors = sorted(set(re.findall(r"^ERROR (\S+)", r.stdout, re.M)))[:20]
    version = subprocess.run([python, "-c", "import sys;print(sys.version.split()[0])"],
                             capture_output=True, text=True).stdout.strip()
    return {"python": version, "pytest_from_overlay": not has, "exit": r.returncode, "summary": tail,
            "counts": counts, "failed": failed, "errors": errors, "seconds": round(time.monotonic() - t, 1)}


def main(alpha, relocatable):
    with tempfile.TemporaryDirectory(prefix="mod-overlay-") as overlay:
        for name in PURE:
            if (HOST_SITE / name).exists():
                os.symlink(HOST_SITE / name, Path(overlay) / name)
        runs = [run(p, alpha, overlay) for p in ("python3.11", "python3.12", "python3.13", relocatable)]
    return {"subset": SUBSET, "runs": runs}


if __name__ == "__main__":
    json.dump(main(sys.argv[1], sys.argv[2]), sys.stdout, indent=1)
