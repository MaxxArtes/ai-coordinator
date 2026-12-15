"""E8 - Mutation testing of the verified-retrieval patch: each mutant weakens one guarantee;
the acceptance tests must kill (fail on) every mutant.
Uso: python3 -I e8_mutation.py <patched product root> <tests file> <saida.json>
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT, TESTS, OUT = sys.argv[1:4]
K = "src/ai_coordinator/knowledge.py"
MUTANTS = {
    "M01_sem_checagem_de_sha": ('if current != val["source_sha256"]:\n            return "stale_source"', 'if False:\n            return "stale_source"'),
    "M02_fonte_nao_resolvida_vira_confiavel": ('if current is None:\n            return "source_unresolved"', 'if current is None:\n            return "trusted"'),
    "M03_sem_validade_temporal": ('if val["valid_until"] is not None and val["valid_until"] <= now:', 'if False:'),
    "M04_invalidacao_ignorada": ('if val["invalidated_at"] is not None:\n            return "invalidated"', 'if False:\n            return "invalidated"'),
    "M05_nao_verificado_confiavel": ('if rec["evidence_level"] not in KnowledgeTrust.TRUSTED_EVIDENCE:', 'if False:'),
    "M06_sem_vinculo_confiavel": ('if val is None:\n            return "unbound_source"', 'if val is None:\n            return "trusted"'),
    "M07_contradicao_nao_bloqueia": ('if len({d for d, _ in items}) > 1:', 'if False:'),
    "M08_agente_vincula_fonte": ('if principal.role != "supervisor":\n            raise KnowledgeAccessDenied("Apenas o supervisor vincula a fonte verificada")', 'pass'),
    "M09_quorum_por_afirmacao": ('if row["author_id"] == principal.principal_id:\n                return self._corroboration(entry_id)', 'if False:\n                pass'),
    "M10_chave_sem_tipo": ('if f is not None:\n                groups.setdefault((f["fact_kind"], f["fact_key"])', 'if f is not None:\n                groups.setdefault(("any", f["fact_key"])'),
    "M11_padrao_legacy": ('default_trust: str = KnowledgeTrust.VERIFIED', 'default_trust: str = KnowledgeTrust.LEGACY'),
    "M12_rekey_por_terceiro": ('if principal.role != "supervisor" and row["author_id"] != principal.principal_id:', 'if False:'),
    "M13_inativo_confiavel": ('if rec["state"] in self._INACTIVE_STATES:\n            return "inactive"', 'if False:\n            return "inactive"'),
    "M14_hipotese_confiavel": ('if rec["nature"] == KnowledgeNature.SPECULATIVE_DRAFT:\n            return "hypothesis"', 'if False:\n            return "hypothesis"'),
    "M15_rotulo_investigacao_confiavel": ('rec["trusted"] = verdict == "trusted"', 'rec["trusted"] = True'),
}
res = {}
for name, (a, b) in MUTANTS.items():
    d = tempfile.mkdtemp()
    shutil.copytree(os.path.join(ROOT, "src"), os.path.join(d, "src"))
    p = os.path.join(d, K)
    s = open(p).read()
    if s.count(a) != 1:
        res[name] = "mutacao_nao_aplicavel"
        continue
    open(p, "w").write(s.replace(a, b))
    env = dict(os.environ, PYTHONPATH=os.path.join(d, "src"))
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", TESTS], env=env,
                       capture_output=True, text=True, timeout=300)
    last = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-200:]
    res[name] = {"killed": r.returncode != 0, "summary": last}
    shutil.rmtree(d)
killed = sum(1 for v in res.values() if isinstance(v, dict) and v["killed"])
out = {"mutants": len(MUTANTS), "killed": killed, "detail": res}
json.dump(out, open(OUT, "w"), indent=1, ensure_ascii=False)
print(json.dumps(out, indent=1, ensure_ascii=False))
