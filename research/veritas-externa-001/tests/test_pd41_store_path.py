"""P-D41 (sobre P-D17 integrado): arrendamento também no caminho de duas etapas do Store para EXTERNAL.
PYTHONPATH=<arvore>/src. Sem P-D41 os testes de comportamento falham (controle negativo)."""
import os, random, sys, tempfile
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
os.environ["AI_COORDINATOR_EXTERNAL_RECONCILE"] = "1"
from ai_coordinator import Store
from ai_coordinator.resource_ledger import ResourceAction, ResourceLedgerError, ResourceState, ResourceType

@pytest.fixture
def two():
    with tempfile.TemporaryDirectory() as td:
        proj = Path(td) / "proj"; proj.mkdir()
        a = Store(Path(td) / "data"); a.new(proj, "pd41")
        tid = a.db.execute("SELECT id FROM tasks").fetchone()[0]
        b = Store(Path(td) / "data")
        r = a.record_resource_intent(task_id=tid, plan_revision=1, resource_type=ResourceType.EXTERNAL,
                                     raw_id="pay://k1", action=ResourceAction.CALL, idempotency_key="k1")
        a.confirm_resource_applied(r.id)
        yield a, b, r
        a.db.close(); b.db.close()

def test_second_owner_cannot_prepare_while_first_holds(two):
    a, b, r = two
    a.prepare_resource_compensation(r.id, owner="A")
    with pytest.raises(ResourceLedgerError):
        b.prepare_resource_compensation(r.id, owner="B")

def test_second_owner_cannot_apply_while_first_holds(two):
    a, b, r = two
    a.prepare_resource_compensation(r.id, owner="A")
    with pytest.raises(ResourceLedgerError):
        b.apply_resource_compensation_step(r.id, owner="B")
    assert a.apply_resource_compensation_step(r.id, owner="A").status == ResourceState.COMPENSATED
    assert b.prepare_resource_compensation(r.id, owner="B").status == ResourceState.COMPENSATED
    assert b.apply_resource_compensation_step(r.id, owner="B").status == ResourceState.COMPENSATED

def test_expired_lease_can_be_taken(two):
    a, b, r = two
    a.prepare_resource_compensation(r.id, owner="A", lease_s=0.0)
    assert b.prepare_resource_compensation(r.id, owner="B").status == ResourceState.COMPENSATION_PENDING

def test_four_processes_store_path_no_duplicates():
    import d40_pd17_integrated as d40
    with tempfile.TemporaryDirectory() as td:
        res = d40.d.s3_concurrent(td, random.Random(11), 60, "baseline", idem=False, procs=4, api=True)
    assert res["duplicate_effects"] == 0 and res["state_regressions"] == 0
