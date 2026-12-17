"""Aplica P-L83 (D83-1) em resource_ledger.py: a compensacao de arquivo nao segue link simbolico plantado depois do registro."""
import sys
p = sys.argv[1]
s = open(p).read()

def R(a, b):
    global s
    assert s.count(a) == 1, (a[:60], s.count(a))
    s = s.replace(a, b)

R("import shutil\nimport sqlite3\n", "import shutil\nimport sqlite3\nimport stat as _stat\n")

R("@dataclass\nclass ResourceRecord:", '''def _path_still_canonical(path: str) -> bool:
    """P-L83 (D83-1): o caminho gravado ja era o caminho real; se agora resolve para outro lugar,
    algum componente virou link simbolico depois do registro."""
    try:
        a = os.path.normcase(os.path.realpath(path)).replace("\\\\", "/")
        b = os.path.normcase(path).replace("\\\\", "/")
        return a == b
    except Exception:
        return False


def _open_parent_nofollow(path: str, create_dirs: bool = False):
    """P-L83: abre a pasta do arquivo sem seguir link em nenhum componente (POSIX).
    Devolve (fd, nome) ou None quando o sistema nao oferece dir_fd e O_NOFOLLOW."""
    if os.name != "posix" or not hasattr(os, "O_NOFOLLOW") or os.open not in os.supports_dir_fd:
        return None
    parent, name = os.path.split(path)
    fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
    try:
        for comp in [c for c in parent.split("/") if c]:
            try:
                nfd = os.open(comp, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            except FileNotFoundError:
                if not create_dirs:
                    raise
                os.mkdir(comp, dir_fd=fd)
                nfd = os.open(comp, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = nfd
    except Exception:
        os.close(fd)
        raise
    return fd, name


def _unlink_nofollow(path: str) -> None:
    pf = _open_parent_nofollow(path)
    if pf is None:
        if os.path.islink(path):
            raise ResourceConflictError(f"'{path}' virou link simbolico; nada foi apagado.")
        os.unlink(path)
        return
    fd, name = pf
    try:
        st = os.stat(name, dir_fd=fd, follow_symlinks=False)
        if not _stat.S_ISREG(st.st_mode):
            raise ResourceConflictError(f"'{path}' nao e mais um arquivo comum; nada foi apagado.")
        os.unlink(name, dir_fd=fd)
    finally:
        os.close(fd)


def _write_nofollow(path: str, data: bytes, like: Optional[str] = None) -> None:
    src_st = os.stat(like) if like else None
    pf = _open_parent_nofollow(path, create_dirs=True)
    if pf is None:
        if os.path.islink(path):
            raise ResourceConflictError(f"'{path}' virou link simbolico; nada foi escrito.")
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_bytes(data)
        if like:
            shutil.copystat(like, path)
        return
    fd, name = pf
    try:
        wfd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o666, dir_fd=fd)
        with os.fdopen(wfd, "wb") as f:
            f.write(data)
            f.flush()
            if src_st is not None:
                os.fchmod(f.fileno(), _stat.S_IMODE(src_st.st_mode))
                os.utime(f.fileno(), ns=(src_st.st_atime_ns, src_st.st_mtime_ns))
    finally:
        os.close(fd)


@dataclass
class ResourceRecord:''')

R('''        # 3. Third-party modification check for files
        if rec.resource_type == ResourceType.FILE:
''', '''        # 3. Third-party modification check for files
        if rec.resource_type == ResourceType.FILE:
            # P-L83 (D83-1): nao seguir link simbolico plantado depois do registro.
            if not _path_still_canonical(rec.canonical_id):
                raise ResourceConflictError(
                    f"O caminho '{rec.canonical_id}' mudou desde o registro (link simbolico em algum componente); "
                    "nada foi apagado ou escrito."
                )
''')

R('''                        os.unlink(rec.canonical_id)
                    except Exception as exc:
                        raise ResourceLedgerError(f"Falha ao remover arquivo criado: {exc}")''',
  '''                        _unlink_nofollow(rec.canonical_id)
                    except ResourceConflictError:
                        raise
                    except Exception as exc:
                        raise ResourceLedgerError(f"Falha ao remover arquivo criado: {exc}")''')

R('''                        shutil.copy2(backup_path, rec.canonical_id)
                    except Exception as exc:''', '''                        _write_nofollow(rec.canonical_id, Path(backup_path).read_bytes(), like=backup_path)
                    except ResourceConflictError:
                        raise
                    except Exception as exc:''')

R('''                        p = Path(rec.canonical_id)
                        p.parent.mkdir(parents=True, exist_ok=True)
                        if isinstance(backup_content, bytes):
                            p.write_bytes(backup_content)
                        else:
                            p.write_text(str(backup_content), encoding="utf-8")
                    except Exception as exc:''', '''                        raw_b = backup_content if isinstance(backup_content, bytes) else str(backup_content).encode("utf-8")
                        _write_nofollow(rec.canonical_id, raw_b)
                    except ResourceConflictError:
                        raise
                    except Exception as exc:''')
open(p, "w").write(s)
print("ok", p)
