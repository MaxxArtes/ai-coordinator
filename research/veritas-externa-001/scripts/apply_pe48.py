"""Aplica P-E48 (credenciais do supervisor gravadas de forma atômica e validadas ao abrir) em storage.py.
Uso: apply_pe48.py caminho/para/storage.py"""
import sys
p = sys.argv[1]; s = open(p, encoding="utf-8").read()

OLD_FN = '''def _secure_create_secret_file(path: Path, data: bytes) -> None:
    """Create a private credential file atomically with 0600 permissions, strictly rejecting symlinks."""
    if path.is_symlink():
        raise PermissionError(f"Caminho de credencial '{path}' e um symlink; abortando gravacao")
    flags = os.O_CREAT | os.O_WRONLY | os.O_EXCL
    fd = os.open(str(path), flags, 0o600)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
    except Exception:
        os.close(fd)
        raise
'''
NEW_FN = '''SUPERVISOR_SECRET_MIN_BYTES = 32


class CredentialStateError(RuntimeError):
    """Credenciais do supervisor incompletas, vazias ou curtas: o Store recusa abrir em vez de seguir com elas."""


def _unlink_quiet(path: Path) -> None:
    try:
        os.unlink(path)
    except OSError:
        pass


def _fsync_dir(path: Path) -> None:
    try:
        dfd = os.open(str(path), os.O_RDONLY)
    except OSError:
        return  # Windows nao abre diretorios; o arquivo ja foi sincronizado
    try:
        os.fsync(dfd)
    except OSError:
        pass
    finally:
        os.close(dfd)


def _stage_secret_file(path: Path, data: bytes) -> Path:
    """Grava os bytes num temporario 0600 do mesmo diretorio e sincroniza; devolve o temporario."""
    if path.is_symlink():
        raise PermissionError(f"Caminho de credencial '{path}' e um symlink; abortando gravacao")
    if os.path.lexists(path):
        raise FileExistsError(17, "Arquivo de credencial ja existe", str(path))
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(8)}.tmp")
    flags = os.O_CREAT | os.O_WRONLY | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    fd = os.open(str(tmp), flags, 0o600)
    try:
        view = memoryview(bytes(data))
        while view:
            written = os.write(fd, view)
            view = view[written:]
        os.fsync(fd)
    except BaseException:
        os.close(fd)
        _unlink_quiet(tmp)
        raise
    os.close(fd)
    return tmp


def _publish_secret_file(tmp: Path, path: Path) -> None:
    """Publica o temporario no nome final sem nunca sobrescrever um arquivo existente."""
    try:
        try:
            os.link(tmp, path)
        except FileExistsError:
            raise
        except (OSError, NotImplementedError):
            # Sistema de arquivos sem hard link: publica por renomeacao, conferindo antes que o destino nao existe.
            if os.path.lexists(path):
                raise FileExistsError(17, "Arquivo de credencial ja existe", str(path))
            os.replace(tmp, path)
    finally:
        _unlink_quiet(tmp)
    _fsync_dir(path.parent)


def _secure_create_secret_file(path: Path, data: bytes) -> None:
    """Create a private credential file atomically with 0600 permissions, strictly rejecting symlinks.

    Uma queda ou disco cheio no meio nunca deixa o arquivo final vazio ou pela metade, e o erro original
    (por exemplo ENOSPC) chega a quem chamou.
    """
    _publish_secret_file(_stage_secret_file(path, data), path)


def _secure_create_credential_pair(secret_file: Path, secret: bytes, key_file: Path, key: bytes) -> None:
    """Prepara e sincroniza os dois arquivos antes de publicar qualquer um: falta de espaco nao deixa par pela metade."""
    staged = []
    try:
        staged.append((_stage_secret_file(secret_file, secret), secret_file))
        staged.append((_stage_secret_file(key_file, key), key_file))
    except BaseException:
        for tmp, _ in staged:
            _unlink_quiet(tmp)
        raise
    for tmp, final in staged:
        _publish_secret_file(tmp, final)


def _credential_state_error(auth_dir: Path, detail: str) -> CredentialStateError:
    return CredentialStateError(
        f"Credenciais do supervisor invalidas em '{auth_dir}': {detail}. "
        "Se esta instalacao nunca chegou a abrir ate o fim (primeira execucao interrompida por queda ou disco cheio), "
        "apague supervisor.secret e supervisor.key e abra de novo. Se ja estava em uso, restaure os dois arquivos do "
        "backup: gerar outros invalida tokens e assinaturas ja emitidos."
    )
'''
assert s.count(OLD_FN) == 1, "funcao nao encontrada"
s = s.replace(OLD_FN, NEW_FN)

OLD_LOAD = '''        if secret_file.is_file() and key_file.is_file():
            if secret_file.is_symlink() or key_file.is_symlink():
                raise PermissionError("Arquivo de credencial e um symlink; abortando")
            self.supervisor_secret = secret_file.read_bytes()
            canonical_key = key_file.read_text(encoding="utf-8").strip()
'''
NEW_LOAD = '''        if secret_file.is_symlink() or key_file.is_symlink():
            raise PermissionError("Arquivo de credencial e um symlink; abortando")
        for leftover in auth_dir.glob(".supervisor.*.tmp"):
            _unlink_quiet(leftover)  # sobra de uma criacao interrompida; nunca foi publicada
        secret_exists, key_exists = os.path.lexists(secret_file), os.path.lexists(key_file)
        if secret_exists != key_exists:
            missing = "supervisor.key" if secret_exists else "supervisor.secret"
            raise _credential_state_error(auth_dir, f"{missing} nao existe, mas o outro arquivo existe")
        if secret_exists and key_exists:
            if not (secret_file.is_file() and key_file.is_file()):
                raise _credential_state_error(auth_dir, "um dos caminhos nao e arquivo comum")
            self.supervisor_secret = secret_file.read_bytes()
            canonical_key = key_file.read_text(encoding="utf-8").strip()
            if len(self.supervisor_secret) < SUPERVISOR_SECRET_MIN_BYTES:
                raise _credential_state_error(
                    auth_dir,
                    f"supervisor.secret tem {len(self.supervisor_secret)} bytes (minimo {SUPERVISOR_SECRET_MIN_BYTES})",
                )
            if not canonical_key:
                raise _credential_state_error(auth_dir, "supervisor.key esta vazio")
'''
assert s.count(OLD_LOAD) == 1, "bloco de carga nao encontrado"
s = s.replace(OLD_LOAD, NEW_LOAD)

OLD_CREATE = '''            _secure_create_secret_file(secret_file, self.supervisor_secret)
            _secure_create_secret_file(key_file, self.supervisor_key.encode("utf-8"))
'''
NEW_CREATE = '''            _secure_create_credential_pair(
                secret_file, self.supervisor_secret, key_file, self.supervisor_key.encode("utf-8")
            )
'''
assert s.count(OLD_CREATE) == 1, "criacao nao encontrada"
s = s.replace(OLD_CREATE, NEW_CREATE)
open(p, "w", encoding="utf-8").write(s)
print("P-E48 aplicado em", p)
