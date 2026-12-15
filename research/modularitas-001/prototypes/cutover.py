"""Laboratory cutover for real installed releases (POSIX only, not a product installer).

Layout under ROOT: releases/<id>/site (pip --target), releases/<id>/release.json, current -> releases/<id>.
Gates, in order: artifact hash lock, staged RECORD verification, schema compatibility against the
live database, smoke test from staging, then an atomic symlink replace under an exclusive flock.
KILL_AT=<step> makes the process SIGKILL itself at that step to simulate interruption."""
from base64 import urlsafe_b64encode
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import signal
import sqlite3
import subprocess
import sys

STEPS = ("locked", "staged", "verified", "schema_ok", "smoke_ok", "symlink_ready", "swapped")


def checkpoint(step):
    if os.environ.get("KILL_AT") == step:
        os.kill(os.getpid(), signal.SIGKILL)


def schema_signature(db):
    if not db.exists():
        return None
    with sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True) as con:
        rows = con.execute("SELECT type,name,sql FROM sqlite_schema WHERE sql IS NOT NULL AND name NOT LIKE "
                           "'sqlite_%' ORDER BY type,name").fetchall()
    return sha256(json.dumps(rows, separators=(",", ":")).encode()).hexdigest()


def verify_record(site):
    checked = 0
    for record in site.glob("*.dist-info/RECORD"):
        for line in record.read_text(encoding="utf-8").splitlines():
            name, digest, size = line.rsplit(",", 2)
            if not digest:
                continue
            if ".." in Path(name).parts:
                # pip --target records console scripts outside the target; they are not used here.
                continue
            data = (site / name).read_bytes()
            calc = "sha256=" + urlsafe_b64encode(sha256(data).digest()).decode().rstrip("=")
            if calc != digest or len(data) != int(size):
                raise SystemExit(f"RECORD mismatch {name}")
            checked += 1
    if not checked:
        raise SystemExit("RECORD missing")
    return checked


def collect_leftovers(root):
    """Remove debris of interrupted activations. Call only while holding the activation lock.

    Only private names are touched: releases/.stage-* directories and .current-* links. A finished
    release directory and the live 'current' link are never removed."""
    removed = []
    for stage in sorted((root / "releases").glob(".stage-*")) if (root / "releases").exists() else []:
        shutil.rmtree(stage)
        removed.append(str(stage.relative_to(root)))
    for link in sorted(root.glob(".current-*")):
        if link.is_symlink():
            link.unlink()
            removed.append(link.name)
    return removed


def activate(root, python, wheel, expected_sha, release_id, schemas, database):
    root.mkdir(parents=True, exist_ok=True)
    with open(root / ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        checkpoint("locked")
        if os.environ.get("CUTOVER_GC") == "1":
            collect_leftovers(root)
        if sha256(wheel.read_bytes()).hexdigest() != expected_sha:
            raise SystemExit("artifact hash mismatch")
        stage = root / "releases" / f".stage-{release_id}-{os.getpid()}"
        final = root / "releases" / release_id
        if not final.exists():
            subprocess.run([python, "-m", "pip", "install", "--no-index", "--no-deps", "--target",
                            stage / "site", wheel], check=True, capture_output=True)
            checkpoint("staged")
            count = verify_record(stage / "site")
            checkpoint("verified")
            (stage / "release.json").write_text(json.dumps(dict(id=release_id, wheel_sha256=expected_sha,
                                                                schemas=schemas, record_files=count)))
            os.replace(stage, final)
        else:
            verify_record(final / "site")
        live = schema_signature(database)
        if live is not None and live not in schemas:
            raise SystemExit("schema incompatible with release")
        checkpoint("schema_ok")
        smoke = subprocess.run([python, "-I", "-c", "import sys;sys.path.insert(0,sys.argv[1]);"
                                "import ai_coordinator;print(ai_coordinator.__version__)", final / "site"],
                               capture_output=True, text=True)
        if smoke.returncode:
            raise SystemExit("smoke failed")
        checkpoint("smoke_ok")
        tmp = root / f".current-{os.getpid()}"
        if tmp.is_symlink():
            tmp.unlink()
        os.symlink(Path("releases") / release_id, tmp)
        checkpoint("symlink_ready")
        os.replace(tmp, root / "current")
        checkpoint("swapped")
        return smoke.stdout.strip()


if __name__ == "__main__":
    args = json.loads(sys.argv[1])
    print(activate(Path(args["root"]), args["python"], Path(args["wheel"]), args["sha"], args["id"],
                   args["schemas"], Path(args["database"])))
