"""Mutacoes de P-G80: cada uma deve fazer pelo menos um teste de test_g80 falhar.
Uso: python3 m80_mutations.py <arvore_com_P-G80> <arquivo_de_teste>"""
import shutil, subprocess, sys, tempfile
from pathlib import Path

tree, test = Path(sys.argv[1]), sys.argv[2]
S = "src/ai_coordinator/storage.py"
H = "src/ai_coordinator/human_authority.py"
MUT = [
    ("M1 sem checagem no prepare", S, "        if authorized:\n            self._require_compensation_grant(resource_id, human_grant)\n        with self.transaction():\n            return self.resource_ledger.prepare_compensation", "        with self.transaction():\n            return self.resource_ledger.prepare_compensation", 1),
    ("M2 sem checagem no apply", S, "        if authorized:\n            self._require_compensation_grant(resource_id, human_grant)\n        with self.transaction():\n            return self.resource_ledger.apply_compensation_step", "        with self.transaction():\n            return self.resource_ledger.apply_compensation_step", 1),
    ("M3 ajudante sempre libera", S, "        if row is None or row[\"status\"] == ResourceState.COMPENSATED:\n            return", "        return", 1),
    ("M4 ignora requires_authorization", S, "        if row[\"compensable\"] and not row[\"requires_authorization\"]:", "        if row[\"compensable\"]:", 1),
    ("M5 operacao errada", S, "            _human_authority.OP_RESOURCE_COMPENSATE,\n            project=row", "            _human_authority.OP_DAG_APPROVE,\n            project=row", 1),
    ("M6 sem projeto", S, "            project=row[\"project\"],\n            grant=human_grant,", "            project=None,\n            grant=human_grant,", 1),
    ("M7 operacao fora de KNOWN_OPS", H, "                       OP_RESOURCE_COMPENSATE})", "                       })", 1),
    ("M8 concessao ignorada", S, "            grant=human_grant,\n        )\n\n    def prepare_resource_compensation", "            grant=None,\n        )\n\n    def prepare_resource_compensation", 1),
    ("M9 recurso comum tambem exige", S, "        if row[\"compensable\"] and not row[\"requires_authorization\"]:\n            return", "        if False:\n            return", 1),
    ("M10 compensado nao e atalho", S, "        if row is None or row[\"status\"] == ResourceState.COMPENSATED:", "        if row is None:", 1),
]
ok = 0
for name, rel, old, new, n in MUT:
    with tempfile.TemporaryDirectory() as d:
        dst = Path(d) / "t"
        shutil.copytree(tree / "src", dst / "src")
        p = dst / rel
        s = p.read_text()
        if s.count(old) < n:
            print(f"{name}: PADRAO NAO ENCONTRADO"); continue
        p.write_text(s.replace(old, new, n))
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", test],
                           env={"PATH": "/usr/bin:/bin", "PYTHONPATH": str(dst / "src")},
                           capture_output=True, text=True, cwd=d)
        caught = r.returncode != 0
        ok += caught
        print(f"{name}: {'pega' if caught else 'ESCAPA'} ({r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ''})")
print(f"total: {ok}/{len(MUT)} pegas")
