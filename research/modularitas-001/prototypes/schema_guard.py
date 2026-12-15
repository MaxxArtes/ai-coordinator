"""Fail-closed schema epoch guard (laboratory prototype).

The Core today leaves PRAGMA user_version at 0 and an older binary opens a newer database
without complaint (M11). This guard runs BEFORE any Core import or Store.__init__:
it opens the file read-only, checks a fixed application_id and the schema epoch stored in
user_version, and refuses when the epoch is newer than the binary supports.
    python -m prototypes.schema_guard <data-root> <supported-epoch> [-- core args...]
"""
import sqlite3
import sys
from pathlib import Path

APPLICATION_ID = 0x41494330  # "AIC0"


class SchemaRefused(RuntimeError):
    pass


def inspect(root):
    db = Path(root) / "coordination.sqlite"
    if not db.exists():
        return dict(exists=False, application_id=None, epoch=None)
    con = sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        return dict(exists=True, application_id=con.execute("PRAGMA application_id").fetchone()[0],
                    epoch=con.execute("PRAGMA user_version").fetchone()[0])
    finally:
        con.close()


def enforce(root, supported):
    info = inspect(root)
    if not info["exists"]:
        return info
    if info["application_id"] not in (0, APPLICATION_ID):
        raise SchemaRefused(f"banco de outro aplicativo (application_id={info['application_id']:#x})")
    if info["epoch"] > supported:
        raise SchemaRefused(f"schema epoch {info['epoch']} é mais novo que o suportado ({supported}); "
                            "atualize o binário ou restaure o backup")
    return info


def stamp(root, epoch):
    """Called by the migrating binary inside its own migration transaction."""
    con = sqlite3.connect(Path(root) / "coordination.sqlite")
    try:
        con.execute(f"PRAGMA application_id={APPLICATION_ID}")
        con.execute(f"PRAGMA user_version={int(epoch)}")
        con.commit()
    finally:
        con.close()


if __name__ == "__main__":
    root, supported = sys.argv[1], int(sys.argv[2])
    try:
        enforce(root, supported)
    except SchemaRefused as err:
        print(f"RECUSADO: {err}", file=sys.stderr)
        sys.exit(3)
    rest = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if rest:
        sys.argv = ["ai-coordinator", *rest]
        from ai_coordinator.cli import main
        sys.exit(main())
