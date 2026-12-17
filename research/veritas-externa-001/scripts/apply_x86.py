"""Aplica P-X86 em knowledge_learning.py de uma árvore que já tem P-U85 (secret_scrub.py).

Uso: python3 apply_x86.py <raiz_da_arvore>

1. reviewed_precedents busca primeiro os experimentos com observação aceita por humano
   (no SQL, com o mesmo filtro de acesso da memória) e só depois pontua por texto e contexto;
   agentes deixam de esconder precedentes revisados com experimentos sem revisão.
2. Experimento rejeitado pelo humano (estado rejected, transição só humana) deixa de ser
   servido como precedente: é o caminho para retirar uma aceitação dada por engano.
3. Resumo, referências e motivo da revisão passam pela limpeza de segredos de P-U85.
"""
import sys

root = sys.argv[1].rstrip("/")
path = root + "/src/ai_coordinator/knowledge_learning.py"
src = open(path, encoding="utf-8").read()
if "P-X86" in src:
    sys.exit("P-X86 ja aplicado")

ini = src.index("    def reviewed_precedents(")
fim = src.index("    def import_legacy_experience(")

NOVO = '''    def reviewed_precedents(
        self,
        principal: KnowledgePrincipal,
        *,
        query: str,
        context: Optional[Mapping[str, Any]] = None,
        limit: int = 10,
    ) -> List[Dict[str, Any]]:
        """Only return observations with an explicit accepted human review.

        P-X86: candidates are the experiments that HAVE an accepted review, selected in SQL
        with the same access filter as the knowledge core, then scored by text and context.
        Unreviewed experiments written by any agent no longer occupy the candidate window.
        An experiment the human rejected (human-only transition) is no longer served.
        When constraints are absent in history the match remains 'unconfirmed' and must not
        be used for unattended execution.
        """
        if not isinstance(limit, int) or not 1 <= limit <= 100:
            raise ValueError("limit deve estar entre 1 e 100")
        access, params = self.core._can_read_sql(principal)
        rows_e = self.db.execute(
            "SELECT id, content, tags_json, context_json, nature, created_at"
            " FROM knowledge_entries WHERE " + access
            + """ AND kind = ? AND source_kind = 'experiment' AND state != ?
                  AND id IN (
                    SELECT obs.entry_id FROM knowledge_experiment_events AS obs
                    JOIN knowledge_experiment_events AS review
                      ON review.observation_id = obs.id
                     AND review.event_type = 'review' AND review.decision = 'accepted'
                    WHERE obs.event_type = 'observation')""",
            [*params, KnowledgeKind.HYPOTHESIS, KnowledgeState.REJECTED],
        ).fetchall()
        needle = set(_WORDS_X86.findall(query.casefold()))
        context = dict(context or {})
        candidates: List[Dict[str, Any]] = []
        for raw in rows_e:
            tags = json.loads(raw["tags_json"])
            haystack = set(_WORDS_X86.findall((raw["content"] + " " + " ".join(tags)).casefold()))
            overlap = needle & haystack
            if needle and not overlap:
                continue
            saved_ctx = json.loads(raw["context_json"])
            if any(k in saved_ctx and saved_ctx[k] != v for k, v in context.items()):
                continue
            entry = {"id": raw["id"], "content": raw["content"], "nature": raw["nature"],
                     "created_at": raw["created_at"]}
            entry["context_match"] = (
                "confirmed" if context and all(k in saved_ctx for k in context) else "unconfirmed"
            )
            entry["relevance_score"] = len(overlap) / max(len(needle), 1)
            candidates.append(entry)
        candidates.sort(key=lambda r: (r["relevance_score"], r["created_at"], r["id"]), reverse=True)
        results: List[Dict[str, Any]] = []
        for entry in candidates:
            rows = self.db.execute(
                """SELECT obs.*, review.actor_id AS reviewed_by, review.summary AS review_reason
                   FROM knowledge_experiment_events AS obs
                   JOIN knowledge_experiment_events AS review
                     ON review.observation_id = obs.id
                    AND review.event_type='review' AND review.decision='accepted'
                   WHERE obs.entry_id=? AND obs.event_type='observation'
                   ORDER BY obs.id DESC""",
                (entry["id"],),
            ).fetchall()
            for r in rows:
                results.append({
                    "knowledge_id": entry["id"],
                    "hypothesis": entry["content"],
                    "context_match": entry["context_match"],
                    "relevance_score": entry["relevance_score"],
                    "outcome": r["outcome"],
                    "observation": r["summary"],
                    "evidence_refs": json.loads(r["evidence_json"]),
                    "artifact_sha256": r["artifact_sha256"],
                    "reviewed_by": r["reviewed_by"],
                    "review_reason": r["review_reason"],
                    "proof_level": "human_reviewed_not_oracle_verified",
                    "evidence_level": KnowledgeEvidenceLevel.HUMAN_REVIEWED,
                    "nature": entry.get("nature", KnowledgeNature.SPECULATIVE_DRAFT),
                })
            if len(results) >= limit:
                break
        results.sort(key=lambda r: (-r["relevance_score"], r["knowledge_id"]))
        return results[:limit]

'''
src = src[:ini] + NOVO + src[fim:]
src = src.replace("\n\nclass KnowledgeLearning:", '\n\n_WORDS_X86 = re.compile(r"\\w+", re.UNICODE)  # P-X86\n\n\nclass KnowledgeLearning:', 1)
assert "_WORDS_X86 = re.compile" in src

# limpeza de segredos (P-U85) no que o agente e o humano escrevem
old_obs = '''        summary = self._valid_text(summary, "summary")
        refs = self._evidence_refs(evidence_refs)
'''
new_obs = '''        summary = _secret_scrub_x86.scrub_text(self._valid_text(summary, "summary"))
        refs = sorted({_secret_scrub_x86.scrub_text(r) for r in self._evidence_refs(evidence_refs)})  # P-X86
'''
assert src.count(old_obs) == 1
src = src.replace(old_obs, new_obs)
old_rev = '''        reason = self._valid_text(reason, "reason", 2000)
'''
new_rev = '''        reason = _secret_scrub_x86.scrub_text(self._valid_text(reason, "reason", 2000))  # P-X86
'''
assert src.count(old_rev) == 1
src = src.replace(old_rev, new_rev)

old_imp = "    KnowledgeVisibility,\n    UnifiedKnowledgeCore,\n"
assert src.count(old_imp) == 1
src = src.replace(old_imp, "    KnowledgeState,\n    KnowledgeVisibility,\n    UnifiedKnowledgeCore,\n", 1)
src = src.replace(
    "from .experience import",
    "from . import secret_scrub as _secret_scrub_x86  # P-X86 (requer P-U85)\nfrom .experience import", 1,
)
open(path, "w", encoding="utf-8").write(src)
print("ok", path)
