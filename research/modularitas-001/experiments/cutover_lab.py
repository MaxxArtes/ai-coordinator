"""M15 · Update, rollback and interruption with real built releases (0.5.1, 0.6.1, 0.7.0a2)
installed by the prototype cutover, on a relocatable CPython copy. POSIX, scratch dirs only."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from tempfile import TemporaryDirectory

LAB = Path(__file__).resolve().parent.parent
CUTOVER = LAB / "prototypes" / "cutover.py"
sys.path.insert(0, str(LAB / "prototypes"))
from cutover import STEPS, schema_signature, verify_record  # noqa: E402


def sh(args, env, ok=True, **kw):
    r = subprocess.run([str(a) for a in args], env=env, capture_output=True, text=True, timeout=180, **kw)
    if ok and r.returncode:
        raise RuntimeError(f"{args[:3]} -> {r.returncode}: {r.stderr[-500:]}")
    return r


def build(py, src, out, env, mutate=False):
    work = out / "src"
    shutil.copytree(src, work, ignore=shutil.ignore_patterns(".git", "desktop", "tests", "evals", "research",
                                                             "plugins", "docs", "__pycache__"))
    if mutate:
        p = work / "src" / "ai_coordinator" / "COORDINATOR.example.md"
        p.write_text(p.read_text(encoding="utf-8") + "\n<!-- variante -->\n", encoding="utf-8")
    sh([py, "-m", "pip", "wheel", "--no-deps", "--no-build-isolation", "--no-index", "-w", out, work], env)
    wheel = next(out.glob("*.whl"))
    return wheel, sha256(wheel.read_bytes()).hexdigest()


def activate(env, py, root, rel, schemas, kill=None):
    args = dict(root=str(root), python=str(py), wheel=str(rel["wheel"]), sha=rel["sha"], id=rel["id"],
                schemas=schemas, database=str(root / "state" / "coordination.sqlite"))
    e = dict(env, KILL_AT=kill) if kill else env
    return sh([py, "-I", CUTOVER, json.dumps(args)], e, ok=False)


def current(env, py, root, *cli):
    site = root / "current" / "site"
    code = "import sys;sys.path.insert(0,sys.argv[1]);"
    if cli:
        code += "from ai_coordinator.cli import main;sys.argv=['ai-coordinator',*sys.argv[2:]];sys.exit(main())"
    else:
        code += "import ai_coordinator;print(ai_coordinator.__version__)"
    return sh([py, "-I", "-W", "ignore", "-c", code, site, *cli], dict(env, AI_COORDINATOR_HOME=str(root / "state")),
              ok=False, cwd=root)


def health(env, py, root):
    target = os.readlink(root / "current") if (root / "current").is_symlink() else None
    ok_record = False
    if target:
        try:
            verify_record(root / "current" / "site")
            ok_record = True
        except SystemExit:
            pass
    v = current(env, py, root) if target else None
    return dict(target=target, record_ok=ok_record, version=v.stdout.strip() if v and v.returncode == 0 else None,
                stages_left=len(list((root / "releases").glob(".stage-*"))) if (root / "releases").exists() else 0,
                tmp_links_left=len(list(root.glob(".current-*"))))


def execute(sources, runtime):
    out = dict(steps=list(STEPS))
    with TemporaryDirectory(prefix="modularitas-cutover-") as scratch:
        scratch = Path(scratch)
        rt = scratch / "runtime"
        shutil.copytree(runtime, rt, symlinks=True)
        py = rt / "bin" / "python3"
        env = dict(PATH="/usr/bin:/bin", HOME=str(scratch), LANG="C.UTF-8", PIP_NO_INDEX="1",
                   PIP_CONFIG_FILE=os.devnull, PIP_DISABLE_PIP_VERSION_CHECK="1", SOURCE_DATE_EPOCH="1700000000")
        rels = {}
        for rid, src in sources.items():
            wheel, digest = build(py, src, scratch / "dist" / rid, env)
            rels[rid] = dict(id=rid, wheel=wheel, sha=digest)
        tw, _ = build(py, sources["0.7.0a2"], scratch / "dist" / "tampered", env, mutate=True)
        rels["tampered"] = dict(id="0.7.0a2-x", wheel=tw, sha=rels["0.7.0a2"]["sha"])
        # Schema signatures of a fresh 0.5.1 DB and after 0.6.1 migration.
        probe = scratch / "probe"
        r0 = activate(env, py, probe, rels["0.5.1"], [])
        assert r0.returncode == 0, r0.stderr
        task = json.loads(current(env, py, probe, "new", "--project", probe, "--goal", "assinatura").stdout)
        s_old = schema_signature(probe / "state" / "coordination.sqlite")
        assert activate(env, py, probe, rels["0.6.1"], [s_old]).returncode == 0
        current(env, py, probe, "resume", "--task", task["id"])
        s_new = schema_signature(probe / "state" / "coordination.sqlite")
        schemas = {"0.5.1": [s_old], "0.6.1": [s_old, s_new], "0.7.0a2": [s_old, s_new]}
        out["schema_changed"] = s_old != s_new
        out["wheels"] = {k: v["sha"] for k, v in rels.items()}
        # Lifecycle: install, upgrade twice, rollback compatible, rollback blocked, tampered blocked.
        life = scratch / "life"
        seq = []
        for rid in ("0.5.1",):
            seq.append(("install 0.5.1", activate(env, py, life, rels[rid], schemas[rid]).returncode))
        t = json.loads(current(env, py, life, "new", "--project", life, "--goal", "ciclo de vida ç").stdout)
        seq.append(("upgrade 0.6.1", activate(env, py, life, rels["0.6.1"], schemas["0.6.1"]).returncode))
        current(env, py, life, "resume", "--task", t["id"])
        seq.append(("upgrade 0.7.0a2", activate(env, py, life, rels["0.7.0a2"], schemas["0.7.0a2"]).returncode))
        seq.append(("rollback 0.6.1", activate(env, py, life, rels["0.6.1"], schemas["0.6.1"]).returncode))
        blocked = activate(env, py, life, rels["0.5.1"], schemas["0.5.1"])
        seq.append(("rollback 0.5.1 after migration", blocked.returncode))
        bad = activate(env, py, life, rels["tampered"], schemas["0.7.0a2"])
        seq.append(("tampered same version", bad.returncode))
        final = json.loads(current(env, py, life, "resume", "--task", t["id"]).stdout)
        out["lifecycle"] = dict(sequence=seq, blocked_reason=blocked.stderr.strip().splitlines()[-1][:120],
                                tampered_reason=bad.stderr.strip().splitlines()[-1][:120],
                                health=health(env, py, life), task_goal_kept=final["task"]["goal"] == "ciclo de vida ç")
        # Interruption at each step, three repetitions.
        kills = []
        base = scratch / "base"
        assert activate(env, py, base, rels["0.6.1"], schemas["0.6.1"]).returncode == 0
        for step in STEPS:
            for rep in range(3):
                root = scratch / f"kill-{step}-{rep}"
                shutil.copytree(base, root, symlinks=True)
                r = activate(env, py, root, rels["0.7.0a2"], schemas["0.7.0a2"], kill=step)
                h = health(env, py, root)
                retry = activate(env, py, root, rels["0.7.0a2"], schemas["0.7.0a2"])
                h2 = health(env, py, root)
                kills.append(dict(step=step, rep=rep, exit=r.returncode, after_kill=h, retry_exit=retry.returncode,
                                  after_retry_version=h2["version"], after_retry_record=h2["record_ok"]))
        out["interruptions"] = kills
        # Readers during repeated swaps between two staged releases.
        swap = scratch / "swap"
        assert activate(env, py, swap, rels["0.6.1"], schemas["0.6.1"]).returncode == 0
        assert activate(env, py, swap, rels["0.7.0a2"], schemas["0.7.0a2"]).returncode == 0
        reader = subprocess.Popen([py, "-I", "-c", (
            "import subprocess,sys,collections;c=collections.Counter()\n"
            "for i in range(150):\n"
            "  r=subprocess.run([sys.argv[1],'-I','-c','import sys,os;sys.path.insert(0,os.path.realpath(sys.argv[1]));"
            "import ai_coordinator;print(ai_coordinator.__version__)',sys.argv[2]],capture_output=True,text=True)\n"
            "  c[r.stdout.strip() if r.returncode==0 else 'FAIL']+=1\n"
            "print(dict(c))"), py, swap / "current" / "site"], env=env, stdout=subprocess.PIPE, text=True)
        swaps = 0
        t0 = time.perf_counter()
        while reader.poll() is None and swaps < 400:
            rid = "0.6.1" if swaps % 2 else "0.7.0a2"
            swaps += activate(env, py, swap, rels[rid], schemas[rid]).returncode == 0
        observed = reader.communicate()[0].strip()
        out["readers_during_swaps"] = dict(swaps=swaps, seconds=round(time.perf_counter() - t0, 1), reads=observed)
        # Concurrent activators.
        conc = scratch / "conc"
        assert activate(env, py, conc, rels["0.6.1"], schemas["0.6.1"]).returncode == 0
        procs = []
        for i in range(6):
            rid = "0.7.0a2" if i % 2 == 0 else "0.6.1"
            args = dict(root=str(conc), python=str(py), wheel=str(rels[rid]["wheel"]), sha=rels[rid]["sha"], id=rid,
                        schemas=schemas[rid], database=str(conc / "state" / "coordination.sqlite"))
            procs.append(subprocess.Popen([py, "-I", CUTOVER, json.dumps(args)], env=env,
                                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True))
        codes = [p.wait() for p in procs]
        out["concurrent_activators"] = dict(exits=codes, health=health(env, py, conc))
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("v051", type=Path)
    parser.add_argument("stable", type=Path)
    parser.add_argument("alpha", type=Path)
    parser.add_argument("runtime", type=Path)
    a = parser.parse_args()
    src = {"0.5.1": a.v051.resolve(), "0.6.1": a.stable.resolve(), "0.7.0a2": a.alpha.resolve()}
    print(json.dumps(execute(src, a.runtime.resolve()), indent=2, ensure_ascii=False))
