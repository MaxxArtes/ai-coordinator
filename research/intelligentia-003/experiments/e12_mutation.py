"""E12 - mutation test of patch 0002 (migration, batching, settings).
Uso: python3 e12_mutation.py <src do candidato com 0001+0002> <pasta tests> <saida.json>
Cada mutante e uma troca de texto; morto = algum teste falha.
"""
import json, os, shutil, subprocess, sys, tempfile
SRC, TESTS, OUT = sys.argv[1:4]
K = "ai_coordinator/knowledge.py"
M = "ai_coordinator/knowledge_migration.py"
MUTANTS = [
    ("M01 set_default_trust sem checar supervisor", K, 'raise KnowledgeAccessDenied("Apenas o supervisor altera o modo padrao de busca")', 'pass'),
    ("M02 override de ambiente invalido aceito", M, 'if env in KnowledgeTrust.ALL:\n        return env', 'if env:\n        return env'),
    ("M03 portao de troca ignora limite", M, 'if inv["vanish_ratio"] > max_vanish_ratio and not force:', 'if False:'),
    ("M04 rollback aceita verified", M, 'if to not in (KnowledgeTrust.LEGACY, KnowledgeTrust.INVESTIGATION):', 'if to not in KnowledgeTrust.ALL:'),
    ("M05 aplicar plano sem conferir digest", M, 'if fresh["plan_digest"] != plan.get("plan_digest"):', 'if False:'),
    ("M06 plano usa sha atual em vez do registrado", M, '"source_sha256": sha.lower(),', '"source_sha256": (current or sha).lower(),'),
    ("M07 precedente sem vinculo passa no modo verificado", K, '                    if rec["nature"] == KnowledgeNature.DECISION_RECORD and rec["state"] == KnowledgeState.ACCEPTED:\n                        kept.append(rec)\n                    continue', '                    kept.append(rec)\n                    continue'),
    ("M08 rejeitado conta a propria entrada", K, 'and t[3] != rec["id"] for t in rejected', 'for t in rejected'),
    ("M09 contradicao inclui estados inativos", K, "WHERE ({where}) AND e.state NOT IN (?,?,?) AND {clause}\"\"\",\n                flat + list(self._INACTIVE_STATES) + params,", "WHERE ({where}) AND e.state NOT IN (?,?,?) AND {clause}\"\"\",\n                flat + ['x', 'y', 'z'] + params,"),
    ("M10 contradicao ignora controle de acesso", K, "AND {clause}\"\"\",\n                flat + list(self._INACTIVE_STATES) + params,", "AND 1\"\"\",\n                flat + list(self._INACTIVE_STATES),"),
    ("M11 inventario conta observacao nao verificada como sumida", M, 'if rec["evidence_level"] in KnowledgeTrust.TRUSTED_EVIDENCE and v != "trusted":', 'if v != "trusted":'),
    ("M12 padrao pre-migracao vira verified", M, "PRE_MIGRATION_DEFAULT = KnowledgeTrust.INVESTIGATION", "PRE_MIGRATION_DEFAULT = KnowledgeTrust.VERIFIED"),
    ("M13 inventario sem escopo do principal", M, 'f"SELECT * FROM knowledge_entries WHERE {clause} AND state NOT IN (?,?,?) ORDER BY created_at, id",\n            params + list', 'f"SELECT * FROM knowledge_entries WHERE 1 AND state NOT IN (?,?,?) ORDER BY created_at, id",\n            list'),
    ("M14 validade pre-carregada ignorada (sempre sem vinculo)", K, 'val = self._validity(rec["id"]) if validity is self._NO_PREFETCH else validity', 'val = None'),
    ("M15 log de migracao sem registro na troca", K, '            self.log_migration(principal, "set_default_trust",\n                               dict(detail or {}, previous=previous, current=mode))', '            pass'),
]
results = []
for name, rel, old, new in MUTANTS:
    tmp = tempfile.mkdtemp()
    shutil.copytree(SRC, os.path.join(tmp, "src"))
    p = os.path.join(tmp, "src", rel)
    s = open(p).read()
    if s.count(old) != 1:
        results.append({"mutant": name, "status": "not_applied", "count": s.count(old)}); continue
    open(p, "w").write(s.replace(old, new))
    env = dict(os.environ, PYTHONPATH=os.path.join(tmp, "src"))
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x",
                        os.path.join(TESTS, "test_knowledge_migration.py"), os.path.join(TESTS, "test_verified_retrieval.py")],
                       capture_output=True, text=True, env=env, cwd=tmp)
    last = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-200:]
    results.append({"mutant": name, "status": "killed" if r.returncode else "survived", "summary": last})
    print(name, results[-1]["status"], last, flush=True)
    shutil.rmtree(tmp)
killed = sum(r["status"] == "killed" for r in results)
json.dump({"killed": killed, "total": len(results), "results": results}, open(OUT, "w"), indent=1)
print(f"{killed}/{len(results)} mortos")
