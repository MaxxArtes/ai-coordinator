"""Aplica P-F95 (substituições exatas) em uma árvore. Uso: python3 -I -B apply_f95.py <arvore>"""
import sys
from pathlib import Path
t = Path(sys.argv[1]) / "src" / "ai_coordinator"

def sub(path, old, new):
    s = path.read_text(encoding="utf-8")
    if s.count(old) != 1:
        raise SystemExit(f"trecho não encontrado 1x em {path}: {old[:60]!r} ({s.count(old)})")
    path.write_text(s.replace(old, new), encoding="utf-8")

fs = t / "fs_sandbox.py"
sub(fs, "LANDLOCK_ACCESS_FS_TRUNCATE = (1 << 14)\n",
"""LANDLOCK_ACCESS_FS_TRUNCATE = (1 << 14)

# Escopos IPC do Landlock (ABI v6): impedem o worker de sinalizar processos
# fora do seu domínio e de conectar em sockets unix abstratos de fora.
LANDLOCK_SCOPE_ABSTRACT_UNIX_SOCKET = (1 << 0)
LANDLOCK_SCOPE_SIGNAL = (1 << 1)


def landlock_ruleset_policy(abi: int):
    \"\"\"Retorna (handled_fs, acesso_na_sandbox, scoped) para a ABI informada.

    Todos os tipos de criação de nó (socket, FIFO, dispositivos) passam a ser
    tratados, de modo que fora da sandbox ficam negados. Dentro dela o worker
    pode criar sockets e FIFOs, mas nunca nós de dispositivo.
    \"\"\"
    handled = (
        LANDLOCK_ACCESS_FS_EXECUTE
        | LANDLOCK_ACCESS_FS_WRITE_FILE
        | LANDLOCK_ACCESS_FS_READ_FILE
        | LANDLOCK_ACCESS_FS_READ_DIR
        | LANDLOCK_ACCESS_FS_REMOVE_DIR
        | LANDLOCK_ACCESS_FS_REMOVE_FILE
        | LANDLOCK_ACCESS_FS_MAKE_DIR
        | LANDLOCK_ACCESS_FS_MAKE_REG
        | LANDLOCK_ACCESS_FS_MAKE_SYM
        | LANDLOCK_ACCESS_FS_TRUNCATE
        | LANDLOCK_ACCESS_FS_MAKE_SOCK
        | LANDLOCK_ACCESS_FS_MAKE_FIFO
        | LANDLOCK_ACCESS_FS_MAKE_CHAR
        | LANDLOCK_ACCESS_FS_MAKE_BLOCK
    )
    if abi >= 2:
        handled |= LANDLOCK_ACCESS_FS_REFER
    sandbox_access = handled & ~(LANDLOCK_ACCESS_FS_MAKE_CHAR | LANDLOCK_ACCESS_FS_MAKE_BLOCK)
    scoped = (LANDLOCK_SCOPE_ABSTRACT_UNIX_SOCKET | LANDLOCK_SCOPE_SIGNAL) if abi >= 6 else 0
    return handled, sandbox_access, scoped
""")

sub(fs, """                class LandlockRulesetAttr(ctypes.Structure):
                    _fields_ = [
                        ("handled_access_fs", ctypes.c_uint64),
                    ]
""", """                abi = syscall(444, None, 0, LANDLOCK_CREATE_RULESET_VERSION)
                if abi < 1:
                    os.write(2, b"FAIL-CLOSED: Landlock ABI indisponivel\\n")
                    os._exit(43)

                class LandlockRulesetAttr(ctypes.Structure):
                    _fields_ = [
                        ("handled_access_fs", ctypes.c_uint64),
                        ("handled_access_net", ctypes.c_uint64),
                        ("scoped", ctypes.c_uint64),
                    ]
""")

sub(fs, """                handled = (
                    LANDLOCK_ACCESS_FS_EXECUTE
                    | LANDLOCK_ACCESS_FS_WRITE_FILE
                    | LANDLOCK_ACCESS_FS_READ_FILE
                    | LANDLOCK_ACCESS_FS_READ_DIR
                    | LANDLOCK_ACCESS_FS_REMOVE_DIR
                    | LANDLOCK_ACCESS_FS_REMOVE_FILE
                    | LANDLOCK_ACCESS_FS_MAKE_DIR
                    | LANDLOCK_ACCESS_FS_MAKE_REG
                    | LANDLOCK_ACCESS_FS_MAKE_SYM
                    | LANDLOCK_ACCESS_FS_TRUNCATE
                )

                attr = LandlockRulesetAttr(handled_access_fs=handled)
""", """                handled, sandbox_access, scoped = landlock_ruleset_policy(abi)

                attr = LandlockRulesetAttr(handled_access_fs=handled, handled_access_net=0, scoped=scoped)
                # Kernels com ABI < 6 conhecem só o primeiro campo: passa o tamanho antigo.
                attr_size = ctypes.sizeof(attr) if abi >= 6 else 8
""")
sub(fs, """                    ctypes.byref(attr),
                    ctypes.sizeof(attr),
                    0,
                )""", """                    ctypes.byref(attr),
                    attr_size,
                    0,
                )""")
sub(fs, """                path_rule = LandlockPathBeneathAttr(
                    allowed_access=handled,
                    parent_fd=sbox_fd,
                )""", """                path_rule = LandlockPathBeneathAttr(
                    allowed_access=sandbox_access,
                    parent_fd=sbox_fd,
                )""")

cli = t / "cli.py"
sub(cli, "def project_path(value):\n", '''def worker_read_roots(cmd, prompt, store_root):
    """Diretórios extras que o worker pode ler: pais de arquivos citados no comando.

    O texto do prompt nunca conta, mesmo quando vai no argv (agy, opencode):
    senão um prompt igual a um caminho daria leitura à pasta dele.
    """
    roots = [Path(sys.executable).parent]
    store_root = Path(store_root)
    for arg in cmd:
        if prompt is not None and str(arg) == str(prompt):
            continue
        try:
            p = Path(str(arg)).resolve()
            if p.is_file():
                parent = p.parent
                if store_root not in (parent, *parent.parents):
                    roots.append(parent)
        except Exception:
            pass
    return roots

def project_path(value):
''')
sub(cli, 'cmd, stdin = worker_args(config, candidate, final, plain if candidate.get("plain_prompt") else prompt)',
    'worker_prompt = plain if candidate.get("plain_prompt") else prompt\n                cmd, stdin = worker_args(config, candidate, final, worker_prompt)')
sub(cli, """                    allowed_reads = [Path(sys.executable).parent]
                    for arg in cmd:
                        try:
                            p = Path(str(arg)).resolve()
                            if p.is_file():
                                parent = p.parent
                                if store.root not in (parent, *parent.parents):
                                    allowed_reads.append(parent)
                        except Exception:
                            pass
""", """                    allowed_reads = worker_read_roots(cmd, worker_prompt, store.root)
""")
print("P-F95 aplicado em", sys.argv[1])
