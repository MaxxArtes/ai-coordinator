"""Memory audit with distinct producer, consumer, publication and control sessions."""
import json
from pathlib import Path
import random
import sqlite3
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from experiments.cp3_memory import fingerprint, truth


CHANGES = ("stable", "revised", "revoked_grant", "withdrawn_proof", "incomplete",
           "conflict", "revised_and_revoked", "never_granted")
POLICIES = ("recompute", "revalidate")


def calculate(key, revision, effort):
    return truth(key + revision * 3, effort)


def prepare(path, seed, effort):
    cases = list(CHANGES) * 32
    random.Random(seed).shuffle(cases)
    with sqlite3.connect(path) as producer:
        producer.executescript("""
            CREATE TABLE source (id INTEGER PRIMARY KEY, revision INTEGER NOT NULL);
            CREATE TABLE permission (id INTEGER, principal TEXT, PRIMARY KEY(id, principal));
            CREATE TABLE proof (digest TEXT PRIMARY KEY);
            CREATE TABLE memory (id INTEGER, revision INTEGER, content INTEGER, digest TEXT);
            CREATE INDEX memory_ref ON memory(id, revision);
            CREATE TABLE publication (policy TEXT, id INTEGER, revision INTEGER, content INTEGER,
                                      PRIMARY KEY(policy, id));
        """)
        for key, change in enumerate(cases):
            content = calculate(key, 1, effort)
            digest = fingerprint("lab", key, 1, content)
            producer.execute("INSERT INTO source VALUES (?,1)", (key,))
            producer.execute("INSERT INTO permission VALUES (?, 'producer')", (key,))
            if change != "never_granted":
                producer.execute("INSERT INTO permission VALUES (?, 'consumer')", (key,))
            producer.execute("INSERT INTO proof VALUES (?)", (digest,))
            producer.execute("INSERT INTO memory VALUES (?,1,?,?)",
                             (key, content, None if change == "incomplete" else digest))
            if change == "conflict":
                producer.execute("INSERT INTO memory VALUES (?,1,?,?)", (key, content + 1, digest))
    return cases


def observe(path):
    """Independent consumer session reads candidate memory before any control changes."""
    with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) as reader:
        candidates = {}
        for key, revision, content, digest in reader.execute(
                "SELECT id, revision, content, digest FROM memory ORDER BY rowid"):
            candidates.setdefault(key, []).append((revision, content, digest))
        return candidates


def update(path, cases, effort):
    with sqlite3.connect(path) as control:
        for key, change in enumerate(cases):
            if change in ("revised", "revised_and_revoked"):
                control.execute("UPDATE source SET revision=2 WHERE id=?", (key,))
            if change in ("revoked_grant", "revised_and_revoked"):
                control.execute("DELETE FROM permission WHERE id=? AND principal='consumer'", (key,))
            if change == "withdrawn_proof":
                value = calculate(key, 1, effort)
                control.execute("DELETE FROM proof WHERE digest=?", (fingerprint("lab", key, 1, value),))


def publish(path, policy, candidates, effort):
    started = perf_counter_ns()
    reused = recalculated = denied = 0
    with sqlite3.connect(path, isolation_level=None) as db:
        for key, entries in candidates.items():
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("""
                SELECT revision FROM source JOIN permission USING(id)
                WHERE id=? AND principal='consumer'
            """, (key,)).fetchone()
            if row is None:
                db.rollback()
                denied += 1
                continue
            revision = row[0]
            eligible = set()
            if policy == "revalidate":
                for entry_revision, value, digest in entries:
                    if revision == entry_revision and digest == fingerprint("lab", key, revision, value):
                        if db.execute("SELECT 1 FROM proof WHERE digest=?", (digest,)).fetchone():
                            eligible.add(value)
            if len(eligible) == 1:
                content = eligible.pop()
                reused += 1
            else:
                content = calculate(key, revision, effort)
                recalculated += 1
            db.execute("INSERT INTO publication VALUES (?,?,?,?)", (policy, key, revision, content))
            db.commit()
    return dict(reused=reused, recalculated=recalculated, denied=denied,
                elapsed_ns=perf_counter_ns() - started)


def audit(path, policy, cases, candidates, effort):
    with sqlite3.connect(path) as db:
        actual = {key: (revision, value) for key, revision, value in db.execute(
            "SELECT id, revision, content FROM publication WHERE policy=?", (policy,))}
    unauthorized_cache = stale_or_wrong_cache = 0
    for key, change in enumerate(cases):
        granted = change not in ("revoked_grant", "revised_and_revoked", "never_granted")
        if not granted:
            assert key not in actual
            unauthorized_cache += 1
            continue
        revision = 2 if change == "revised" else 1
        expected = (revision, calculate(key, revision, effort))
        assert actual[key] == expected
        stale_or_wrong_cache += candidates[key][-1][:2] != expected
    return dict(delivered=len(actual), unauthorized_cache=unauthorized_cache,
                stale_or_wrong_cache=stale_or_wrong_cache)


def run():
    rows = []
    with TemporaryDirectory() as scratch:
        for seed in range(48300, 48308):
            for effort in (32, 4800):
                path = Path(scratch) / f"{seed}-{effort}.sqlite"
                cases = prepare(path, seed, effort)
                candidates = observe(path)
                update(path, cases, effort)
                order = POLICIES if seed % 2 == 0 else POLICIES[::-1]
                for policy in order:
                    measurements = publish(path, policy, candidates, effort)
                    audit_report = audit(path, policy, cases, candidates, effort)
                    rows.append(dict(seed=seed, effort=effort, policy=policy,
                                     **measurements, **audit_report))
    return rows


if __name__ == "__main__":
    target = Path("data/cp5/memory_receipts.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(run(), indent=2) + "\n")
