"""Mutações para P-F95: cada uma deve derrubar ao menos um teste de test_f95_landlock_ipc.py.
Uso: python3 -I -B m95_mutations.py <arvore_com_patch> <arquivo_de_testes>"""
import sys, shutil, subprocess, tempfile, os
from pathlib import Path
src, testes = Path(sys.argv[1]), sys.argv[2]
FS, CLI = "src/ai_coordinator/fs_sandbox.py", "src/ai_coordinator/cli.py"
M = [
 ("M1 sem MAKE_FIFO", FS, "        | LANDLOCK_ACCESS_FS_MAKE_FIFO\n        | LANDLOCK_ACCESS_FS_MAKE_CHAR", "        | LANDLOCK_ACCESS_FS_MAKE_CHAR"),
 ("M2 sem MAKE_SOCK", FS, "        | LANDLOCK_ACCESS_FS_MAKE_SOCK\n", ""),
 ("M3 sem escopos", FS, "    scoped = (LANDLOCK_SCOPE_ABSTRACT_UNIX_SOCKET | LANDLOCK_SCOPE_SIGNAL) if abi >= 6 else 0", "    scoped = 0"),
 ("M4 sem escopo de sinal", FS, "    scoped = (LANDLOCK_SCOPE_ABSTRACT_UNIX_SOCKET | LANDLOCK_SCOPE_SIGNAL) if abi >= 6 else 0", "    scoped = LANDLOCK_SCOPE_ABSTRACT_UNIX_SOCKET if abi >= 6 else 0"),
 ("M5 dispositivos liberados na sandbox", FS, "    sandbox_access = handled & ~(LANDLOCK_ACCESS_FS_MAKE_CHAR | LANDLOCK_ACCESS_FS_MAKE_BLOCK)", "    sandbox_access = handled"),
 ("M6 tamanho antigo sempre", FS, "attr_size = ctypes.sizeof(attr) if abi >= 6 else 8", "attr_size = 8"),
 ("M7 escopo so na ABI 7", FS, "if abi >= 6 else 0\n    return", "if abi >= 7 else 0\n    return"),
 ("M8 sem REFER", FS, "        handled |= LANDLOCK_ACCESS_FS_REFER\n", "        pass\n"),
 ("M9 prompt volta a contar", CLI, "        if prompt is not None and str(arg) == str(prompt):\n            continue\n", ""),
 ("M10 run_worker com laço antigo", CLI, "                    allowed_reads = worker_read_roots(cmd, worker_prompt, store.root)\n",
  "                    allowed_reads = worker_read_roots(cmd, None, store.root)\n                    for arg in cmd:\n                        pass\n"),
]
mortas = 0
for nome, arq, old, new in M:
    d = Path(tempfile.mkdtemp(prefix="m95_")) / "t"
    shutil.copytree(src, d, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
    p = d / arq; s = p.read_text()
    assert s.count(old) == 1, (nome, s.count(old))
    p.write_text(s.replace(old, new))
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PATH="/usr/bin:/bin", PYTHONPATH=str(d / "src"))
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", testes], cwd=d, env=env, capture_output=True, text=True)
    morta = r.returncode != 0
    mortas += morta
    print(f"{nome}: {'morta' if morta else 'SOBREVIVEU'} ({r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ''})")
    shutil.rmtree(d.parent, ignore_errors=True)
print(f"total: {mortas}/{len(M)} mortas")
