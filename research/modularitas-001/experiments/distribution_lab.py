"""M14 · Offline build and distribution without a user-installed Python.
Uses a relocatable CPython already present on the host (python-build-standalone layout,
with setuptools/wheel/cryptography installed by its vendor) copied into scratch dirs.
Builds alpha.2 twice, checks identity, assembles a self-contained bundle, relocates it,
runs it inside a mount namespace where every system Python is hidden, and tests zipapp."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import time
from tempfile import TemporaryDirectory
import zipapp
from zipfile import ZipFile

HIDE = ["/usr/lib/python3", "/usr/lib/python3.11", "/usr/lib/python3.12", "/usr/lib/python3.13",
        "/usr/local/lib/python3.13", "/opt/google-cloud-sdk", "/root/.local"]
HIDE_BIN = ["/usr/bin/python3", "/usr/bin/python3.11", "/usr/bin/python3.12", "/usr/bin/python3.13",
            "/usr/local/bin/python3", "/usr/bin/python"]


def sh(args, env, cwd, ok=True, timeout=180):
    r = subprocess.run([str(a) for a in args], env=env, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    if ok and r.returncode:
        raise RuntimeError(f"{args[:3]} -> {r.returncode}: {r.stderr[-600:]}")
    return r


def base_env(root):
    (root / "home").mkdir(exist_ok=True)
    return dict(PATH="/usr/bin:/bin", HOME=str(root / "home"), LANG="C.UTF-8",
                AI_COORDINATOR_HOME=str(root / "state"), PIP_NO_INDEX="1", PIP_CONFIG_FILE=os.devnull,
                PIP_DISABLE_PIP_VERSION_CHECK="1", SOURCE_DATE_EPOCH="1700000000", PYTHONHASHSEED="0")


def digest(p):
    return sha256(Path(p).read_bytes()).hexdigest()


def payload_digest(wheel):
    with ZipFile(wheel) as z:
        entries = sorted((n, sha256(z.read(n)).hexdigest()) for n in z.namelist()
                         if not n.endswith(".dist-info/RECORD"))
    return sha256(json.dumps(entries).encode()).hexdigest()


def source_copy(src, dst, mutate=False):
    dst.mkdir(parents=True)
    for name in ("pyproject.toml", "README.md", "LICENSE", "NOTICE"):
        shutil.copyfile(src / name, dst / name)
    shutil.copytree(src / "src", dst / "src", ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"))
    if mutate:
        ex = dst / "src" / "ai_coordinator" / "COORDINATOR.example.md"
        ex.write_text(ex.read_text(encoding="utf-8") + "\n<!-- variante benigna -->\n", encoding="utf-8")


def build(py, source, out, env):
    out.mkdir(parents=True, exist_ok=True)
    sh([py, "-m", "pip", "wheel", "--no-deps", "--no-build-isolation", "--no-index", "-w", out, source], env, source)
    sdist = sh([py, "-c", "import setuptools.build_meta as b,sys;print(b.build_sdist(sys.argv[1]))", out], env, source)
    return next(out.glob("*.whl")), out / sdist.stdout.strip().splitlines()[-1]


def in_namespace(cmd, env, cwd):
    mounts = " && ".join([f"mount -t tmpfs none '{d}'" for d in HIDE if Path(d).exists()] +
                         [f"mount --bind /dev/null '{b}'" for b in HIDE_BIN if Path(b).exists()])
    script = f"{mounts} && cd '{cwd}' && exec {cmd}"
    return sh(["unshare", "-rm", "/bin/sh", "-c", script], env, cwd, ok=False)


def execute(alpha, runtime):
    out = {}
    with TemporaryDirectory(prefix="modularitas-dist-") as scratch:
        scratch = Path(scratch)
        rt = scratch / "toolchain"
        shutil.copytree(runtime, rt, symlinks=True)
        py = rt / "bin" / "python3"
        env = base_env(scratch)
        out["toolchain"] = json.loads(sh([py, "-c", "import sys,json,setuptools,wheel,pip,sqlite3;print(json.dumps("
                                          "dict(python=sys.version.split()[0],setuptools=setuptools.__version__,"
                                          "wheel=wheel.__version__,pip=pip.__version__,sqlite=sqlite3.sqlite_version)))"],
                                         env, scratch).stdout)
        builds = []
        for i, mutate in enumerate((False, False, True)):
            src = scratch / f"src-{i}-{'variante' if mutate else 'limpo'}"
            source_copy(alpha, src, mutate)
            t0 = time.perf_counter()
            wheel, sdist = build(py, src, scratch / f"dist-{i}", env)
            from_sdist_dir = scratch / f"from-sdist-{i}"
            sh([py, "-m", "pip", "wheel", "--no-deps", "--no-build-isolation", "--no-index", "-w", from_sdist_dir,
                sdist], env, scratch)
            builds.append(dict(variant="benign" if mutate else "clean", wheel=wheel.name,
                               wheel_sha256=digest(wheel), sdist_sha256=digest(sdist),
                               payload=payload_digest(wheel),
                               wheel_from_sdist_sha256=digest(next(from_sdist_dir.glob("*.whl"))),
                               build_s=round(time.perf_counter() - t0, 2), path=str(wheel)))
        out["builds"] = [{k: v for k, v in b.items() if k != "path"} for b in builds]
        clean_wheel = Path(builds[0]["path"])
        # Self-contained bundle in a path with spaces and accents.
        bundle = scratch / "Distribuição Offline" / "AI Coordinator"
        shutil.copytree(runtime, bundle / "runtime", symlinks=True)
        bpy = bundle / "runtime" / "bin" / "python3"
        req = scratch / "lock.txt"
        req.write_text(f"ai-coordinator @ {clean_wheel.as_uri()} --hash=sha256:{builds[0]['wheel_sha256']}\n")
        t0 = time.perf_counter()
        sh([bpy, "-m", "pip", "install", "--no-index", "--no-deps", "--require-hashes", "-r", req], env, scratch)
        install_s = time.perf_counter() - t0
        check = sh([bpy, "-m", "pip", "check"], env, scratch, ok=False)
        launcher = bundle / "ai-coordinator"
        launcher.write_text('#!/bin/sh\nHERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)\n'
                            'exec "$HERE/runtime/bin/python3" -I -m ai_coordinator.cli "$@"\n')
        launcher.chmod(0o755)
        archive = scratch / "ai-coordinator-bundle.tar.gz"
        with tarfile.open(archive, "w:gz") as tar:
            tar.add(bundle, arcname="AI Coordinator")
        size = sum(f.stat().st_size for f in bundle.rglob("*") if f.is_file() and not f.is_symlink())
        # Tampered bundle wheel must be refused by the hash lock before replacing anything.
        bad = scratch / "bad" / clean_wheel.name
        bad.parent.mkdir()
        shutil.copyfile(builds[2]["path"], bad)
        badreq = scratch / "bad.txt"
        badreq.write_text(f"ai-coordinator @ {bad.as_uri()} --hash=sha256:{builds[0]['wheel_sha256']}\n")
        tampered = sh([bpy, "-m", "pip", "install", "--no-index", "--no-deps", "--force-reinstall",
                       "--require-hashes", "-r", badreq], env, scratch, ok=False)
        # Relocate: move the bundle; generated console script keeps absolute shebang.
        moved = scratch / "outro lugar" / "AI Coordinator"
        moved.parent.mkdir()
        shutil.move(str(bundle), str(moved))
        project = scratch / "projeto ç"
        project.mkdir()
        nenv = dict(env, AI_COORDINATOR_HOME=str(scratch / "ns-state"))
        console = in_namespace(f"'{moved}/runtime/bin/ai-coordinator' --version", nenv, project)
        relative = in_namespace(f"'{moved}/ai-coordinator' new --project '{project}' --goal 'sem python do sistema'",
                                nenv, project)
        task = json.loads(relative.stdout) if relative.returncode == 0 else {}
        t0 = time.perf_counter()
        resume = in_namespace(f"'{moved}/ai-coordinator' resume --task {task.get('id', 'x')}", nenv, project)
        resume_ms = (time.perf_counter() - t0) * 1000
        api = in_namespace(f"'{moved}/runtime/bin/python3' -I -c \"import ai_coordinator.api as a,cryptography,sys;"
                           f"print(a.__file__.startswith('{moved}'), cryptography.__version__, sys.version.split()[0])\"",
                           nenv, project)
        negative = in_namespace("python3 --version", nenv, project)
        negative_abs = in_namespace("/usr/bin/python3.13 --version", nenv, project)
        out["bundle"] = dict(
            install_s=round(install_s, 2), pip_check=check.returncode, files_bytes=size,
            tar_gz_bytes=archive.stat().st_size, tampered_exit=tampered.returncode,
            tampered_reason="hash" if "hash" in tampered.stderr.lower() else tampered.stderr[-200:],
            relocated_console_script_exit=console.returncode,
            relocated_console_script_error=console.stderr.strip().splitlines()[-1][:160] if console.stderr.strip() else "",
            relocated_launcher_new_exit=relative.returncode, relocated_launcher_err=relative.stderr[-300:],
            resume_exit=resume.returncode, resume_ms=round(resume_ms, 1),
            resume_same_task=(json.loads(resume.stdout)["task"]["id"] == task.get("id")) if resume.returncode == 0 else False,
            api_probe=api.stdout.strip(), api_exit=api.returncode,
            hidden_python3_exit=negative.returncode, hidden_abs_python_exit=negative_abs.returncode)
        # zipapp: pure-Python Core with system Python 3.13, native dependency placed in the archive.
        za = scratch / "zipapp-src"
        shutil.copytree(alpha / "src" / "ai_coordinator", za / "ai_coordinator",
                        ignore=shutil.ignore_patterns("__pycache__"))
        site = next((moved / "runtime" / "lib").glob("python3.*/site-packages"))
        shutil.copytree(site / "cryptography", za / "cryptography")
        (za / "__main__.py").write_text("import sys\nfrom ai_coordinator.cli import main\nsys.exit(main())\n")
        pyz = scratch / "ai-coordinator.pyz"
        zipapp.create_archive(za, pyz, interpreter="/usr/bin/env python3")
        zenv = dict(env, AI_COORDINATOR_HOME=str(scratch / "zip-state"))
        z_new = sh([sys.executable, "-W", "ignore", pyz, "new", "--project", project, "--goal", "zipapp"], zenv, project, ok=False)
        z_crypto = sh([sys.executable, "-I", "-S", "-c", f"import sys;sys.path.insert(0,'{pyz}');from cryptography.hazmat.primitives.asymmetric import ed25519;ed25519.Ed25519PrivateKey.generate()"],
                      zenv, project, ok=False)
        out["zipapp"] = dict(bytes=pyz.stat().st_size, cli_new_exit=z_new.returncode,
                             cli_new_error=z_new.stderr.strip().splitlines()[-1][:160] if z_new.stderr.strip() else "",
                             native_import_from_zip_exit=z_crypto.returncode,
                             native_error=z_crypto.stderr.strip().splitlines()[-1][:160] if z_crypto.stderr else "")
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("alpha", type=Path)
    parser.add_argument("runtime", type=Path)
    a = parser.parse_args()
    print(json.dumps(execute(a.alpha.resolve(), a.runtime.resolve()), indent=2, ensure_ascii=False))
