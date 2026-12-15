"""Real clean offline install, identity and upgrade experiments; no registries."""
import argparse
from base64 import urlsafe_b64encode
import csv
from hashlib import sha256
from importlib import metadata
from io import StringIO
import json
from pathlib import Path, PurePosixPath
import shutil
import sys
import tarfile
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from experiments.common import bootstrap_venv, environment, measure, run, sha


DEPS = ("cryptography", "cffi", "pycparser")
VERIFY_INSTALLED = r"""
import importlib.metadata as m, hashlib, json
from base64 import urlsafe_b64encode
out = {}
for n in ('ai-coordinator', 'cryptography', 'cffi', 'pycparser'):
    d = m.distribution(n)
    verified = 0
    for p in d.files:
        if p.hash:
            assert p.hash.mode == 'sha256'
            b = p.locate().read_bytes()
            dig = urlsafe_b64encode(hashlib.sha256(b).digest()).decode().rstrip('=')
            assert dig == p.hash.value and len(b) == p.size
            verified += 1
    out[n] = {'version':d.version,'verified':verified}
print(json.dumps(out))
"""


def repack_installed(name, wheelhouse, env, root):
    """Use only recorded installed payload, verify each source entry; no original vendor wheel."""
    distribution = metadata.distribution(name)
    staging = root / f"deps-{name}"
    staging.mkdir()
    verified = 0
    for item in distribution.files or ():
        path = PurePosixPath(str(item))
        # The wheel installer regenerates this console launcher from entry_points.txt.
        if name == "cffi" and path == PurePosixPath("../../../bin/cffi-gen-src"):
            continue
        if path.is_absolute() or ".." in path.parts:
            raise ValueError(f"External installed file {path}")
        if path.suffix == ".pyc" or path.name in ("RECORD", "INSTALLER", "REQUESTED", "direct_url.json"):
            continue
        data = item.locate().read_bytes()
        check = urlsafe_b64encode(sha256(data).digest()).decode().rstrip("=")
        if not item.hash or item.hash.mode != "sha256" or check != item.hash.value or len(data) != item.size:
            raise ValueError(f"Installed RECORD mismatch for {path}")
        destination = staging / path
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)
        verified += 1
    before = set(wheelhouse.glob("*.whl"))
    run([sys.executable, "-m", "wheel", "pack", staging, "-d", wheelhouse], env, root)
    wheel, = set(wheelhouse.glob("*.whl")) - before
    return wheel, verified


