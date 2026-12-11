"""Offline, fixed fixture CLI smoke and compaction metrics."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys
import tempfile

from prototypes.compact_cli import capture, compact


def run(pytest_python):
    rows = []
    with tempfile.TemporaryDirectory() as directory:
        workspace = Path(directory)
        (workspace / "test_fixture.py").write_text("def test_fixture():\n    assert 2 + 2 == 4\n")
        (workspace / "package.json").write_text(json.dumps({
            "name": "lab-cli", "version": "1.0.0", "scripts": {"fixture": "node -e \"console.log('fixture')\""}
        }))
        commands = {
            "pytest": [pytest_python, "-m", "pytest", "-q", "test_fixture.py"],
            "pip": [sys.executable, "-m", "pip", "--version"],
            "npm": [shutil.which("npm"), "run", "fixture"],
            "cargo": [shutil.which("cargo"), "--version"],
            "git": [shutil.which("git"), "--version"],
            "bash": [shutil.which("bash"), "--noprofile", "--norc", "-c", "printf 'fixture\\n'"],
            "powershell": [shutil.which("pwsh"), "-NoProfile", "-NonInteractive", "-Command",
                           "Write-Output fixture"],
            "fixture_progress": [sys.executable, "-I", "-c",
                                  "print('progress\\n'*100 + '100 passed')"],
        }
        for family, command in commands.items():
            if command[0] is None:
                rows.append({"family": family, "status": "unavailable"})
                continue

            originals = {}
            def retain(data):
                digest = sha256(data).hexdigest()
                originals[digest] = data
                return digest

            result = capture(command, workspace)
            summary = compact(result, retain)
            streams = {}
            for name, stream in summary["streams"].items():
                assert originals[stream["log_id"]] == getattr(result, name)
                streams[name] = {"raw_bytes": stream["raw_bytes"], "raw_lines": stream["raw_lines"],
                                 "preview_bytes": len(stream["preview"].encode()),
                                 "preview_lines": len(stream["preview"].splitlines())}
            if family == "pytest":
                assert "1 passed" in summary["streams"]["stdout"]["preview"]
            rows.append({"family": family, "status": "executed", "exit_code": summary["exit_code"],
                         "elapsed_ns": result.elapsed_ns, "streams": streams,
                         "token_count": None, "lossless_store_check": True})
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--pytest-python", default=sys.executable)
    args = parser.parse_args()
    print(json.dumps(run(args.pytest_python), indent=2))
