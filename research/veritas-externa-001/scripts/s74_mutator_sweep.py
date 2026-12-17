"""DUET-074 · Varredura estática: quais métodos públicos do Store gravam no banco e quais checam papel, concessão ou token.
Uso: python3 s74_mutator_sweep.py <arvore>/src/ai_coordinator/storage.py
Saída: uma linha por método que grava; G = tem guarda (papel worker, concessão humana ou token admin), - = sem guarda.
"""
import ast, re, sys
src = open(sys.argv[1]).read(); t = ast.parse(src)
for c in t.body:
    if isinstance(c, ast.ClassDef) and c.name == "Store":
        for f in c.body:
            if isinstance(f, ast.FunctionDef) and not f.name.startswith("_"):
                body = ast.get_source_segment(src, f)
                writes = bool(re.search(r"INSERT|UPDATE |DELETE FROM|resource_ledger\.\w+\(|mission\w*\.|\.set_|\.record_|\.upsert", body))
                guard = any(k in body for k in ("ROLE", "_require_human_grant", "admin_token", "_worker"))
                if writes:
                    print(("G " if guard else "- ") + f.name)
