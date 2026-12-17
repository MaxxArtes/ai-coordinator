"""Aplica P-S84 (D84-1, D84-2) em resource_ledger.py (depois de P-B82 e P-L83):
- backup_content vira arquivo de copia (0600) em backup_dir, em vez de ir para os metadados, onde a limpeza de
  segredos o mutilava;
- a pasta de copias fica 0700;
- a copia que o livro criou e apagada quando a compensacao termina."""
import sys
p = sys.argv[1]
s = open(p).read()

def R(a, b):
    global s
    assert s.count(a) == 1, (a[:70], s.count(a))
    s = s.replace(a, b)

R('''            if action == ResourceAction.MODIFY and os.path.isfile(canonical_id):
                if "backup_path" not in metadata and "backup_content" not in metadata:''',
  '''            # P-S84 (D84-1): a copia informada como texto vira arquivo de copia; nos metadados a limpeza de
            # segredos a mutilava (a compensacao gravava o texto com [REDACTED] ou ficava impossivel).
            if (action == ResourceAction.MODIFY and self.backup_dir and "backup_content" in metadata
                    and "backup_path" not in metadata):
                bc = metadata.pop("backup_content")
                raw_bc = bc if isinstance(bc, bytes) else str(bc).encode("utf-8")
                try:
                    _ensure_private_dir(self.backup_dir)
                    b_file = self.backup_dir / f"bak_{task_id}_{uuid.uuid4().hex}.bak"
                    bfd = os.open(str(b_file), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                    with os.fdopen(bfd, "wb") as bf:
                        bf.write(raw_bc)
                    metadata["backup_path"] = str(b_file)
                    metadata["backup_from_content"] = True
                except Exception as exc:
                    raise ResourceLedgerError(f"Falha ao guardar a copia informada de '{canonical_id}': {exc}")
            if action == ResourceAction.MODIFY and os.path.isfile(canonical_id):
                if "backup_path" not in metadata and "backup_content" not in metadata:''')

R('''                        self.backup_dir.mkdir(parents=True, exist_ok=True)
                        b_file = self.backup_dir''', '''                        _ensure_private_dir(self.backup_dir)
                        b_file = self.backup_dir''')

R('''                        _write_nofollow(rec.canonical_id, Path(backup_path).read_bytes(), like=backup_path)''',
  '''                        _like = None if (rec.metadata or {}).get("backup_from_content") else backup_path
                        _write_nofollow(rec.canonical_id, Path(backup_path).read_bytes(), like=_like)''')

R('''        stamp = now()
        self.db.execute(
            "UPDATE resource_ledger SET status=?, updated_at=? WHERE id=?",
            (ResourceState.COMPENSATED, stamp, resource_id),
        )
''', '''        stamp = now()
        self.db.execute(
            "UPDATE resource_ledger SET status=?, updated_at=? WHERE id=?",
            (ResourceState.COMPENSATED, stamp, resource_id),
        )
        # P-S84 (D84-2): a copia que o proprio livro criou nao serve mais depois da compensacao.
        self._discard_own_backup(rec)
''')

R('''    # Convenience aliases
    compensate = apply_compensation_step''', '''    def _discard_own_backup(self, rec: "ResourceRecord") -> None:
        bp = (rec.metadata or {}).get("backup_path")
        if not bp or not self.backup_dir:
            return
        try:
            bdir = os.path.realpath(str(self.backup_dir))
            if os.path.dirname(os.path.realpath(bp)) == bdir and os.path.basename(bp).startswith("bak_"):
                os.unlink(bp)
        except FileNotFoundError:
            pass
        except Exception:
            pass

    # Convenience aliases
    compensate = apply_compensation_step''')

R("@dataclass\nclass ResourceRecord:", '''def _ensure_private_dir(d: Path) -> None:
    """P-S84 (D84-2): a pasta de copias guarda arquivos inteiros, inclusive com segredos; so o dono le."""
    d.mkdir(parents=True, exist_ok=True, mode=0o700)
    if os.name == "posix":
        try:
            if os.stat(d).st_uid == os.getuid():
                os.chmod(d, 0o700)
        except OSError:
            pass


@dataclass
class ResourceRecord:''')
open(p, "w").write(s)
print("ok", p)
