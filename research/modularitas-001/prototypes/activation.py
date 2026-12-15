"""Disposable POSIX activation fixture, staging only and no database migration."""
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile


@dataclass(frozen=True)
class ApprovedBuild:
    version: str
    artifact_sha256: str
    schemas: tuple[int, ...]
    contract: int


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def activate(root, name, approved, schema, contract, *, boundary=None):
    manifest = approved[name]
    if schema not in manifest.schemas or contract != manifest.contract:
        raise ValueError("Deployment contract incompatible")
    artifact = root / f"{name}.payload"
    if digest(artifact) != manifest.artifact_sha256:
        raise ValueError("Artifact identity mismatch")
    state = json.dumps(dict(name=name, **manifest.__dict__), sort_keys=True) + "\n"
    destination = root / "active.json"
    with NamedTemporaryFile(dir=root, mode="wt", encoding="utf-8", prefix="pending-", delete=False) as tmp:
        tmp.write(state)
        tmp.flush()
        os.fsync(tmp.fileno())
        staged = Path(tmp.name)
    try:
        if boundary == "before_exchange":
            os._exit(33)
        os.replace(staged, destination)
        if boundary == "after_exchange":
            os._exit(34)
        fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    finally:
        staged.unlink(missing_ok=True)
