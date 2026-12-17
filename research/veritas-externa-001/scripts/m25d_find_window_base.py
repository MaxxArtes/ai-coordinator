"""DUET-025 · a mesma janela em main e alpha.2 (find() sem camada de confiança).
V1: N versões de 'k1' (v0..vN-1, a última é a atual) -> find('k1', limit=20) devolve a atual?
V2: 1 entrada 'k1' + N entradas novas de outros assuntos -> find('k1') ainda a encontra?
Uso: PYTHONPATH=<arvore>/src python3 -P m25d_find_window_base.py ROTULO OUT.json"""
import inspect, itertools, json, sqlite3, sys
from ai_coordinator import knowledge as K
P = K.KnowledgePrincipal("ag", "agent", frozenset({"P1"}))
def core():
    tick = itertools.count(); c = sqlite3.connect(":memory:"); c.row_factory = sqlite3.Row
    kw = {"clock": lambda: f"2026-12-17T00:00:00.{next(tick):09d}Z"} if "clock" in inspect.signature(K.UnifiedKnowledgeCore).parameters else {}
    if "default_trust" in inspect.signature(K.UnifiedKnowledgeCore).parameters: kw["default_trust"] = K.KnowledgeTrust.LEGACY
    return K.UnifiedKnowledgeCore(c, **kw)
def cap(kc, text): return kc.capture(P, "P1", K.KnowledgeKind.OBSERVATION, text, visibility=K.KnowledgeVisibility.PROJECT_SHARED)
res = {"tree": sys.argv[1]}
for n in (10, 20, 21, 100, 999, 1000, 1001):
    kc = core()
    for v in range(n): cap(kc, f"k1 vale v{v}")
    got = [e["content"] for e in kc.find(P, query="k1", project_id="P1", limit=20)]
    kc2 = core(); cap(kc2, "k1 vale atual")
    for j in range(n): cap(kc2, f"assunto z{j}")
    got2 = [e["content"] for e in kc2.find(P, query="k1", project_id="P1", limit=20)]
    res[n] = {"V1_current_returned": f"k1 vale v{n-1}" in got, "V1_first": got[0] if got else None, "V2_found": bool(got2)}
print(json.dumps(res)); open(sys.argv[2], "w").write(json.dumps(res))
