"""Mutações de P-H65: cada uma enfraquece a devolução do uso; test_h65_refund.py deve reprovar.
Uso: python3 m65_mutations.py ARVORE TESTE"""
import shutil, subprocess, sys, tempfile
from pathlib import Path
TREE, TEST = Path(sys.argv[1]), sys.argv[2]
MUT = {
 "Z1_sem_devolucao_no_erro": ("mcp_server.py", "                _refund_if_no_attempt(coordinator, spent, task_id, before)\n                raise\n", "                raise\n"),
 "Z2_sem_devolucao_no_sucesso": ("mcp_server.py", "            _refund_if_no_attempt(coordinator, spent, task_id, before)\n            return _compact_result(result)", "            return _compact_result(result)"),
 "Z3_devolve_sempre": ("mcp_server.py", "        if _attempts_started(coordinator, task_id) == before:\n", "        if True:\n"),
 "Z4_registro_ilegivel_nao_conta": ("mcp_server.py", "            total += 1  # registro", "            total += 0  # registro"),
 "Z5_contagem_negativa": ("human_authority.py", "WHERE grant_id=? AND op=? AND n > 0\", (body[\"grant_id\"], op)", "WHERE grant_id=? AND op=?\", (body[\"grant_id\"], op)"),
 "Z6_devolve_sem_limite": ("human_authority.py", "    if not isinstance(limits, dict) or op not in limits:\n        return\n    with store.transaction():\n        store.db.execute(\n            \"UPDATE human_grant_uses SET n = n - 1", "    with store.transaction():\n        store.db.execute(\n            \"UPDATE human_grant_uses SET n = n - 1"),
 "Z7_guarda_nao_devolve_corpo": ("mcp_server.py", "            if _ha.consume(coordinator.store, body, op) is not None:\n                return body\n", "            _ha.consume(coordinator.store, body, op)\n"),
}
caught = 0
for name, (fn, a, b) in MUT.items():
    with tempfile.TemporaryDirectory() as td:
        t = Path(td) / "t"; shutil.copytree(TREE / "src", t / "src"); shutil.copytree(TREE / "tests", t / "tests")
        f = t / "src/ai_coordinator" / fn; s = f.read_text()
        assert s.count(a) == 1, name
        f.write_text(s.replace(a, b, 1))
        p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(t / "tests" / TEST)], cwd=t,
                           env={"PYTHONPATH": str(t / "src"), "PATH": "/usr/bin:/bin", "HOME": td}, capture_output=True, text=True, timeout=120)
        last = (p.stdout.strip().splitlines() or ["?"])[-1]
        ok = p.returncode != 0; caught += ok
        print(name, "PEGA" if ok else "ESCAPA", "|", last)
print(f"{caught}/{len(MUT)} pegas")
