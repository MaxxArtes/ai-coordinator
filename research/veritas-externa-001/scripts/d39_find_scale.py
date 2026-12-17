"""DUET-039 · busca por texto do núcleo de conhecimento em escala (main x P-M39).
Relógio do módulo trocado por um contador monotônico (sem empates de created_at).
S1 raro antigo: 1 entrada 'alvo raro' + N-1 de outros assuntos depois -> achada?
S2 versões: N versões 'k1 vale vI' -> a atual (vN-1) vem em 1º?
S3 termo comum: N entradas com 'comum' -> latência e se as 20 mais novas voltam.
S4 consulta vazia: as 20 mais novas voltam?
S5 raro com 'tag': alvo só na tag.
Uso: PYTHONPATH=<arvore>/src python3 -P d39_find_scale.py ROTULO OUT.json N1,N2,..."""
import itertools, json, sqlite3, statistics, sys, time
from ai_coordinator import knowledge as K
tick = itertools.count()
K._now = lambda: f"2026-12-17T00:00:00.{next(tick):012d}+00:00"
P = K.KnowledgePrincipal("ag", "agent", frozenset({"P1"}))
SH = K.KnowledgeVisibility.PROJECT_SHARED
def core():
    c = sqlite3.connect(":memory:"); c.row_factory = sqlite3.Row
    return K.UnifiedKnowledgeCore(c)
def cap(kc, text, tags=()):
    return kc.capture(P, "P1", K.KnowledgeKind.OBSERVATION, text, visibility=SH, tags=list(tags))
def timed(fn, reps=7):
    ts = []
    for _ in range(reps):
        t = time.perf_counter(); out = fn(); ts.append((time.perf_counter() - t) * 1e3)
    return out, round(statistics.median(ts), 2)
label, outp, ns = sys.argv[1], sys.argv[2], [int(x) for x in sys.argv[3].split(",")]
res = {"tree": label, "rows": {}}
for n in ns:
    row = {}
    kc = core(); cap(kc, "alvo raro registrado"); cap(kc, "outro", tags=["etiquetaunica"])
    for j in range(n - 2): cap(kc, f"assunto z{j} comum")
    got, ms = timed(lambda: kc.find(P, query="raro", project_id="P1", limit=20))
    row["S1_rare_old_found"] = any("alvo raro" in e["content"] for e in got); row["S1_ms"] = ms
    got, ms = timed(lambda: kc.find(P, query="etiquetaunica", project_id="P1", limit=20))
    row["S5_tag_found"] = bool(got); row["S5_ms"] = ms
    got, ms = timed(lambda: kc.find(P, query="comum", project_id="P1", limit=20))
    want = [f"assunto z{j} comum" for j in range(n - 3, n - 23, -1)]
    row["S3_newest20"] = [e["content"] for e in got] == want; row["S3_ms"] = ms
    got, ms = timed(lambda: kc.find(P, query="", project_id="P1", limit=20))
    row["S4_newest20"] = [e["content"] for e in got] == want; row["S4_ms"] = ms
    kc2 = core(); t0 = time.perf_counter()
    for v in range(n): cap(kc2, f"k1 vale v{v}")
    row["capture_us"] = round((time.perf_counter() - t0) / n * 1e6, 1)
    got, ms = timed(lambda: kc2.find(P, query="k1", project_id="P1", limit=20))
    row["S2_current_first"] = bool(got) and got[0]["content"] == f"k1 vale v{n-1}"
    row["S2_current_in_top20"] = any(e["content"] == f"k1 vale v{n-1}" for e in got); row["S2_ms"] = ms
    res["rows"][n] = row; print(n, row, flush=True)
open(outp, "w").write(json.dumps(res, indent=1))
