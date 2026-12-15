"""M22 - interrupted activations followed by a retry with leftover collection (CUTOVER_GC=1).

Usage: python3 -m experiments.cutover_gc_lab <0.6.1-root> <alpha2-root> <relocatable-runtime>
Reuses the CP-004 helpers; the CP-004 data file is not touched.
"""
import json
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from experiments.cutover_lab import STEPS, activate, build, health


def main(stable, alpha, runtime):
    out = {"steps": list(STEPS), "runs": []}
    with TemporaryDirectory(prefix="modularitas-gc-") as scratch:
        scratch = Path(scratch)
        rt = scratch / "runtime"
        shutil.copytree(runtime, rt, symlinks=True)
        py = rt / "bin" / "python3"
        env = dict(PATH="/usr/bin:/bin", HOME=str(scratch), LANG="C.UTF-8", PIP_NO_INDEX="1",
                   PIP_CONFIG_FILE="/dev/null", PIP_DISABLE_PIP_VERSION_CHECK="1", SOURCE_DATE_EPOCH="1700000000")
        rels = {}
        for rid, src in (("0.6.1", stable), ("0.7.0a2", alpha)):
            wheel, digest = build(py, Path(src), scratch / "dist" / rid, env)
            rels[rid] = dict(id=rid, wheel=wheel, sha=digest)
        base = scratch / "base"
        assert activate(env, py, base, rels["0.6.1"], []).returncode == 0
        gc_env = dict(env, CUTOVER_GC="1")
        for step in STEPS:
            for rep in range(2):
                root = scratch / f"gc-{step}-{rep}"
                shutil.copytree(base, root, symlinks=True)
                killed = activate(env, py, root, rels["0.7.0a2"], [], kill=step)
                before = health(env, py, root)
                retry = activate(gc_env, py, root, rels["0.7.0a2"], [])
                after = health(env, py, root)
                out["runs"].append(dict(step=step, rep=rep, kill_exit=killed.returncode, before_retry=before,
                                        retry_exit=retry.returncode, after_retry=after))
        # Leftover from another, still-running activation is never live state: current stays intact.
        root = scratch / "live-guard"
        shutil.copytree(base, root, symlinks=True)
        (root / "releases" / ".stage-foreign-1").mkdir(parents=True)
        (root / ".current-999999").symlink_to(Path("releases") / "missing")
        r = activate(gc_env, py, root, rels["0.6.1"], [])
        out["live_guard"] = dict(exit=r.returncode, after=health(env, py, root))
    return out


if __name__ == "__main__":
    json.dump(main(*sys.argv[1:4]), sys.stdout, indent=1)
