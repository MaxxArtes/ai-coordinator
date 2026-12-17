"""P-D57: banco de coordenacao danificado gera um erro so (StoreIntegrityError) na abertura ou na leitura da tarefa."""
import random
import sqlite3
from pathlib import Path

import pytest

from ai_coordinator.storage import Store, StoreIntegrityError, _db_check_mode, _looks_damaged


def _make(root: Path, n: int = 40):
    proj = root.parent / "proj"
    proj.mkdir(parents=True, exist_ok=True)
    st = Store(root)
    ids = []
    for i in range(n):
        t = st.new(str(proj), "objetivo %d " % i + "z" * 200)
        ids.append(t["id"])
        st.checkpoint(t["id"], 1, {"summary": "feito %d" % i, "pending": ["p" * 100] * 5})
    st.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    st.db.close()
    return ids


def test_fresh_store_opens_with_check(tmp_path):
    ids = _make(tmp_path / "root", 3)
    st = Store(tmp_path / "root")
    assert st.task(ids[0])["snapshot"]["summary"] == "feito 0"


def test_error_is_a_database_error_with_recovery_hint(tmp_path):
    err = StoreIntegrityError(tmp_path / "coordination.sqlite", "teste", task_id="t1")
    assert isinstance(err, sqlite3.DatabaseError)
    assert ".recover" in str(err) and "t1" in str(err) and "coordination.sqlite" in str(err)


@pytest.mark.parametrize("seed", range(1, 9))
def test_random_page_damage_is_refused_at_open(tmp_path, seed):
    root = tmp_path / "root"
    _make(root)
    db_path = root / "coordination.sqlite"
    data = bytearray(db_path.read_bytes())
    pages = len(data) // 4096
    rng = random.Random(seed * 7)
    for pg in rng.sample(range(1, pages), 8):
        data[pg * 4096:(pg + 1) * 4096] = rng.randbytes(4096)
    db_path.write_bytes(bytes(data))
    with pytest.raises(StoreIntegrityError):
        Store(root)


def _flip_inside_snapshot(root: Path, marker: bytes):
    db_path = root / "coordination.sqlite"
    data = bytearray(db_path.read_bytes())
    pos = data.find(marker)
    assert pos > 0
    data[pos + 2] ^= 0xFF
    db_path.write_bytes(bytes(data))


def test_flipped_byte_in_one_snapshot_names_that_task(tmp_path):
    root = tmp_path / "root"
    ids = _make(root, 5)
    _flip_inside_snapshot(root, b'"feito 3"')
    st = Store(root)  # quick_check nao ve dano dentro de um texto
    with pytest.raises(StoreIntegrityError) as info:
        st.task(ids[3])
    assert info.value.task_id == ids[3]
    for i in (0, 1, 2, 4):
        assert st.task(ids[i])["snapshot"]["summary"] == "feito %d" % i


def test_invalid_json_snapshot_is_integrity_error(tmp_path):
    root = tmp_path / "root"
    ids = _make(root, 2)
    con = sqlite3.connect(root / "coordination.sqlite")
    con.execute("UPDATE tasks SET snapshot=? WHERE id=?", ("{nao e json", ids[1]))
    con.commit()
    con.close()
    st = Store(root)
    with pytest.raises(StoreIntegrityError):
        st.task(ids[1])
    assert st.task(ids[0])["snapshot"]["summary"] == "feito 0"


def test_missing_task_is_still_value_error(tmp_path):
    _make(tmp_path / "root", 1)
    st = Store(tmp_path / "root")
    with pytest.raises(ValueError, match="nao encontrada"):
        st.task("t-" + "0" * 12)


def test_check_mode_and_damage_classifier(monkeypatch):
    monkeypatch.delenv("AI_COORDINATOR_DB_CHECK", raising=False)
    assert _db_check_mode() == "quick"
    for value, expected in (("off", "off"), ("FULL", "full"), ("qualquer", "quick")):
        monkeypatch.setenv("AI_COORDINATOR_DB_CHECK", value)
        assert _db_check_mode() == expected
    assert _looks_damaged(sqlite3.DatabaseError("database disk image is malformed"))
    assert _looks_damaged(sqlite3.OperationalError("Could not decode to UTF-8 column 'snapshot'"))
    assert not _looks_damaged(sqlite3.OperationalError("database is locked"))
    assert not _looks_damaged(sqlite3.OperationalError("disk I/O error"))


def _damage_pages(root: Path, seed: int):
    db_path = root / "coordination.sqlite"
    data = bytearray(db_path.read_bytes())
    rng = random.Random(seed * 7)
    for pg in rng.sample(range(1, len(data) // 4096), 8):
        data[pg * 4096:(pg + 1) * 4096] = rng.randbytes(4096)
    db_path.write_bytes(bytes(data))


def test_check_off_lets_some_damaged_banks_open_and_quick_refuses_all(tmp_path, monkeypatch):
    base = tmp_path / "base"
    _make(base / "root")
    import shutil
    opened_off = refused_quick = 0
    for seed in range(1, 16):
        w = tmp_path / f"w{seed}"
        shutil.copytree(base, w)
        _damage_pages(w / "root", seed)
        monkeypatch.setenv("AI_COORDINATOR_DB_CHECK", "off")
        try:
            Store(w / "root").db.close()
            opened_off += 1
        except sqlite3.DatabaseError:
            pass
        monkeypatch.setenv("AI_COORDINATOR_DB_CHECK", "quick")
        with pytest.raises(StoreIntegrityError):
            Store(w / "root")
        refused_quick += 1
    assert refused_quick == 15
    assert opened_off >= 1  # sem a verificacao, parte dos bancos danificados abre (D57-1)
