"""Inspect the installed Codex CLI and its generated App Server schema offline."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


def probe():
    binary = shutil.which("codex")
    if not binary:
        return {"status": "unavailable"}
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        schema = directory / "schema"
        schema.mkdir()
        (directory / "codex").mkdir()
        env = {"PATH": os.environ["PATH"], "HOME": str(directory),
               "CODEX_HOME": str(directory / "codex"), "LANG": "C.UTF-8"}
        version = subprocess.check_output([binary, "--version"], env=env, cwd=directory,
                                          timeout=20, text=True).strip()
        subprocess.run([binary, "app-server", "generate-json-schema", "--out", str(schema)],
                       env=env, cwd=directory, timeout=30, check=True, capture_output=True)
        files = sorted(schema.rglob("*.json"))
        evidence = {}
        for path in files:
            name = path.stem
            if any(word in name for word in ("Initialize", "Approval", "Interrupt", "ThreadStart")):
                evidence[path.relative_to(schema).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
        return {"version": version, "status": "schema_generated", "schema_files": len(files),
                "relevant_schemas": evidence, "live_session": False, "provider_called": False}


if __name__ == "__main__":
    print(json.dumps(probe(), indent=2))