def project_copy(source, destination):
    destination.mkdir()
    for name in ("pyproject.toml", "README.md", "LICENSE", "NOTICE"):
        shutil.copyfile(source / name, destination / name)
    shutil.copytree(source / "src", destination / "src",
                    ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"))


def build(source, target, env, root):
    target.mkdir(exist_ok=True)
    run([sys.executable, "-m", "pip", "wheel", "--no-deps", "--no-build-isolation",
         "--no-index", "--wheel-dir", target, source], env, root)
    wheel, = target.glob("*.whl")
    return wheel


def audit_wheel(wheel):
    with ZipFile(wheel) as archive:
        assert archive.testzip() is None
        record, = (name for name in archive.namelist() if name.endswith(".dist-info/RECORD"))
        seen = {}
        for name, digest, length in csv.reader(StringIO(archive.read(record).decode())):
            path = PurePosixPath(name)
            assert not path.is_absolute() and ".." not in path.parts and name not in seen
            if name != record:
                data = archive.read(name)
                assert digest == "sha256=" + urlsafe_b64encode(sha256(data).digest()).decode().rstrip("=")
                assert int(length) == len(data)
                seen[name] = sha256(data).hexdigest()
            else:
                assert not digest and not length
                seen[name] = None
        assert len(archive.namelist()) == len(seen) and set(archive.namelist()) == set(seen)
        return seen



def sdist_build(source, target, env):
    target.mkdir()
    output = run([sys.executable, "-c",
                  "import setuptools.build_meta as b; import sys; print(b.build_sdist(sys.argv[1]))",
                  target], env, source)
    return target / output.stdout.splitlines()[-1]


def sdist_contents(path):
    with tarfile.open(path) as bundle:
        return {entry.name: sha256(bundle.extractfile(entry).read()).hexdigest()
                for entry in bundle.getmembers() if entry.isfile()}


def execute(alpha, stable, dependency_wheelhouse=None):
    with TemporaryDirectory(prefix="modularitas-package-") as tmp:
        root = Path(tmp)
        env = environment(root)
        alpha_tree, stable_tree = root / "alpha", root / "stable"
        project_copy(alpha, alpha_tree)
        project_copy(stable, stable_tree)
        wheelhouse = root / "wheelhouse"
        wheelhouse.mkdir()
        dependency_entries = {}
        if dependency_wheelhouse:
            for original in dependency_wheelhouse.glob("*.whl"):
                if original.name.lower().startswith(DEPS):
                    shutil.copyfile(original, wheelhouse / original.name)
        else:
            for name in DEPS:
                wheel, count = repack_installed(name, wheelhouse, env, root)
                dependency_entries[wheel.name] = dict(sha256=sha(wheel), verified_origin_entries=count)
        for dependency in wheelhouse.glob("*.whl"):
            audit_wheel(dependency)
        a = build(alpha_tree, root / "wheel-alpha", env, root)
        b = build(stable_tree, root / "wheel-stable", env, root)
        a_record = audit_wheel(a)
        audit_wheel(b)
        sdist = sdist_build(alpha_tree, root / "sdist", env)
        clean_tree = root / "alpha-repeated"
        project_copy(alpha, clean_tree)
        second_sdist = sdist_build(clean_tree, root / "sdist-two", env)
        sdist_payload_equal = sdist_contents(sdist) == sdist_contents(second_sdist)
        assert sdist_payload_equal
        rebuilt = build(sdist, root / "wheel-sdist", env, root)
        rebuilt_record = audit_wheel(rebuilt)
        payload_equal = {k:v for k,v in a_record.items() if k.startswith("ai_coordinator/")} == {
            k:v for k,v in rebuilt_record.items() if k.startswith("ai_coordinator/")}
        assert payload_equal

        python = bootstrap_venv(root, env)
        cli = python.parent / "ai-coordinator"
        project = root / "projeto revisão"
        project.mkdir()
        lock = root / "locked.txt"
        local_wheels = sorted(wheelhouse.glob("*.whl"))
        assert len(local_wheels) == len(DEPS)
        def install(wheel, *flags):
            lock.write_text("".join(f"{path.as_uri()} --hash=sha256:{sha(path)}\n"
                                    for path in [wheel, *local_wheels]))
            return measure(lambda: run([python, "-m", "pip", "install", "--no-index",
                                        "--require-hashes", *flags, "-r", lock], env, root))
        _, stable_ms = install(b)
        assert run([cli, "--version"], env, root).stdout.strip().endswith("0.6.1")
        task = json.loads(run([cli, "new", "--project", project, "--goal", "verificação São João"], env, root).stdout)
        label = task["id"]
        _, upgrade_ms = install(a, "--upgrade")
        upgrades = run([python, "-m", "pip", "check"], env, root).stdout.strip()
        assert upgrades.startswith("No broken")
        record = json.loads(run([python, "-c", VERIFY_INSTALLED], env, root).stdout)
        code = "from ai_coordinator.api import Coordinator; import sys,json; c=Coordinator(); print(json.dumps(c.resume(sys.argv[1]))); c.close()"
        stored = json.loads(run([python, "-c", code, label], env, root).stdout)
        assert stored["task"]["id"] == label and stored["task"]["goal"] == task["goal"]
        assert run([python, "-c", "import importlib.util; assert importlib.util.find_spec('mcp') is None"],
                   env, root).returncode == 0
        no_mcp = run([python.parent / "ai-coordinator-mcp"], env, root, ok=False)
        assert no_mcp.returncode == 2
        rejected_extra = run([python, "-m", "pip", "install", "--no-index", "--find-links", wheelhouse,
                              f"{a}[mcp]"], env, root, ok=False)
        assert rejected_extra.returncode and "mcp" in rejected_extra.stderr
        before = run([cli, "--version"], env, root).stdout
        assert before.strip().endswith("0.7.0a2")
        # Tests also assert persistent state after downgrade, uninstall and reinstall.
        _, downgrade_ms = install(b)
        restored = json.loads(run([cli, "resume", "--task", label], env, root).stdout)
        assert restored["task"]["id"] == label and restored["task"]["revision"] == task["revision"]
        run([python, "-m", "pip", "uninstall", "-y", "ai-coordinator"], env, root)
        assert not cli.exists() and (root / "state" / "coordination.sqlite").is_file()
        _, reinstall_ms = install(rebuilt)
        assert json.loads(run([python, "-c", code, label], env, root).stdout)["task"]["id"] == label
        starts = [measure(lambda: run([cli, "--version"], env, root))[1] for _ in range(9)]

        contender = root / "candidate"
        project_copy(alpha, contender)
        payload = contender / "src" / "ai_coordinator" / "COORDINATOR.example.md"
        with payload.open("a") as handle:
            handle.write("\n<!-- MODULARITAS synthetic identity marker -->\n")
        equal_version = build(contender, root / "wheel-contender", env, root)
        assert equal_version.name == a.name and sha(equal_version) != sha(a)
        contender_record = audit_wheel(equal_version)
        different_paths = sorted(k for k in a_record.keys() | contender_record.keys()
                                 if a_record.get(k) != contender_record.get(k))
        assert different_paths == ["ai_coordinator/COORDINATOR.example.md"]

        corrupt = root / "corrupt"
        corrupt.mkdir()
        copied = corrupt / a.name
        copied.write_bytes(a.read_bytes() + b"synthetic lab bytes")
        lock.write_text(f"{copied.as_uri()} --hash=sha256:{sha(a)}\n")
        bad = run([python, "-m", "pip", "install", "--no-index", "--no-deps", "--force-reinstall",
                   "--require-hashes", "-r", lock], env, root, ok=False)
        assert bad.returncode and "HASHES" in bad.stderr
        assert run([cli, "--version"], env, root).stdout == before
        final = json.loads(run([python, "-c", VERIFY_INSTALLED], env, root).stdout)
        assert final == record
        read_identity = ("from importlib.metadata import distribution as d; import hashlib; "
                         "p=d('ai-coordinator').locate_file('ai_coordinator/COORDINATOR.example.md'); "
                         "print(hashlib.sha256(p.read_bytes()).hexdigest())")
        installed_before = run([python, "-c", read_identity], env, root).stdout.strip()
        install(equal_version, "--force-reinstall")
        assert run([cli, "--version"], env, root).stdout == before
        installed_after = run([python, "-c", read_identity], env, root).stdout.strip()
        assert installed_before != installed_after
        install(a, "--force-reinstall")
        repaired = run([python, "-c", read_identity], env, root).stdout.strip()
        assert repaired == installed_before
        return {
            "python":sys.version.split()[0], "dependencies_origin":"supplied" if dependency_wheelhouse else "local_record_reconstruction",
            "dependency_entries":dependency_entries, "installed_record":record, "pip_check":upgrades,
            "alpha_wheel_bytes":a.stat().st_size, "alpha_wheel_sha256":sha(a), "wheel_entries":len(a_record),
            "sdist_bytes":sdist.stat().st_size, "sdist_sha256":sha(sdist),
            "sdist_repeated_sha256":sha(second_sdist), "sdist_payload_equal":sdist_payload_equal,
            "sdist_wheel_payload_equal":payload_equal,
            "sdist_wheel_sha256":sha(rebuilt), "sdist_wheel_byte_equal":a.read_bytes()==rebuilt.read_bytes(),
            "contender_wheel_sha256":sha(equal_version), "same_version_changed_files":different_paths,
            "installed_payload_hashes":{"original":installed_before,"different_build":installed_after,"restored":repaired},
            "hash_locked_installs":True,
            "exits":{"mcp_absent":no_mcp.returncode,"mcp_extra_unresolved":rejected_extra.returncode,
                     "corrupt_rejected":bad.returncode},
            "state_preserved":["upgrade","downgrade","uninstall","reinstall","corrupt_rejected"],
            "elapsed_ms":{"stable_install":stable_ms,"upgrade":upgrade_ms,"downgrade":downgrade_ms,
                          "reinstall":reinstall_ms,"cli_startup":starts},
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("alpha", type=Path)
    parser.add_argument("stable", type=Path)
    parser.add_argument("--dependency-wheelhouse", type=Path)
    args = parser.parse_args()
    print(json.dumps(execute(args.alpha.resolve(), args.stable.resolve(), args.dependency_wheelhouse), indent=2))
