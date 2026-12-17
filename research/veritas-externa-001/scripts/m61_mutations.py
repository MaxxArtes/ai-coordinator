"""Mutacoes de P-D57.1: cada uma tira uma parte da correcao; o teste test_d61_guarded_reads.py deve reprovar."""
import shutil, subprocess, sys, tempfile
from pathlib import Path
TREE, TEST = Path(sys.argv[1]), sys.argv[2]
MUT = {
 "X1_sem_execute_na_conexao": ('''    def execute(self, *args: Any) -> Any:  # type: ignore[override]
        return self.cursor().execute(*args)''', '''    def _execute_off(self, *args: Any) -> Any:
        return self.cursor().execute(*args)'''),
 "X2_fetchall_cru": ('''    def fetchall(self) -> Any:
        return self._wrap(super().fetchall)''', '''    def fetchall(self) -> Any:
        return super().fetchall()'''),
 "X3_iteracao_crua": ('''    def __next__(self) -> Any:
        return self._wrap(super().__next__)''', '''    def __next__(self) -> Any:
        return super().__next__()'''),
 "X4_operational_sempre_dano": ('''        damaged = _looks_damaged(exc)
    elif isinstance(exc, sqlite3.DatabaseError):''', '''        damaged = True
    elif isinstance(exc, sqlite3.DatabaseError):'''),
 "X5_integrity_nao_excluida": ('''    if isinstance(exc, (sqlite3.IntegrityError, sqlite3.ProgrammingError, sqlite3.InterfaceError)):
        return None''', '''    if False:
        return None'''),
 "X6_sem_factory": ('''check_same_thread=False, factory=_GuardedConnection)
        self.db.db_path = self._db_path''', '''check_same_thread=False)'''),
 "X7_task_sem_task_id": ('''        except StoreIntegrityError as exc:
            raise StoreIntegrityError(self._db_path, exc.detail, task_id=ident) from exc
''', ''),
 "X8_unicode_nao_e_dano": ('''    elif isinstance(exc, UnicodeDecodeError):
        damaged = True''', '''    elif isinstance(exc, UnicodeDecodeError):
        damaged = False'''),
 "X9_execute_do_cursor_cru": ('''    def execute(self, *args: Any) -> "_GuardedCursor":
        return self._wrap(super().execute, *args)''', '''    def execute(self, *args: Any) -> "_GuardedCursor":
        return super().execute(*args)'''),
}
caught = 0
for name, (a, b) in MUT.items():
    with tempfile.TemporaryDirectory() as td:
        t = Path(td) / "t"; shutil.copytree(TREE / "src", t / "src")
        f = t / "src/ai_coordinator/storage.py"; s = f.read_text()
        assert s.count(a) == 1, name
        f.write_text(s.replace(a, b))
        p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", TEST], cwd=t,
                           env={"PYTHONPATH": str(t / "src"), "PATH": "/usr/bin:/bin"}, capture_output=True, text=True, timeout=120)
        last = (p.stdout.strip().splitlines() or ["?"])[-1]
        ok = p.returncode != 0; caught += ok
        print(name, "PEGA" if ok else "ESCAPA", "|", last)
print(f"{caught}/{len(MUT)} pegas")
