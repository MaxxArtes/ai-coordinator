"""DUET-040: os ataques de DUET-017 contra o código REAL com P-D17 (external_reconcile + resource_ledger).
Modos (escolhidos por --variant do d17):
  baseline em árvore sem patch  -> referência (D-reconcile-v2)
  baseline em árvore com patch  -> chamadores sem mudança (dono padrão = processo:thread, arrendamento 30 s)
  fixed    em árvore com patch  -> compensate_external real com dono explícito e arrendamento do cenário
S6 é trocado por S6x: confirmação tardia, intenção após tarefa 'complete' e repetição de chave existente.
Uso: PYTHONPATH=<arvore>/src AI_COORDINATOR_EXTERNAL_RECONCILE=1 python3 -P d40_pd17_integrated.py --seed 1 --n 120 --variant ..."""
import os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("AI_COORDINATOR_EXTERNAL_RECONCILE", "1")
import inspect
import d17_reconcile_adversarial as d
from ai_coordinator.external_reconcile import compensate_external as real
from ai_coordinator.resource_ledger import ResourceLedgerError, ResourceState, ResourceType, ResourceAction
PATCHED = "owner" in inspect.signature(real).parameters

def fx(store, rid, dest, owner, lease_s=5.0, authorized=False):
    return real(store.resource_ledger, rid, dest.compensate, dest.is_comp, authorized,
                owner=owner, lease_s=lease_s, resend_after_s=max(dest.lag * 3, 0.5))

def gc(store, rid):
    try:
        with store.transaction():
            return store.resource_ledger.confirm_applied(rid).status
    except ResourceLedgerError:
        return "refused"

def s6x(root, rng, n, variant):
    s, tid = d.mkstore(root); dest = d.Dest(Path(root) / "dest.db", idempotent=True)
    recs = d.intents(s, tid, n, "st")
    with s.transaction():
        for r in recs:
            s.resource_ledger.confirm_applied(r.id); dest.apply(r.idempotency_key)
    for r in recs:
        if variant == "baseline":
            real(s.resource_ledger, r.id, dest.compensate, dest.is_comp)
        else:
            fx(s, r.id, dest, "r1")
        if s.db.in_transaction: s.db.commit()
    regress = refused = 0
    for r in recs:
        st = gc(s, r.id)
        regress += st == ResourceState.APPLIED; refused += st == "refused"
    s.db.execute("UPDATE tasks SET status='complete' WHERE id=?", (tid,)); s.db.commit()
    try:
        with s.transaction():
            s.resource_ledger.record_intent(tid, 1, ResourceType.EXTERNAL, "pay://after", ResourceAction.CALL, "after-complete")
        after = "accepted"
    except ResourceLedgerError:
        after = "refused"
    try:
        with s.transaction():
            got = s.resource_ledger.record_intent(tid, 1, ResourceType.EXTERNAL, f"pay://{recs[0].idempotency_key}",
                                                  ResourceAction.CALL, recs[0].idempotency_key)
        replay = "returned_existing" if got.id == recs[0].id else "new_record"
    except ResourceLedgerError:
        replay = "refused"
    return dict(confirm_regressions=regress, late_confirms_refused=refused, intent_after_complete=after,
                replay_existing_key=replay)

d.fixed_compensate = fx; d.guarded_confirm = gc; d.s6_state_and_scope = s6x
if __name__ == "__main__":
    sys.stderr.write(f"patched_tree={PATCHED}\n")
    d.main()
