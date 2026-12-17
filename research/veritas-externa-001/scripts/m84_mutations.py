"""Mutacoes de P-S84 e P-R84. Uso: python3 m84_mutations.py <arvore_com_P-S84> <arquivo_de_teste>"""
import shutil, subprocess, sys, tempfile
from pathlib import Path

tree, test = Path(sys.argv[1]), sys.argv[2]
L = "src/ai_coordinator/resource_ledger.py"
S = "src/ai_coordinator/storage.py"
MUT = [
    ("M1 copia informada continua nos metadados", L, '            if (action == ResourceAction.MODIFY and self.backup_dir and "backup_content" in metadata', '            if (False and self.backup_dir and "backup_content" in metadata'),
    ("M2 arquivo de copia com permissao padrao", L, "os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)", "os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)"),
    ("M3 pasta de copias sem restringir", L, "                os.chmod(d, 0o700)\n", "                pass\n"),
    ("M4 copia nao apagada depois", L, "        self._discard_own_backup(rec)\n", ""),
    ("M5 apaga qualquer copia, ate a do chamador", L, 'if os.path.dirname(os.path.realpath(bp)) == bdir and os.path.basename(bp).startswith("bak_"):', "if True:"),
    ("M6 restaurar de texto copia a permissao da copia", L, '_like = None if (rec.metadata or {}).get("backup_from_content") else backup_path', "_like = backup_path"),
    ("M7 pasta do coordenador sem restringir", S, "                    os.chmod(self.root, 0o700)\n", "                    pass\n"),
    ("M8 ignora a opcao de compartilhar", S, 'os.environ.get("AI_COORDINATOR_SHARED_ROOT", "").strip() != "1"', "True"),
]
ok = 0
for name, rel, old, new in MUT:
    with tempfile.TemporaryDirectory() as d:
        dst = Path(d) / "t"
        shutil.copytree(tree / "src", dst / "src")
        p = dst / rel
        s = p.read_text()
        if s.count(old) != 1:
            print(f"{name}: PADRAO NAO ENCONTRADO ({s.count(old)})"); continue
        p.write_text(s.replace(old, new))
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", test],
                           env={"PATH": "/usr/bin:/bin", "PYTHONPATH": str(dst / "src")},
                           capture_output=True, text=True, cwd=d)
        caught = r.returncode != 0
        ok += caught
        last = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ""
        print(f"{name}: {'pega' if caught else 'ESCAPA'} ({last})")
print(f"total: {ok}/{len(MUT)} pegas")
