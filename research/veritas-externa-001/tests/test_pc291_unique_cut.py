"""P-C29.1: o corte do objetivo em active_tasks_omitted é único entre as tarefas ativas (DUET-033).
PYTHONPATH=<arvore com P-C29 + P-C29.1>/src."""
import tempfile, time
import pytest

SHARED = "Corrigir o relatório mensal consolidado de vendas por filial no painel comercial e conferir a carga noturna, filial "

@pytest.fixture()
def coord(monkeypatch):
    monkeypatch.setenv("AI_COORDINATOR_HOME", tempfile.mkdtemp())
    monkeypatch.delenv("AI_COORDINATOR_ROLE", raising=False)
    from ai_coordinator.api import Coordinator
    with Coordinator() as c:
        yield c, tempfile.mkdtemp()

def _match(b, g):
    out = []
    for t in list(b["active_tasks"]) + list(b.get("active_tasks_omitted", [])):
        lg = t["goal"]
        if lg == g or (lg.endswith("...") and g.startswith(lg[:-3])):
            out.append(t["id"])
    return out

def test_shared_prefix_each_goal_matches_one_task(coord):
    c, proj = coord; truth = {}
    for i in range(20):
        truth[c.new_task(proj, f"{SHARED}{i:02d}")["id"]] = f"{SHARED}{i:02d}"; time.sleep(0.001)
    b = c.bootstrap(proj)
    for tid, g in truth.items():
        assert _match(b, g) == [tid], g

def test_short_or_distinct_goals_keep_80_cut(coord):
    c, proj = coord
    for i in range(10):
        c.new_task(proj, f"{i:02d} " + "x" * 200); time.sleep(0.001)
    b = c.bootstrap(proj)
    assert all(len(t["goal"]) == 83 for t in b["active_tasks_omitted"])

def test_goal_that_is_prefix_of_another_shown_whole(coord):
    c, proj = coord
    base = "y" * 120
    c.new_task(proj, base); time.sleep(0.001)
    for i in range(8):
        c.new_task(proj, base + f" parte {i}"); time.sleep(0.001)
    b = c.bootstrap(proj)
    omitted = b["active_tasks_omitted"]
    assert len(omitted) == 1 and omitted[0]["goal"] == base

def test_cut_never_longer_than_goal_plus_marker(coord):
    c, proj = coord
    for i in range(30):
        c.new_task(proj, f"{SHARED}{i:02d} " + "z" * 50); time.sleep(0.001)
    b = c.bootstrap(proj)
    for t in b["active_tasks_omitted"]:
        assert len(t["goal"]) <= len(SHARED) + 2 + 1 + 3

def test_random_goals_match_brute_force():
    """Comparação com força bruta: para objetivos aleatórios de alfabeto pequeno (muitos prefixos comuns),
    o corte é o menor >= 80 que não é começo de nenhum outro objetivo distinto (ou o objetivo inteiro)."""
    import random
    from ai_coordinator.storage import _unique_cut
    rnd = random.Random(7)
    for _ in range(300):
        goals = ["".join(rnd.choice("ab") for _ in range(rnd.randint(60, 110))) for _ in range(rnd.randint(1, 25))]
        ordered = sorted(goals)
        for g in goals:
            got = _unique_cut(g, ordered)
            rivals = [o for o in goals if o != g]
            if len(g) <= 80:
                assert got == g; continue
            cut = 80
            while cut < len(g) and any(o.startswith(g[:cut]) for o in rivals):
                cut += 1
            assert got == (g if cut >= len(g) else g[:cut] + "...")
