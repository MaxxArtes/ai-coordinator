"""Build public wheel snapshots and verify offline dependency resolution."""
import argparse
from base64 import urlsafe_b64encode
import csv
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from experiments.cp3_product import build, call


def verify_record(path):
    with ZipFile(path) as wheel:
        record, = (name for name in wheel.namelist() if name.endswith(".dist-info/RECORD"))
        files = [item.filename for item in wheel.infolist() if not item.is_dir()]
        assert len(files) == len(set(files))
        seen = set()
        for name, digest, size in csv.reader(StringIO(wheel.read(record).decode("utf-8"))):
            assert name not in seen
            assert not PurePosixPath(name).is_absolute() and ".." not in PurePosixPath(name).parts
            seen.add(name)
            if name == record:
                assert not digest and not size
                continue
            data = wheel.read(name)
            expected = urlsafe_b64encode(sha256(data).digest()).decode("ascii").rstrip("=")
            assert digest == "sha256=" + expected and int(size) == len(data)
        assert seen == set(files)
        metadata, = (name for name in files if name.endswith(".dist-info/METADATA"))
        dependencies = [line.removeprefix("Requires-Dist: ")
                        for line in wheel.read(metadata).decode().splitlines()
                        if line.startswith("Requires-Dist: ")]
        return len(seen), dependencies


def test_package(source):
    with TemporaryDirectory() as root:
        temporary = Path(root)
        for folder in ("one", "two", "home"):
            (temporary / folder).mkdir()
        environment = {
            "PATH": os.environ["PATH"], "HOME": str(temporary / "home"),
            "PIP_CONFIG_FILE": os.devnull, "PIP_NO_INDEX": "1",
            "PIP_DISABLE_PIP_VERSION_CHECK": "1", "LANG": "C.UTF-8",
            "SOURCE_DATE_EPOCH": "1700000000", "PYTHONHASHSEED": "0",
        }
        wheels = []
        for name in ("one", "two"):
            isolated = temporary / name
            staging = isolated / "src"
            staging.mkdir()
            for item in ("pyproject.toml", "README.md", "LICENSE", "NOTICE"):
                shutil.copy(source / item, staging)
            shutil.copytree(source / "src", staging / "src",
                            ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"))
            wheels.append(build(staging, isolated / "dist", environment, isolated))
        counts, dependencies = verify_record(wheels[0])
        assert verify_record(wheels[1]) == (counts, dependencies)
        equal = wheels[0].read_bytes() == wheels[1].read_bytes()

        venv = temporary / "clean"
        call([sys.executable, "-m", "venv", str(venv)], environment, temporary)
        python = str(venv / "bin" / "python")
        failed = subprocess.run(
            [python, "-m", "pip", "install", "--no-index", str(wheels[0])],
            env=environment, cwd=temporary, text=True, capture_output=True, timeout=30,
        )
        installed = (venv / "bin" / "ai-coordinator").exists()
        modules = call([python, "-c", "import importlib.util; print(importlib.util.find_spec('ai_coordinator'))"],
                       environment, temporary).strip()
        assert failed.returncode != 0 and not installed and modules == "None"
        assert "cryptography" in failed.stderr
        return dict(product="0.7.0a2", source="89f3b4f5108ad03862566e50d536d1db8af4aadc",
                    wheel_equal=equal, wheel_record_entries=counts, dependencies=dependencies,
                    wheel_sha256=[sha256(wheel.read_bytes()).hexdigest() for wheel in wheels],
                    clean_venv=True, dependency_resolver_exit=failed.returncode,
                    cryptography_unavailable_without_wheelhouse=True,
                    partial_install=installed or modules != "None")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    print(json.dumps(test_package(args.source.resolve()), indent=2))
