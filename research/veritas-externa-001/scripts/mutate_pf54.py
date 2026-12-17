"""Mutação da P-F54: cada mutante numa cópia em /tmp; conta quantos a bateria test_pf54 mata."""
import json, shutil, subprocess, sys, tempfile, os
TREE = sys.argv[1]; OUT = sys.argv[2]
TEST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tests", "test_pf54_trusted_text_window.py")
REL = "src/ai_coordinator/knowledge.py"
M = {
 "M1_sem_estado": ('            clauses.append("state NOT IN (" + ",".join("?" for _ in self._INACTIVE_STATES) + ")")\n            params.extend(self._INACTIVE_STATES)\n', ""),
 "M2_sem_evidencia": ('            clauses.append("evidence_level IN (" + ",".join("?" for _ in KnowledgeTrust.TRUSTED_EVIDENCE) + ")")\n            params.extend(KnowledgeTrust.TRUSTED_EVIDENCE)\n', ""),
 "M3_sem_vinculo": ('            clauses.append("id IN (SELECT entry_id FROM knowledge_validity WHERE invalidated_at IS NULL)")\n', ""),
 "M4_aceita_invalidado": ("SELECT entry_id FROM knowledge_validity WHERE invalidated_at IS NULL", "SELECT entry_id FROM knowledge_validity"),
 "M5_sem_acrescimo": ("_trust_prefilter=True) if", "_trust_prefilter=False) if"),
 "M7_withheld_conta_acrescimo": ('            elif rec["id"] not in extra_ids:\n', "            else:\n"),
 "M8_so_com_chave": ('        if fact_key is None or not hasattr(self, "_candidates_by_fact"):\n', "        if fact_key is not None:\n"),
 "M6_filtro_ligado_por_padrao": ("        _trust_prefilter: bool = False,\n", "        _trust_prefilter: bool = True,\n"),
}
res = {}
for name, (old, new) in M.items():
    d = tempfile.mkdtemp(); t = os.path.join(d, "t"); shutil.copytree(os.path.join(TREE, "src"), os.path.join(t, "src"))
    p = os.path.join(t, REL); s = open(p).read(); assert s.count(old) == 1, name
    open(p, "w").write(s.replace(old, new))
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", TEST], cwd=d,
                       env={**os.environ, "PYTHONPATH": os.path.join(t, "src")}, capture_output=True, text=True)
    res[name] = {"killed": r.returncode != 0, "tail": r.stdout.strip().splitlines()[-1]}
    shutil.rmtree(d)
print(json.dumps(res, indent=1)); json.dump(res, open(OUT, "w"), indent=1, ensure_ascii=False)
