"""Mutacoes de P-L83. Uso: python3 m83_mutations.py <arvore_com_P-L83> <arquivo_de_teste>"""
import shutil, subprocess, sys, tempfile
from pathlib import Path

tree, test = Path(sys.argv[1]), sys.argv[2]
L = "src/ai_coordinator/resource_ledger.py"
MUT = [
    ("M1 sem checagem do caminho real", L, "            if not _path_still_canonical(rec.canonical_id):", "            if False:"),
    ("M2 checagem sempre aceita", L, "        return a == b\n", "        return True\n"),
    ("M3 checagem invertida", L, "        return a == b\n", "        return a != b\n"),
    ("M4 pastas seguem link", L, "                nfd = os.open(comp, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)\n            except FileNotFoundError:", "                nfd = os.open(comp, os.O_RDONLY | os.O_DIRECTORY, dir_fd=fd)\n            except FileNotFoundError:"),
    ("M5 escrita segue link no arquivo", L, "os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o666", "os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o666"),
    ("M6 sem descritor de pasta (caminho comum)", L, '    if os.name != "posix" or not hasattr(os, "O_NOFOLLOW")', '    if True or not hasattr(os, "O_NOFOLLOW")'),
    ("M7 sem copiar permissao", L, "                os.fchmod(f.fileno(), _stat.S_IMODE(src_st.st_mode))\n", ""),
    ("M8 nao recria pasta apagada", L, "    pf = _open_parent_nofollow(path, create_dirs=True)", "    pf = _open_parent_nofollow(path, create_dirs=False)"),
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
