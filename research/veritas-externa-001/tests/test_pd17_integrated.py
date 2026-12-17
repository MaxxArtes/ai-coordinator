"""P-D17 integrado ao código real (external_reconcile + resource_ledger). PYTHONPATH=<arvore>/src.
Na árvore sem o patch (D-reconcile-v2), os testes de comportamento falham (controle negativo)."""
import os, random, sys, tempfile
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
os.environ["AI_COORDINATOR_EXTERNAL_RECONCILE"] = "1"
from ai_coordinator import Store
from ai_coordinator import external_reconcile as X
from ai_coordinator.resource_ledger import ResourceAction, ResourceLedgerError, ResourceState, ResourceType

class Dest:
    def __init__(self, lag_calls=0, idempotent=False):
        self.effects, self.comps, self.lag, self.seen, self.idem = set(), {}, lag_calls, {}, idempotent
    def compensate(self, k):
        if self.idem and self.comps.get(k): return
        self.comps[k] = self.comps.get(k, 0) + 1
    def is_comp(self, k):
        if not self.comps.get(k): return False
        self.seen[k] = self.seen.get(k, 0) + 1
        return self.seen[k] > self.lag

@pytest.fixture
def env():
    with tempfile.TemporaryDirectory() as td:
        proj = Path(td) / "proj"; proj.mkdir()
        s = Store(Path(td) / "data"); s.new(proj, "pd17")
        tid = s.db.execute("SELECT id FROM tasks").fetchone()[0]
        s.data_dir = Path(td) / "data"
        yield s, tid
        s.db.close()

def applied(s, tid, key):
    with s.transaction():
        r = s.resource_ledger.record_intent(tid, 1, ResourceType.EXTERNAL, f"pay://{key}", ResourceAction.CALL, key)
        s.resource_ledger.confirm_applied(r.id)
    return r

def comp(s, rid, d, **kw):
    return X.compensate_external(s.resource_ledger, rid, d.compensate, d.is_comp, **kw)

def test_late_ack_cannot_undo_compensation(env):
    s, tid = env; d = Dest(); r = applied(s, tid, "k1")
    assert comp(s, r.id, d) == ResourceState.COMPENSATED
    with pytest.raises(ResourceLedgerError):
        with s.transaction():
            s.resource_ledger.confirm_applied(r.id)
    assert s.resource_ledger.list_resources(tid)[0].status == ResourceState.COMPENSATED

def test_intent_refused_after_complete_but_replay_returns_existing(env):
    s, tid = env; r = applied(s, tid, "k1")
    s.db.execute("UPDATE tasks SET status='complete' WHERE id=?", (tid,)); s.db.commit()
    with pytest.raises(ResourceLedgerError):
        with s.transaction():
            s.resource_ledger.record_intent(tid, 1, ResourceType.EXTERNAL, "pay://k2", ResourceAction.CALL, "k2")
    with s.transaction():
        again = s.resource_ledger.record_intent(tid, 1, ResourceType.EXTERNAL, "pay://k1", ResourceAction.CALL, "k1")
    assert again.id == r.id

def test_retry_inside_window_does_not_resend(env):
    s, tid = env; d = Dest(lag_calls=2); r = applied(s, tid, "k1")
    assert comp(s, r.id, d, owner="a") == ResourceState.COMPENSATION_PENDING
    assert comp(s, r.id, d, owner="a") == ResourceState.COMPENSATED
    assert d.comps["k1"] == 1

def test_crash_after_destination_then_restart_no_duplicate(env):
    s, tid = env; d = Dest(); r = applied(s, tid, "k1"); t = [1000.0]
    def dies(k):
        d.compensate(k); raise SystemExit("morreu entre destino e ledger")
    with pytest.raises(SystemExit):
        X.compensate_external(s.resource_ledger, r.id, dies, d.is_comp, owner="a", lease_s=30, clock=lambda: t[0])
    if s.db.in_transaction: s.db.rollback()
    t[0] += 1.0
    assert X.compensate_external(s.resource_ledger, r.id, d.compensate, d.is_comp, owner="b", lease_s=30,
                                 clock=lambda: t[0]) == X.LEASE_BUSY
    t[0] += 60.0
    assert X.compensate_external(s.resource_ledger, r.id, d.compensate, d.is_comp, owner="b", lease_s=30,
                                 clock=lambda: t[0]) == ResourceState.COMPENSATED
    assert d.comps["k1"] == 1

def test_stale_owner_is_fenced_out(env):
    s, tid = env; d = Dest(idempotent=True); r = applied(s, tid, "k1"); t = [1000.0]
    def slow_a(k):
        t[0] += 120.0  # A trava além do arrendamento; B assume e termina
        assert X.compensate_external(s.resource_ledger, r.id, d.compensate, d.is_comp, owner="b",
                                     lease_s=30, clock=lambda: t[0]) == ResourceState.COMPENSATED
        d.compensate(k)
    assert X.compensate_external(s.resource_ledger, r.id, slow_a, d.is_comp, owner="a", lease_s=30,
                                 clock=lambda: t[0]) == X.FENCED_OUT
    ev = [e.to_status for e in s.resource_ledger.get_events(r.id)]
    assert ev.count(ResourceState.COMPENSATED) == 1 and ev[-1] == ResourceState.COMPENSATED

def test_four_real_processes_no_duplicates():
    import d40_pd17_integrated as d40
    with tempfile.TemporaryDirectory() as td:
        r = d40.d.s3_concurrent(td, random.Random(7), 40, "fixed", idem=False, procs=4, api=True)
    assert r["duplicate_effects"] == 0 and r["state_regressions"] == 0
    assert r["after_repass"] == {"compensated": 40}

def test_default_owner_is_per_thread(env):
    import threading
    s, tid = env; d = Dest(idempotent=True); r = applied(s, tid, "k1"); seen = []
    def other():
        s2 = Store(s.data_dir)
        try:
            seen.append(X.compensate_external(s2.resource_ledger, r.id, d.compensate, d.is_comp))
        finally:
            s2.db.close()
    def slow(k):
        th = threading.Thread(target=other); th.start(); th.join(30)
        d.compensate(k)
    assert X.compensate_external(s.resource_ledger, r.id, slow, d.is_comp) == ResourceState.COMPENSATED
    assert seen == [X.LEASE_BUSY]
