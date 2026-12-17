"""DUET-045 differential check: the same seeded corpus and queries in one tree; dump
(content, score) per query so two trees can be compared. Usage (PYTHONPATH=<tree>/src):
d45_differential.py OUT.json SEED N_ENTRIES N_QUERIES [CAP]; CAP lowers _FTS_RARE_CAP so the
frequent-word and deferred-switch paths also run (ignored by trees without the index)."""
import itertools, json, random, sqlite3, sys
from ai_coordinator import knowledge as K
out, seed, n, nq = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
if len(sys.argv) > 5 and hasattr(K, "_FTS_RARE_CAP"):
    K._FTS_RARE_CAP = int(sys.argv[5])
tick = itertools.count()
K._now = lambda: f"2026-12-17T00:00:00.{next(tick):012d}+00:00"
P = K.KnowledgePrincipal("ag", "agent", frozenset({"P1"}))
SH = K.KnowledgeVisibility.PROJECT_SHARED
rnd = random.Random(seed)
words = ["deploy", "Deploy", "DEPLOY", "falha", "Falha_critica", "falha_critica", "café", "cafe", "CAFÉ",
         "Straße", "strasse", "STRASSE", "ﬁle", "file", "K", "k", "İstanbul", "istanbul", "naïve", "naive",
         "x2", "2x", "v1.2", "token-limit", "token", "limit", "it's", "its", "東京", "データ", "ok👍", "ok",
         "ΣΊΣΥΦΟΣ", "σίσυφος", "ǅemal", "džemal", "ﬀ", "ff", "œuvre", "oeuvre", "_x", "x_", "a__b", "a", "b",
         "ação", "Ação", "AÇÃO", "decisão", "DECISÃO", "ÿ", "Ø", "ø", "µ", "ª", "acao", "a\u0303o"]
safe = [w for w in words if all(ch.isascii() or "\u00c0" <= ch <= "\u00ff" and ch not in "\u00d7\u00df\u00f7" for ch in w)]
if len(sys.argv) > 6 and sys.argv[6] == "mostlysafe":  # 97% of words from the safe set, so the index excludes rows
    pick = lambda: rnd.choice(safe) if rnd.random() < 0.97 else rnd.choice(words)
else:
    pick = lambda: rnd.choice(words)
c = sqlite3.connect(":memory:"); c.row_factory = sqlite3.Row
kc = K.UnifiedKnowledgeCore(c)
for i in range(n):
    text = " ".join(pick() for _ in range(rnd.randint(1, 6))) + f" n{i}"
    tags = [pick() for _ in range(rnd.randint(0, 2))]
    kc.capture(P, "P1", K.KnowledgeKind.OBSERVATION, text, visibility=SH, tags=tags)
res = []
for q in range(nq):
    query = " ".join(pick() for _ in range(rnd.randint(1, 3)))
    got = kc.find(P, query=query, project_id="P1", limit=rnd.choice([1, 5, 20, 100]))
    res.append({"q": query, "r": [[e["content"], round(e["relevance_score"], 6)] for e in got]})
open(out, "w").write(json.dumps(res, ensure_ascii=False))
