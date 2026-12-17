"""P-D57.1: dano que aparece com o banco ja aberto vira StoreIntegrityError em qualquer leitura, nao so em Store.task."""
import sqlite3
from pathlib import Path

import pytest

from ai_coordinator import storage as S
from ai_coordinator.storage import Store, StoreIntegrityError


def _store_with_tasks(tmp_path, n=6):
    root = tmp_path / "root"; proj = tmp_path / "proj"; proj.mkdir()
    st = Store(root); ids = []
    for i in range(n):
        t = st.new(str(proj), f"objetivo {i} " + "g" * 300)
        ids.append(t["id"])
        st.checkpoint(t["id"], t["revision"], {"summary": "s" * 50})
    st.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    roots = {r["name"]: r["rootpage"] for r in st.db.execute("SELECT name, rootpage FROM sqlite_master WHERE rootpage>0")}
    roots["_runs_all"] = [r["rootpage"] for r in st.db.execute(
        "SELECT rootpage FROM sqlite_master WHERE tbl_name='runs' AND rootpage>0")]
    page = st.db.execute("PRAGMA page_size").fetchone()[0]
    st.db.close()
    return root, proj, ids, roots, page


def _smash(root, page_size, pageno):
    db = root / "coordination.sqlite"; data = bytearray(db.read_bytes())
    data[(pageno - 1) * page_size:pageno * page_size] = b"\xa5" * page_size
    db.write_bytes(bytes(data))


def test_execute_returns_guarded_cursor_and_rows(tmp_path):
    st = Store(tmp_path / "r")
    cur = st.db.execute("SELECT 1 AS a")
    assert isinstance(cur, S._GuardedCursor)
    assert dict(cur.fetchone()) == {"a": 1}
    assert [dict(r) for r in st.db.execute("SELECT 2 AS b UNION ALL SELECT 3")] == [{"b": 2}, {"b": 3}]
    assert isinstance(st.db.cursor(), S._GuardedCursor)


def test_non_damage_errors_pass_through_unchanged(tmp_path):
    st = Store(tmp_path / "r")
    with pytest.raises(sqlite3.OperationalError) as e:
        st.db.execute("SELEC 1")
    assert not isinstance(e.value, StoreIntegrityError)
    st.db.execute("CREATE TABLE u(x INTEGER UNIQUE)"); st.db.execute("INSERT INTO u VALUES (1)")
    with pytest.raises(sqlite3.IntegrityError):
        st.db.execute("INSERT INTO u VALUES (1)")


@pytest.mark.parametrize("exc,expected", [
    (sqlite3.DatabaseError("database disk image is malformed"), True),
    (sqlite3.DatabaseError("file is not a database"), True),
    (sqlite3.OperationalError("Could not decode to UTF-8 column 'goal'"), True),
    (UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid start byte"), True),
    (sqlite3.OperationalError("database is locked"), False),
    (sqlite3.OperationalError("database or disk is full"), False),
    (sqlite3.OperationalError("no such table: x"), False),
    (sqlite3.IntegrityError("UNIQUE constraint failed: u.x"), False),
    (sqlite3.IntegrityError("CHECK constraint failed: not_malformed"), False),
    (sqlite3.ProgrammingError("Cannot operate on a closed database."), False),
])
def test_classification(exc, expected):
    got = S._as_integrity_error(exc, "x.sqlite")
    assert (got is not None) == expected
    if expected:
        assert isinstance(got, StoreIntegrityError)


def test_damage_after_open_in_runs_table_is_integrity_error(tmp_path, monkeypatch):
    root, proj, ids, roots, page = _store_with_tasks(tmp_path)
    for pg in roots["_runs_all"]:
        _smash(root, page, pg)
    monkeypatch.setenv("AI_COORDINATOR_DB_CHECK", "off")
    st = Store(root)
    with pytest.raises(StoreIntegrityError):
        st.runs(ids[0])


def test_damage_after_open_in_tasks_table_hits_context_and_new(tmp_path, monkeypatch):
    root, proj, ids, roots, page = _store_with_tasks(tmp_path)
    _smash(root, page, roots["tasks"])
    monkeypatch.setenv("AI_COORDINATOR_DB_CHECK", "off")
    try:
        st = Store(root)
    except StoreIntegrityError:
        return  # a abertura ja recusou com o tipo certo
    for call in (lambda: st.context(str(proj)), lambda: st.task(ids[0])):
        with pytest.raises(StoreIntegrityError):
            call()


def test_task_keeps_task_id_on_converted_error(tmp_path, monkeypatch):
    root, proj, ids, roots, page = _store_with_tasks(tmp_path)
    _smash(root, page, roots["tasks"])
    monkeypatch.setenv("AI_COORDINATOR_DB_CHECK", "off")
    try:
        st = Store(root)
    except StoreIntegrityError:
        pytest.skip("abertura recusou antes")
    with pytest.raises(StoreIntegrityError) as e:
        st.task(ids[0])
    assert e.value.task_id == ids[0]
    assert "StoreIntegrityError" not in e.value.detail


def _last_leaf_of(root_dir, page_size, rootpage):
    data = (root_dir / "coordination.sqlite").read_bytes()
    off = (rootpage - 1) * page_size
    hdr = off + (100 if rootpage == 1 else 0)
    assert data[hdr] == 0x05, "a tabela precisa ter mais de uma folha para este teste"
    return int.from_bytes(data[hdr + 8:hdr + 12], "big")


@pytest.mark.parametrize("how", ["fetchall", "iter", "fetchmany"])
def test_damage_found_while_fetching_later_rows(tmp_path, monkeypatch, how):
    root, proj, ids, roots, page = _store_with_tasks(tmp_path, n=60)
    _smash(root, page, _last_leaf_of(root, page, roots["tasks"]))
    monkeypatch.setenv("AI_COORDINATOR_DB_CHECK", "off")
    try:
        st = Store(root)
    except StoreIntegrityError:
        pytest.skip("abertura recusou antes")
    cur = st.db.execute("SELECT goal FROM tasks")  # goal obriga a ler a tabela, nao o indice
    assert cur.fetchone() is not None  # as primeiras linhas vem de folhas boas
    with pytest.raises(StoreIntegrityError):
        if how == "fetchall":
            cur.fetchall()
        elif how == "iter":
            for _ in cur:
                pass
        else:
            while cur.fetchmany(5):
                pass
