"""P-N102: a troca para busca verificada passa a contar todas as entradas ativas, não só as que o supervisor lê,
e o limite max_vanish_ratio só aceita número real finito entre 0 e 1.
Uso: python3 -I -B apply_n102.py <árvore>"""
import sys
p = sys.argv[1] + "/src/ai_coordinator/knowledge_migration.py"
s = open(p, encoding="utf-8").read()
def rep(a, b):
    global s
    assert s.count(a) == 1, a[:70]
    s = s.replace(a, b)
rep("import hashlib\nimport json\nimport os\n", "import hashlib\nimport json\nimport math\nimport os\n")
rep('''    # -- 2. plan ------------------------------------------------------------''',
'''    def _global_vanish(self) -> Dict[str, Any]:
        """P-N102: the switch is global, so its threshold counts every active entry in the
        database (all projects and private human entries), not only what the caller reads.
        Only counts leave this method: no ids or content of unreadable entries."""
        rows = self.db.execute(
            "SELECT * FROM knowledge_entries WHERE state NOT IN (?,?,?) ORDER BY created_at, id",
            list(self.core._INACTIVE_STATES)).fetchall()
        recs = [self.core._decode(r) for r in rows]
        validity = self.core._rows_by_entry("knowledge_validity", [r["id"] for r in recs])
        now = self.core._clock()
        served = vanish = 0
        for rec in recs:
            if rec["nature"] == KnowledgeNature.SPECULATIVE_DRAFT:
                continue
            served += 1
            if rec["evidence_level"] in KnowledgeTrust.TRUSTED_EVIDENCE and \\
                    self.core._trust_verdict(rec, now, None, validity.get(rec["id"])) != "trusted":
                vanish += 1
        return {"served": served, "would_vanish": vanish, "vanish_ratio": (vanish / served) if served else 0.0}

    # -- 2. plan ------------------------------------------------------------''')
rep('''        _require_supervisor(principal)
        inv = self.inventory(principal)
        if inv["vanish_ratio"] > max_vanish_ratio and not force:
            return {"switched": False, "reason": "vanish_ratio_above_threshold", "inventory": inv}
        self.core.set_default_trust(principal, KnowledgeTrust.VERIFIED, detail={
            "vanish_ratio": inv["vanish_ratio"], "would_vanish": len(inv["would_vanish"]), "forced": force})
        return {"switched": True, "inventory": inv}''',
'''        _require_supervisor(principal)
        if isinstance(max_vanish_ratio, bool) or not isinstance(max_vanish_ratio, (int, float)) \\
                or not math.isfinite(max_vanish_ratio) or not 0.0 <= max_vanish_ratio <= 1.0:
            raise ValueError("max_vanish_ratio deve ser numero entre 0 e 1")
        inv = self.inventory(principal)
        glob = self._global_vanish()
        if glob["vanish_ratio"] > max_vanish_ratio and not force:
            return {"switched": False, "reason": "vanish_ratio_above_threshold", "inventory": inv, "global": glob}
        self.core.set_default_trust(principal, KnowledgeTrust.VERIFIED, detail={
            "vanish_ratio": glob["vanish_ratio"], "would_vanish": glob["would_vanish"],
            "would_vanish_readable": len(inv["would_vanish"]), "forced": force})
        return {"switched": True, "inventory": inv, "global": glob}''')
open(p, "w", encoding="utf-8").write(s)
print("P-N102 aplicado em", p)
