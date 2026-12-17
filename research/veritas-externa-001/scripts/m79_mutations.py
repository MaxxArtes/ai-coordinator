"""Mutações de P-K79: cada uma deve fazer pelo menos um teste de test_k79_task_checksum.py falhar."""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path
TREE = Path(sys.argv[1])
MUTS = {
 "U1_leitura_nao_confere": ('            if not hmac.compare_digest(actual, expected):\n', '            if False:\n'),
 "U2_checkpoint_nao_atualiza_soma": ('"UPDATE tasks SET snapshot=?,revision=revision+1,status=?,updated=?,content_sha256=? WHERE id=?",\n                (snapshot, status or current["status"], now(), _task_content_sha256(current["goal"], snapshot), ident)',
                                    '"UPDATE tasks SET snapshot=?,revision=revision+1,status=?,updated=? WHERE id=?",\n                (snapshot, status or current["status"], now(), ident)'),
 "U3_soma_ignora_objetivo": ('    h.update(goal.encode("utf-8", "surrogatepass"))\n', ''),
 "U4_sem_soma_vira_erro": ('        if expected is not None:\n            try:\n                actual', '        if True:\n            try:\n                actual'),
 "U5_coluna_exposta": ('        expected = value.pop("content_sha256", None)', '        expected = value.get("content_sha256")'),
 "U6_migracao_sem_coluna": ('            "content_sha256": "TEXT",  # P-K79; NULL nas tarefas antigas ate o proximo checkpoint\n', ''),
 "U7_checkpoint_grava_nulo": ('_task_content_sha256(current["goal"], snapshot), ident)', 'None, ident)'),
 "U8_criacao_sem_soma": ("                 _task_content_sha256(clean_goal, snapshot_text)),", "                 None),"),
}
for name, (a, b) in MUTS.items():
    with tempfile.TemporaryDirectory() as td:
        w = Path(td) / "t"; shutil.copytree(TREE / "src", w / "src"); shutil.copytree(TREE / "tests", w / "tests", ignore=shutil.ignore_patterns("__pycache__"))
        p = w / "src/ai_coordinator/storage.py"; s = p.read_text()
        if s.count(a) != 1: print(name, "NAO_APLICADA", s.count(a)); continue
        p.write_text(s.replace(a, b))
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_k79_task_checksum.py"], cwd=w,
                           env={**os.environ, "PYTHONPATH": str(w / "src")}, capture_output=True, text=True)
        last = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-100:]
        print(name, "pega" if r.returncode else "ESCAPA", "|", last)
