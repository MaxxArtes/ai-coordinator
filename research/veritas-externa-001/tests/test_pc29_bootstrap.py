"""P-C29: bootstrap diz quantas tarefas ativas existem e lista as que ficaram de fora. PYTHONPATH=<arvore com P-C29>/src."""
import os, tempfile, time
import pytest

@pytest.fixture()
def coord(monkeypatch):
    monkeypatch.setenv("AI_COORDINATOR_HOME", tempfile.mkdtemp())
    monkeypatch.delenv("AI_COORDINATOR_ROLE", raising=False)
    from ai_coordinator.api import Coordinator
    with Coordinator() as c:
        yield c, tempfile.mkdtemp()

def _make(c, proj, n):
    ids = []
    for i in range(n):
        ids.append(c.new_task(proj, f"trabalho {i}")["id"]); time.sleep(0.001)
    return ids

def test_no_new_keys_when_nothing_hidden(coord):
    c, proj = coord; _make(c, proj, 8)
    b = c.bootstrap(proj)
    assert len(b["active_tasks"]) == 8
    assert not {"active_tasks_total", "active_tasks_omitted", "active_tasks_omitted_beyond_cap"} & set(b)

def test_hidden_tasks_listed(coord):
    c, proj = coord; ids = _make(c, proj, 12)
    b = c.bootstrap(proj)
    shown = {t["id"] for t in b["active_tasks"]}; omitted = {t["id"] for t in b["active_tasks_omitted"]}
    assert b["active_tasks_total"] == 12 and len(shown) == 8 and len(omitted) == 4
    assert shown | omitted == set(ids) and not shown & omitted
    assert "active_tasks_omitted_beyond_cap" not in b

def test_cap_and_count_beyond_it(coord):
    c, proj = coord; _make(c, proj, 70)
    b = c.bootstrap(proj)
    assert b["active_tasks_total"] == 70 and len(b["active_tasks_omitted"]) == 50
    assert b["active_tasks_omitted_beyond_cap"] == 12

def test_completed_tasks_not_counted(coord):
    c, proj = coord; ids = _make(c, proj, 10)
    for tid in ids[:3]:
        t = c.resume(tid)["task"]; c.checkpoint(tid, t["revision"], {"summary": "feito"}, status="complete")
    b = c.bootstrap(proj)
    assert "active_tasks_total" not in b and len(b["active_tasks"]) == 7

def test_long_goal_cut(coord):
    c, proj = coord
    for i in range(9):
        c.new_task(proj, f"{i} " + "g" * 300); time.sleep(0.001)
    b = c.bootstrap(proj)
    assert all(len(t["goal"]) <= 83 for t in b["active_tasks_omitted"])

def test_worker_still_refused(coord, monkeypatch):
    c, proj = coord; _make(c, proj, 9)
    monkeypatch.setenv("AI_COORDINATOR_ROLE", "worker")
    with pytest.raises(ValueError):
        c.bootstrap(proj)
