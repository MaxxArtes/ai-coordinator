"""Mutacoes de P-B82. Uso: python3 m82_mutations.py <arvore_com_P-B82> <arquivo_de_teste>"""
import shutil, subprocess, sys, tempfile
from pathlib import Path

tree, test = Path(sys.argv[1]), sys.argv[2]
L = "src/ai_coordinator/resource_ledger.py"
S = "src/ai_coordinator/storage.py"
MUT = [
    ("M1 sem checagem de escopo", S, "        if str(resource_type) == ResourceType.FILE:\n            from .mission import", "        if False:\n            from .mission import"),
    ("M2 escopo sem base", S, "fp.allowed_paths, base=(prow[\"project\"] if prow else None))", "fp.allowed_paths)"),
    ("M3 escopo exige plano para tudo", S, "            if fp is not None:\n                prow", "            if True:\n                prow"),
    ("M4 escopo vale para externo", S, "        if str(resource_type) == ResourceType.FILE:\n            from .mission", "        if True:\n            from .mission"),
    ("M5 pre_hash nao conferido", L, "                if actual_pre.lower() != str(captured_pre_hash).strip().lower():", "                if False:"),
    ("M6 copia nao conferida", L, "                    if src_hash is not None and src_hash.lower() != rec.pre_hash.strip().lower():", "                    if False:"),
    ("M7 backup_path nao conferido", L, "                    if backup_path and os.path.isfile(backup_path):\n                        src_hash = compute_sha256(backup_path)", "                    if backup_path and os.path.isfile(backup_path):\n                        src_hash = None"),
    ("M8 conteudo nao conferido", L, "                        src_hash = hashlib.sha256(raw).hexdigest()", "                        src_hash = None"),
    ("M9 conferencia invertida", L, "                    if src_hash is not None and src_hash.lower() != rec.pre_hash.strip().lower():", "                    if src_hash is not None and src_hash.lower() == rec.pre_hash.strip().lower():"),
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
