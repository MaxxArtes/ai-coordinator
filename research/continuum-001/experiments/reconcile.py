"""Read-only reconciliation of ambiguous acknowledgements in the local fixture."""
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import sqlite3


def read_row(database, query, params):
    uri = Path(database).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=.3)) as connection:
        return connection.execute(query, params).fetchone()


def inspect(outbox, sink, scope, key):
    """Return evidence, never redispatch. Absence is inconclusive while effects may be in flight."""
    try:
        intent = read_row(outbox, "SELECT epoch,body,state FROM pending WHERE scope=? AND id=?", (scope,key))
        if intent is None:
            return "unknown", "intent_missing"
        receipt = read_row(sink, "SELECT epoch,digest FROM effects WHERE scope=? AND id=?", (scope,key))
    except sqlite3.Error:
        return "unknown", "unreadable"
    if receipt is None:
        return "unknown", "receipt_missing"
    epoch, body, _ = intent
    if receipt != (epoch, sha256(body.encode()).hexdigest()):
        return "fail", "receipt_conflict"
    return "pass", "receipt_confirmed"
