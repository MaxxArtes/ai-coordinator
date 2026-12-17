"""DUET-052: mutantes da P-D52. Uso: mutate_pd52.py TREE TESTFILE OUT"""
import json, os, subprocess, sys
from pathlib import Path
tree, test, out = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
f = tree / "src/ai_coordinator/storage.py"; orig = f.read_text()
M = {
 "M1_reconcile_ignora_estrangeiro": ("                if _run_is_foreign(r):\n", "                if False:\n"),
 "M2_reserva_nao_bloqueia_incerta": ("            blocking = ACTIVE_RUN_STATES | UNCERTAIN_RUN_STATES\n", "            blocking = ACTIVE_RUN_STATES\n"),
 "M3_host_sem_namespace": ('        parts.append(os.readlink("/proc/self/ns/pid"))\n', '        pass\n'),
 "M4_recover_sem_flag": ("            if foreign and not allow_foreign:\n", "            if False:\n"),
 "M5_recover_rejeita_incerta": ('row["status"] not in (ACTIVE_RUN_STATES | UNCERTAIN_RUN_STATES)', 'row["status"] not in ACTIVE_RUN_STATES'),
 "M6_host_nao_gravado": ("                 owner_pid, owner_create_time, stamp, host_identity())\n", "                 owner_pid, owner_create_time, stamp, None)\n"),
 "M7_estrangeiro_nunca": ("    return bool(owner_host) and owner_host != host_identity()\n", "    return False\n"),
}
res = {}
try:
    for k, (a, b) in M.items():
        assert orig.count(a) == 1, k
        f.write_text(orig.replace(a, b))
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", test], cwd=tree, env={**os.environ, "PYTHONPATH": "src"}, capture_output=True, text=True)
        res[k] = "morto" if r.returncode else "sobreviveu"; print(k, res[k], r.stdout.strip().splitlines()[-1])
finally:
    f.write_text(orig)
json.dump(res, open(out, "w"), indent=1, ensure_ascii=False)
