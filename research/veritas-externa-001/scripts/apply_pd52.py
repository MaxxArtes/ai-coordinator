"""DUET-052 P-D52: identidade do host/namespace na execução; reconcile não conclui nada sobre PID de outro
namespace; reserva também bloqueia execução com identidade incerta; recover aceita identidade incerta e
exige --foreign para execução de outro host. Uso: apply_pd52.py TREE"""
import re, sys
from pathlib import Path
tree = Path(sys.argv[1]); st = tree / "src/ai_coordinator/storage.py"; cl = tree / "src/ai_coordinator/cli.py"
s = st.read_text(encoding="utf-8")
def once(old, new, text=None):
    global s
    assert s.count(old) == 1, (old[:80], s.count(old))
    s = s.replace(old, new)
once("from .process import safe_process_alive, ProcessSupervisor\n",
'''from .process import safe_process_alive, ProcessSupervisor
import functools as _functools


@_functools.lru_cache(maxsize=1)
def host_identity() -> str:
    """Onde um PID gravado faz sentido: boot do kernel + namespace de PIDs (Linux) ou nome do host.

    Dois agentes podem usar a mesma pasta de dados a partir de contêineres, WSL ou outra máquina.
    Um PID só pode ser consultado no mesmo kernel e no mesmo namespace de PIDs em que foi gravado.
    """
    parts = []
    try:
        parts.append(Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip())
    except OSError:
        pass
    try:
        parts.append(os.readlink("/proc/self/ns/pid"))
    except (OSError, AttributeError):
        pass
    if not parts:
        import socket
        parts.append("host:" + socket.gethostname())
    return "|".join(parts)


def _run_is_foreign(row: Dict[str, Any]) -> bool:
    owner_host = row.get("owner_host")
    return bool(owner_host) and owner_host != host_identity()
''')
once("            last_heartbeat TEXT,\n", "            last_heartbeat TEXT,\n            owner_host TEXT,\n")
once('            "last_heartbeat": "TEXT",\n', '            "last_heartbeat": "TEXT",\n            "owner_host": "TEXT",\n')
# reserva: grava o host e bloqueia também identidade incerta
once('''            placeholders = ",".join("?" for _ in ACTIVE_RUN_STATES)
            active_runs = self.db.execute(
                f"SELECT * FROM runs WHERE task_id=? AND status IN ({placeholders})",
                [ident] + list(ACTIVE_RUN_STATES)
            ).fetchall()
            if active_runs:
                raise ValueError("Worker em execucao; consulte resume antes de repetir")''',
'''            blocking = ACTIVE_RUN_STATES | UNCERTAIN_RUN_STATES
            placeholders = ",".join("?" for _ in blocking)
            active_runs = self.db.execute(
                f"SELECT * FROM runs WHERE task_id=? AND status IN ({placeholders})",
                [ident] + list(blocking)
            ).fetchall()
            if any(r["status"] in UNCERTAIN_RUN_STATES for r in active_runs):
                raise ValueError("Worker com identidade incerta; confirme que o processo acabou e use recover antes de repetir")
            if active_runs:
                raise ValueError("Worker em execucao; consulte resume antes de repetir")''')
once("                    owner_pid, owner_create_time, revision, last_heartbeat\n                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)",
     "                    owner_pid, owner_create_time, revision, last_heartbeat, owner_host\n                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)")
once("                 owner_pid, owner_create_time, stamp)\n", "                 owner_pid, owner_create_time, stamp, host_identity())\n")
# reconcile: nada a concluir sobre PID de outro host/namespace
once('                proc_create_time = r.get("process_create_time")\n',
     '                proc_create_time = r.get("process_create_time")\n\n'
     '                if _run_is_foreign(r):\n'
     '                    # PID gravado em outro host ou namespace: consultar aqui daria "morto" por engano\n'
     '                    continue\n')
# recover
once("    def recover(self, task: str, run: str) -> Dict[str, Any]:",
     "    def recover(self, task: str, run: str, allow_foreign: bool = False) -> Dict[str, Any]:")
i = s.index("    def recover(self, task: str, run: str, allow_foreign")
j = s.index("\n    def ", i + 10)
body = s[i:j]
assert body.count('row["status"] not in ACTIVE_RUN_STATES') == 1 and body.count("row_dict = dict(row)\n") == 1
body = body.replace('row["status"] not in ACTIVE_RUN_STATES', 'row["status"] not in (ACTIVE_RUN_STATES | UNCERTAIN_RUN_STATES)')
body = body.replace("row_dict = dict(row)\n", '''row_dict = dict(row)
            foreign = _run_is_foreign(row_dict)
            if foreign and not allow_foreign:
                raise ValueError(
                    "Execucao iniciada em outro host ou namespace de processos; recupere a partir de la, "
                    "ou confirme que o processo acabou e repita com --foreign"
                )
''')
lines = body.split("\n"); k = [n for n, l in enumerate(lines) if l.lstrip().startswith("if safe_process_alive(")]
assert len(k) == 1 and lines[k[0]].endswith(":")
lines[k[0]] = lines[k[0]].replace("if safe_process_alive(", "if not foreign and (safe_process_alive(", 1)[:-1] + "):"
s = s[:i] + "\n".join(lines) + s[j:]
st.write_text(s, encoding="utf-8")
c = cl.read_text(encoding="utf-8")
old = 'rc = sub.add_parser("recover"); rc.add_argument("--task", required=True); rc.add_argument("--run", required=True)'
assert c.count(old) == 1
c = c.replace(old, old + '\n    rc.add_argument("--foreign", action="store_true", help="execucao iniciada em outro host/namespace; use so depois de confirmar que o processo acabou")')
old2 = "emit(store.recover(args.task, args.run))"; assert c.count(old2) == 1
c = c.replace(old2, "emit(store.recover(args.task, args.run, allow_foreign=args.foreign))")
cl.write_text(c, encoding="utf-8")
compile(s, str(st), "exec"); compile(c, str(cl), "exec")
print("P-D52 aplicada em", tree)
