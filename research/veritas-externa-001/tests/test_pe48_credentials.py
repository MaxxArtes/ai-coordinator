"""P-E48: credenciais do supervisor nunca ficam vazias ou pela metade, e estados inválidos são recusados com
instrução de reparo. Rodar com PYTHONPATH=<arvore>/src."""
import errno, os, stat
from pathlib import Path
import pytest
import ai_coordinator.storage as storage
from ai_coordinator.storage import Store

PATCHED = hasattr(storage, "CredentialStateError")
ERR = getattr(storage, "CredentialStateError", Exception)


def auth(root):
    return Path(root) / "auth"


def prepare(root, **files):
    a = auth(root); a.mkdir(parents=True)
    for name, data in files.items():
        p = a / name.replace("_", "."); p.write_bytes(data); os.chmod(p, 0o600)


def test_fresh_open_creates_full_private_pair(tmp_path):
    st = Store(tmp_path / "r")
    a = auth(tmp_path / "r")
    assert len((a / "supervisor.secret").read_bytes()) == 32
    assert len((a / "supervisor.key").read_text().strip()) == 64
    for n in ("supervisor.secret", "supervisor.key"):
        assert stat.S_IMODE((a / n).stat().st_mode) == 0o600
    assert not list(a.glob(".supervisor.*"))
    assert Store(tmp_path / "r").supervisor_secret == st.supervisor_secret


@pytest.mark.parametrize("files,detail", [
    ({"supervisor_secret": b""}, "supervisor.key nao existe"),
    ({"supervisor_secret": b"s" * 32}, "supervisor.key nao existe"),
    ({"supervisor_secret": b"s" * 32, "supervisor_key": b""}, "supervisor.key esta vazio"),
    ({"supervisor_secret": b"", "supervisor_key": b"ab" * 32}, "supervisor.secret tem 0 bytes"),
    ({"supervisor_secret": b"s" * 16, "supervisor_key": b"ab" * 32}, "supervisor.secret tem 16 bytes"),
    ({"supervisor_key": b"ab" * 32}, "supervisor.secret nao existe"),
])
def test_invalid_states_refused_with_repair_hint(tmp_path, files, detail):
    prepare(tmp_path / "r", **files)
    with pytest.raises(ERR) as e:
        Store(tmp_path / "r")
    assert PATCHED, "sem P-E48 o erro nao explica o estado: " + repr(e.value)
    assert detail in str(e.value) and "apague supervisor.secret e supervisor.key" in str(e.value)


@pytest.mark.parametrize("fail_on", [1, 2])
def test_disk_full_while_creating_leaves_nothing_published(tmp_path, monkeypatch, fail_on):
    real_write = os.write
    calls = {"n": 0}
    def flaky_write(fd, data):
        if Path(os.readlink(f"/proc/self/fd/{fd}")).name.startswith(".supervisor."):
            calls["n"] += 1
            if calls["n"] == fail_on:
                raise OSError(errno.ENOSPC, "No space left on device")
        return real_write(fd, data)
    if not Path("/proc/self/fd").is_dir():
        pytest.skip("precisa de /proc")
    monkeypatch.setattr(storage.os, "write", flaky_write)
    with pytest.raises(OSError) as e:
        Store(tmp_path / "r")
    assert e.value.errno == errno.ENOSPC, "o erro original deve chegar a quem chamou, nao EBADF"
    a = auth(tmp_path / "r")
    assert not (a / "supervisor.secret").exists() and not (a / "supervisor.key").exists()
    assert not list(a.glob(".supervisor.*"))
    monkeypatch.setattr(storage.os, "write", real_write)
    st = Store(tmp_path / "r")  # depois de liberar espaco, abre normalmente
    assert len(st.supervisor_secret) == 32


def test_leftover_temp_files_are_removed(tmp_path):
    Store(tmp_path / "r")
    junk = auth(tmp_path / "r") / ".supervisor.secret.deadbeef.tmp"
    junk.write_bytes(b"x")
    Store(tmp_path / "r")
    assert not junk.exists()


def test_symlinked_credential_still_rejected(tmp_path):
    a = auth(tmp_path / "r"); a.mkdir(parents=True)
    target = tmp_path / "outro"; target.write_bytes(b"s" * 32)
    (a / "supervisor.secret").symlink_to(target)
    (a / "supervisor.key").write_text("ab" * 32)
    with pytest.raises(PermissionError):
        Store(tmp_path / "r")


def test_create_never_overwrites_existing_file(tmp_path):
    if not PATCHED:
        pytest.skip("so P-E48 publica por temporario")
    p = tmp_path / "supervisor.secret"; p.write_bytes(b"original")
    with pytest.raises(FileExistsError):
        storage._secure_create_secret_file(p, b"novo" * 8)
    assert p.read_bytes() == b"original"
    assert not list(tmp_path.glob(".supervisor.*"))


def test_create_never_overwrites_even_if_file_appears_after_check(tmp_path, monkeypatch):
    """Outro processo cria o arquivo entre a conferencia e a publicacao: o original fica intacto."""
    if not PATCHED:
        pytest.skip("so P-E48 publica por temporario")
    p = tmp_path / "supervisor.secret"; p.write_bytes(b"original")
    monkeypatch.setattr(storage.os.path, "lexists", lambda path: False)
    with pytest.raises(FileExistsError):
        storage._secure_create_secret_file(p, b"novo" * 8)
    assert p.read_bytes() == b"original"
    assert not list(tmp_path.glob(".supervisor.*"))
