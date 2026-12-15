"""Read-only task.get that reuses the Core's own query code (Store.task / Store.runs).

Laboratory prototype for the 'query' half of the query/reconciliation split. It never runs
Store.__init__ (which migrates schema, creates auth secrets and switches WAL); it opens the
database with SQLite mode=ro and binds only what the query methods read. Usage:
    python -m prototypes.readonly_query <data-root> <task-id>
"""
import json
import sqlite3
import sys
import threading
from pathlib import Path


def open_readonly(root):
    from ai_coordinator.storage import Store
    from ai_coordinator.mission import MissionControl
    store = Store.__new__(Store)
    store.root = Path(root)
    store._lock = threading.RLock()
    uri = (Path(root) / "coordination.sqlite").resolve().as_uri() + "?mode=ro"
    store.db = sqlite3.connect(uri, uri=True, timeout=1.0, check_same_thread=False)
    store.db.row_factory = sqlite3.Row
    store.db.execute("PRAGMA query_only=1")
    store.mission_control = MissionControl(store)
    return store


def task_get(root, task_id):
    store = open_readonly(root)
    try:
        return {"task": store.task(task_id), "recent_runs": store.runs(task_id)}
    finally:
        store.db.close()


if __name__ == "__main__":
    print(json.dumps(task_get(sys.argv[1], sys.argv[2]), ensure_ascii=False, sort_keys=True))
