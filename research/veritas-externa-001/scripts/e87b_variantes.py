"""DUET-087: custo de cada variante do P-V87 para clientes que só falam por texto (codex, agy).

Uso: python3 -I e87b_variantes.py <raiz> [rotulo]  -> uma linha JSON por caso.
Cota real chega como primeira linha livre ("Worker exit=1: ..."). Mede o escopo do bloqueio
e quantos outros modelos do mesmo cliente seguem elegíveis (cada um custa uma chamada perdida).
"""
import json, sqlite3, sys
root = sys.argv[1]; rot = sys.argv[2] if len(sys.argv) > 2 else root.rstrip("/").split("/")[-1]
sys.path.insert(0, root + "/src")
from ai_coordinator import runtime  # noqa: E402
from ai_coordinator.availability import Health  # noqa: E402
CASOS = [
    ("Q1", "codex", ["gpt-a", "gpt-b", "gpt-c"], "ERROR: You've hit your usage limit. quota exceeded for account"),
    ("Q2", "agy", ["agy-a", "agy-b"], "Error: usage limit reached for this account"),
    ("Q3", "codex", ["gpt-a", "gpt-b", "gpt-c"], "ERROR: unexpected status 401 Unauthorized: invalid api key"),
]
for cid, client, modelos, stderr in CASOS:
    msg, ra = runtime.safe_message("", stderr, 1)
    h = Health(sqlite3.connect(":memory:"))
    r = h.record(client, modelos[0], False, msg, at=1000.0, retry_after=ra)
    outros = sum(1 for m in modelos[1:] if h.eligible((client, m), at=1001.0)[0])
    print(json.dumps({"arvore": rot, "caso": cid, "cliente": client, "escopo": r["key"].split("|")[0],
                      "cooldown_s": round(r["retry_at"] - 1000.0), "outros_modelos_elegiveis": outros,
                      "de": len(modelos) - 1}, ensure_ascii=False))
