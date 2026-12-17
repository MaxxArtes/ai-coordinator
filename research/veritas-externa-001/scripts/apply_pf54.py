"""P-F54 v2 (DUET-054): busca verificada por texto não pode ser escondida por entradas não verificadas.
find_trusted pedia 100 candidatos quaisquer a find() e só depois julgava confiança; qualquer agente que
escreva 100 entradas com as mesmas palavras esconde um fato verificado. A v2 mantém a janela de 100 como
estava (e como única fonte de "withheld", para o contrato de diagnóstico não mudar) e ACRESCENTA as entradas
que podem ser confiáveis e ficaram de fora: estado ativo, evidência confiável e vínculo de fonte não
invalidado (só o supervisor cria esse vínculo). _trust_verdict continua sendo o juiz final.
A v1 trocava a janela e apagava os motivos invalidated/unverified de withheld; test_knowledge_migration::test_11 pegou.
Para árvores com I1-verified do PROBATIO 002. Uso: python3 apply_pf54.py <arvore>/src/ai_coordinator/knowledge.py"""
import sys
p = sys.argv[1]; s = open(p, encoding="utf-8").read()
assert "_trust_prefilter" not in s, "P-F54 já aplicada"
i = s.index("    def find(\n")
sig_old = "        trust: Optional[str] = None,\n    ) -> List[Dict[str, Any]]:\n"
j = s.index(sig_old, i)
s = s[:j] + "        trust: Optional[str] = None,\n        _trust_prefilter: bool = False,\n    ) -> List[Dict[str, Any]]:\n" + s[j + len(sig_old):]
k = s.index("        if evidence_levels:\n", j)
s = s[:k] + '''        if _trust_prefilter:
            # P-F54 (VERITAS EXTERNA 001): so entradas que podem passar em _trust_verdict
            clauses.append("state NOT IN (" + ",".join("?" for _ in self._INACTIVE_STATES) + ")")
            params.extend(self._INACTIVE_STATES)
            clauses.append("evidence_level IN (" + ",".join("?" for _ in KnowledgeTrust.TRUSTED_EVIDENCE) + ")")
            params.extend(KnowledgeTrust.TRUSTED_EVIDENCE)
            clauses.append("id IN (SELECT entry_id FROM knowledge_validity WHERE invalidated_at IS NULL)")
''' + s[k:]
ft = s.index("    def find_trusted(")
anchor = '        facts = self._rows_by_entry("knowledge_facts", [r["id"] for r in candidates])\n'
a = s.index(anchor, ft)
s = s[:a] + '''        extra_ids: set = set()
        if fact_key is None or not hasattr(self, "_candidates_by_fact"):
            # P-F54 (VERITAS EXTERNA 001): a janela de 100 acima pode estar cheia de entradas que nunca serao
            # confiaveis (qualquer agente as escreve). Acrescenta as que podem ser; withheld segue so da janela.
            seen = {r["id"] for r in candidates}
            extra = [r for r in self.find(principal, query=query, project_id=project_id, kinds=kinds, context=context,
                                          include_speculative=True, limit=100, trust=KnowledgeTrust.LEGACY,
                                          _trust_prefilter=True) if r["id"] not in seen]
            extra_ids = {r["id"] for r in extra}
            candidates = candidates + extra
''' + s[a:]
w_old = "            else:\n                withheld[verdict] = withheld.get(verdict, 0) + 1\n"
w = s.index(w_old, ft)
s = s[:w] + '            elif rec["id"] not in extra_ids:\n                withheld[verdict] = withheld.get(verdict, 0) + 1\n' + s[w + len(w_old):]
open(p, "w", encoding="utf-8").write(s)
print("P-F54 v2 aplicada")
