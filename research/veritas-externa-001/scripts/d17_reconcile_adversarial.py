"""DUET-017: condições adversariais para D-reconcile-v2 (PROBATIO 002) sobre o ResourceLedger real.
Destino externo simulado em SQLite compartilhado (processos reais). Mede compensações duplicadas,
efeitos órfãos, estados finais errados e regressões de estado. Uso:
  PYTHONPATH=<arvore>/src python3 -P d17_reconcile_adversarial.py --seed 1 --n 120 --variant baseline|fixed
"""
from __future__ import annotations
import argparse, json, multiprocessing as mp, os, random, sqlite3, sys, tempfile, time, uuid
from pathlib import Path

from ai_coordinator import Store
from ai_coordinator.external_reconcile import compensate_external, resolve_uncertain_external
from ai_coordinator.resource_ledger import ResourceAction, ResourceState, ResourceType

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


# ---------------------------------------------------------------- destino simulado
class Dest:
    """Destino externo (ex.: API de pagamentos). idempotent: compensar 2x tem efeito 1x.
    tombstone: aplicar depois de compensado é recusado. lag: leitura de is_compensated atrasada."""
    def __init__(self, path, idempotent=False, tombstone=False, lag=0.0, latency=0.0):
        self.path, self.idem, self.tomb, self.lag, self.lat = str(path), idempotent, tombstone, lag, latency
        self.c = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        self.c.execute("PRAGMA journal_mode=WAL")
        self.c.executescript("""CREATE TABLE IF NOT EXISTS eff(k TEXT PRIMARY KEY, n INTEGER);
            CREATE TABLE IF NOT EXISTS comp(k TEXT PRIMARY KEY, n INTEGER, t REAL);
            CREATE TABLE IF NOT EXISTS tomb(k TEXT PRIMARY KEY);""")

    def apply(self, k):
        if self.tomb and self.c.execute("SELECT 1 FROM tomb WHERE k=?", (k,)).fetchone():
            return False
        self.c.execute("INSERT INTO eff VALUES(?,1) ON CONFLICT(k) DO UPDATE SET n=n+1", (k,))
        return True

    def has(self, k):
        r = self.c.execute("SELECT n FROM eff WHERE k=?", (k,)).fetchone()
        return bool(r and r[0] > 0)

    def compensate(self, k):
        if self.lat: time.sleep(self.lat)
        if self.idem:
            self.c.execute("INSERT OR IGNORE INTO comp VALUES(?,1,?)", (k, time.time()))
        else:
            self.c.execute("INSERT INTO comp VALUES(?,1,?) ON CONFLICT(k) DO UPDATE SET n=n+1", (k, time.time()))
        if self.tomb:
            self.c.execute("INSERT OR IGNORE INTO tomb VALUES(?)", (k,))

    def is_comp(self, k):
        if self.lat: time.sleep(self.lat)
        r = self.c.execute("SELECT t FROM comp WHERE k=?", (k,)).fetchone()
        return bool(r and time.time() - r[0] >= self.lag)

    def comp_count(self, k):
        r = self.c.execute("SELECT n FROM comp WHERE k=?", (k,)).fetchone()
        return r[0] if r else 0


# ---------------------------------------------------------------- correção proposta (isolada)
def fixed_compensate(store, rid, dest, owner, lease_s=5.0, authorized=False):
    """Correção P-D17 (protótipo isolado, fora do Core):
    1) arrendamento com ficha de cerca (fencing) em tabela própria, tomado por UPDATE atômico;
    2) verificar antes de agir: se o destino já mostra a compensação, não chama de novo;
    3) registra 'compensation_sent' antes de chamar; em nova tentativa só confia em is_comp (sem reenvio
       cego) até o prazo de visibilidade expirar;
    4) só grava COMPENSATED se a ficha ainda for a vigente."""
    db = store.db
    db.execute("CREATE TABLE IF NOT EXISTS d17_lease(rid TEXT PRIMARY KEY, owner TEXT, token INTEGER, exp REAL, sent REAL)")
    db.commit()
    with store.transaction():
        row = db.execute("SELECT owner, token, exp, sent FROM d17_lease WHERE rid=?", (rid,)).fetchone()
        now = time.time()
        if row and row[2] > now and row[0] != owner:
            return "lease_busy"
        token = (row[1] + 1) if row else 1
        sent = row[3] if row else None
        db.execute("INSERT INTO d17_lease VALUES(?,?,?,?,?) ON CONFLICT(rid) DO UPDATE SET owner=?, token=?, exp=?",
                   (rid, owner, token, now + lease_s, sent, owner, token, now + lease_s))
        rec = store.resource_ledger.prepare_compensation(rid, authorized=authorized)
    if rec.status == ResourceState.COMPENSATED:
        return rec.status
    k = rec.idempotency_key
    if not dest.is_comp(k):
        if sent is None or (time.time() - sent) > max(dest.lag * 3, 0.5):
            with store.transaction():
                db.execute("UPDATE d17_lease SET sent=? WHERE rid=? AND token=?", (time.time(), rid, token))
            dest.compensate(k)
        ok = dest.is_comp(k)
    else:
        ok = True
    if not ok:
        return ResourceState.COMPENSATION_PENDING
    with store.transaction():
        cur = db.execute("SELECT token FROM d17_lease WHERE rid=?", (rid,)).fetchone()
        if not cur or cur[0] != token:
            return "fenced_out"
        st = store.resource_ledger.apply_compensation_step(rid, authorized=authorized).status
        db.execute("UPDATE d17_lease SET exp=0 WHERE rid=?", (rid,))
    return st


def guarded_confirm(store, rid):
    """Correção P-D17b: confirm_applied com pré-condição de estado (só de INTENT_RECORDED/UNCERTAIN/APPLIED)."""
    with store.transaction():
        st = store.db.execute("SELECT status FROM resource_ledger WHERE id=?", (rid,)).fetchone()[0]
        if st not in (ResourceState.INTENT_RECORDED, ResourceState.UNCERTAIN, ResourceState.APPLIED):
            return "refused:" + st
        return store.resource_ledger.confirm_applied(rid).status


# ---------------------------------------------------------------- ambiente
def mkstore(root):
    proj = Path(root) / "proj"; proj.mkdir(exist_ok=True)
    s = Store(Path(root) / "data")
    if not s.db.execute("SELECT 1 FROM tasks").fetchone():
        s.new(proj, "d17")
    tid = s.db.execute("SELECT id FROM tasks").fetchone()[0]
    return s, tid


def intents(s, tid, n, prefix):
    out = []
    with s.transaction():
        for i in range(n):
            k = f"{prefix}-{i:04d}"
            out.append(s.resource_ledger.record_intent(tid, 1, ResourceType.EXTERNAL, f"pay://{k}", ResourceAction.CALL, k))
    return out


# ---------------------------------------------------------------- cenários
def s1_ack_loss(root, rng, n, variant, byz=0.0):
    """Efeito aplicado no destino, ACK perdido (sem confirm). Reconciliação deve achar o efeito.
    byz: fração de chaves em que o destino 'mente' que tem o efeito (destino desatualizado/bizantino)."""
    s, tid = mkstore(root); d = Dest(Path(root) / "dest.db")
    recs = intents(s, tid, n, "ack")
    truth = {}
    for r in recs:
        applied = rng.random() < 0.5
        if applied: d.apply(r.idempotency_key)
        truth[r.idempotency_key] = applied
    lie = {r.idempotency_key for r in recs if not truth[r.idempotency_key] and rng.random() < byz}
    has = (lambda k: True if k in lie else d.has(k))
    with s.transaction():
        s.resource_ledger.reconcile_resources(tid)
        st = resolve_uncertain_external(s.resource_ledger, tid, has)
    wrong_applied = sum(1 for r in s.resource_ledger.list_resources(tid)
                        if r.status == ResourceState.APPLIED and not truth[r.idempotency_key])
    missed = sum(1 for r in s.resource_ledger.list_resources(tid)
                 if r.status != ResourceState.APPLIED and truth[r.idempotency_key])
    return dict(confirmed=st["confirmed"], absent=st["absent"], wrong_applied=wrong_applied, missed=missed, lies=len(lie))


def s2_lag_retry(root, rng, n, variant, idem):
    """is_compensated atrasado (réplica): 1ª chamada devolve PENDING; o reconciliador tenta de novo."""
    s, tid = mkstore(root); d = Dest(Path(root) / "dest.db", idempotent=idem, lag=0.03)
    recs = intents(s, tid, n, "lag")
    with s.transaction():
        for r in recs:
            s.resource_ledger.confirm_applied(r.id); d.apply(r.idempotency_key)
    calls = 0
    pending = [r.id for r in recs]
    for attempt in range(6):
        nxt = []
        for rid in pending:
            calls += 1
            if variant == "baseline":
                st = compensate_external(s.resource_ledger, rid, d.compensate, d.is_comp); s.db.commit()
            else:
                st = fixed_compensate(s, rid, d, "r1")
            if st != ResourceState.COMPENSATED: nxt.append(rid)
        pending = nxt
        if not pending: break
        time.sleep(0.012)
    dup = sum(max(0, d.comp_count(r.idempotency_key) - 1) for r in recs)
    return dict(calls=calls, left_pending=len(pending), duplicate_effects=dup)


def _worker_comp(root, rids, variant, owner, idem, barrier, out_q):
    s, tid = mkstore(root); d = Dest(Path(root) / "dest.db", idempotent=idem, latency=0.002)
    barrier.wait()
    res = {}
    for rid in rids:
        try:
            if variant == "baseline":
                st = compensate_external(s.resource_ledger, rid, d.compensate, d.is_comp); s.db.commit()
            elif variant == "baseline_storeapi":
                rec = s.prepare_resource_compensation(rid)
                if rec.status == ResourceState.COMPENSATED:
                    st = rec.status
                else:
                    d.compensate(rec.idempotency_key)
                    st = s.apply_resource_compensation_step(rid).status if d.is_comp(rec.idempotency_key) else "pending"
            else:
                st = fixed_compensate(s, rid, d, owner)
        except Exception as e:
            s.db.rollback() if s.db.in_transaction else None
            st = "err:" + type(e).__name__
        res[st] = res.get(st, 0) + 1
    out_q.put((owner, res))


def s3_concurrent(root, rng, n, variant, idem, procs=2, api=False):
    """Dois reconciliadores (processos reais) compensam o mesmo conjunto ao mesmo tempo."""
    s, tid = mkstore(root); d = Dest(Path(root) / "dest.db", idempotent=idem)
    recs = intents(s, tid, n, "cc")
    with s.transaction():
        for r in recs:
            s.resource_ledger.confirm_applied(r.id); d.apply(r.idempotency_key)
    rids = [r.id for r in recs]
    ctx = mp.get_context("fork"); bar = ctx.Barrier(procs); q = ctx.Queue()
    ps = []
    for i in range(procs):
        order = rids[:]; random.Random(rng.random()).shuffle(order)
        wv = ("baseline_storeapi" if (api and variant == "baseline") else variant)
        p = ctx.Process(target=_worker_comp, args=(root, order, wv, f"r{i}", idem, bar, q)); p.start(); ps.append(p)
    outs = [q.get(timeout=120) for _ in ps]
    for p in ps: p.join(60)
    s2, _ = mkstore(root)
    final = {}
    regress = 0
    for r in s2.resource_ledger.list_resources(tid):
        final[r.status] = final.get(r.status, 0) + 1
        ev = [e.to_status for e in s2.resource_ledger.get_events(r.id)]
        if ResourceState.COMPENSATED in ev and ev.index(ResourceState.COMPENSATED) < len(ev) - 1:
            regress += 1
    dup = sum(max(0, d.comp_count(r.idempotency_key) - 1) for r in recs)
    # leftover pending (fixed: lease_busy) -> one more pass to converge
    left = [r.id for r in s2.resource_ledger.list_resources(tid) if r.status != ResourceState.COMPENSATED]
    for rid in left:
        if variant == "baseline":
            compensate_external(s2.resource_ledger, rid, d.compensate, d.is_comp); s2.db.commit()
        else:
            fixed_compensate(s2, rid, d, "rX", lease_s=0.0)
    final2 = {}
    for r in s2.resource_ledger.list_resources(tid): final2[r.status] = final2.get(r.status, 0) + 1
    dup2 = sum(max(0, d.comp_count(r.idempotency_key) - 1) for r in recs)
    return dict(workers=dict(outs), duplicate_effects=dup, state_regressions=regress, final=final,
                after_repass=final2, duplicate_after_repass=dup2)


def _crash_child(root, rid, variant):
    s, tid = mkstore(root); d = Dest(Path(root) / "dest.db")
    orig = d.compensate
    def comp_then_die(k):
        orig(k); os._exit(9)  # morre depois de o destino executar, antes de o ledger gravar
    d.compensate = comp_then_die
    if variant == "baseline":
        compensate_external(s.resource_ledger, rid, d.compensate, d.is_comp)
    else:
        fixed_compensate(s, rid, d, "crashy", lease_s=0.0)


def s4_crash_mid(root, rng, n, variant, restart_delay=0.0):
    """Processo morre entre a compensação no destino e a gravação no ledger; reinício tenta de novo."""
    s, tid = mkstore(root); d = Dest(Path(root) / "dest.db")
    recs = intents(s, tid, n, "cr")
    with s.transaction():
        for r in recs:
            s.resource_ledger.confirm_applied(r.id); d.apply(r.idempotency_key)
    ctx = mp.get_context("fork")
    for r in recs:
        p = ctx.Process(target=_crash_child, args=(root, r.id, variant)); p.start(); p.join(30)
    time.sleep(restart_delay)
    s2, _ = mkstore(root); d2 = Dest(Path(root) / "dest.db")
    for r in recs:  # reinício
        if variant == "baseline":
            compensate_external(s2.resource_ledger, r.id, d2.compensate, d2.is_comp); s2.db.commit()
        else:
            fixed_compensate(s2, r.id, d2, "restart", lease_s=0.0)
    dup = sum(max(0, d2.comp_count(r.idempotency_key) - 1) for r in recs)
    fin = {}
    for r in s2.resource_ledger.list_resources(tid): fin[r.status] = fin.get(r.status, 0) + 1
    return dict(duplicate_effects=dup, final=fin)


def s5_late_apply(root, rng, n, variant):
    """Entrega atrasada da chamada original chega depois da compensação (reordenação de mensagens)."""
    tomb = variant != "baseline"
    s, tid = mkstore(root); d = Dest(Path(root) / "dest.db", tombstone=tomb, idempotent=tomb)
    recs = intents(s, tid, n, "late")
    with s.transaction():
        s.resource_ledger.reconcile_resources(tid)  # ninguém confirmou: UNCERTAIN
    # destino ainda não recebeu nada; operador decide compensar o incerto
    for r in recs:
        if variant == "baseline":
            compensate_external(s.resource_ledger, r.id, d.compensate, d.is_comp); s.db.commit()
        else:
            fixed_compensate(s, r.id, d, "r1")
    late = 0
    for r in recs:
        if rng.random() < 0.5 and d.apply(r.idempotency_key): late += 1
    orphan = sum(1 for r in s.resource_ledger.list_resources(tid)
                 if r.status == ResourceState.COMPENSATED and d.has(r.idempotency_key))
    return dict(late_delivered_accepted=late, orphan_effects_ledger_says_compensated=orphan)


def s6_state_and_scope(root, rng, n, variant):
    """(a) ACK atrasado chama confirm_applied num registro já COMPENSATED; (b) mesma chave em 2 tarefas;
    (c) intenção registrada para tarefa cancelada; (d) authorized=True sem prova."""
    s, tid = mkstore(root); d = Dest(Path(root) / "dest.db", idempotent=True)
    recs = intents(s, tid, n, "st")
    with s.transaction():
        for r in recs: s.resource_ledger.confirm_applied(r.id); d.apply(r.idempotency_key)
    for r in recs:
        compensate_external(s.resource_ledger, r.id, d.compensate, d.is_comp); s.db.commit()
    regress = 0
    for r in recs:
        if variant == "baseline":
            with s.transaction(): st = s.resource_ledger.confirm_applied(r.id).status
        else:
            st = guarded_confirm(s, r.id)
        if st == ResourceState.APPLIED: regress += 1
    # (b) chave reaproveitada por outra tarefa
    proj2 = Path(root) / "proj2"; proj2.mkdir(exist_ok=True)
    s.new(proj2, "d17-b")
    tid2 = [t for (t,) in s.db.execute("SELECT id FROM tasks") if t != tid][0]
    scope = (lambda t, k: f"{t}:{k}") if variant != "baseline" else (lambda t, k: k)
    d2 = Dest(Path(root) / "dest2.db")
    for i in range(n):
        if rng.random() < 0.5: d2.apply(scope(tid, f"shared-{i}"))
    with s.transaction():
        for i in range(n):
            s.resource_ledger.record_intent(tid2, 1, ResourceType.EXTERNAL, f"pay://b{i}", ResourceAction.CALL, f"shared-{i}")
        s.resource_ledger.reconcile_resources(tid2)
        resolve_uncertain_external(s.resource_ledger, tid2, lambda k: d2.has(scope(tid2, k)))
    cross_confirmed = sum(1 for r in s.resource_ledger.list_resources(tid2) if r.status == ResourceState.APPLIED)
    # (c) tarefa cancelada
    s.db.execute("UPDATE tasks SET status='cancelled' WHERE id=?", (tid2,)); s.db.commit()
    try:
        with s.transaction():
            if variant != "baseline":
                tst = s.db.execute("SELECT status FROM tasks WHERE id=?", (tid2,)).fetchone()[0]
                if tst in ("cancelled", "done", "failed"):
                    raise PermissionError("tarefa encerrada: intencao externa recusada")
            s.resource_ledger.record_intent(tid2, 1, ResourceType.EXTERNAL, "pay://after-cancel", ResourceAction.CALL, "after-cancel")
        after_cancel = "accepted"
    except Exception as e:
        after_cancel = "refused:" + type(e).__name__
    # (d) authorized sem prova
    with s.transaction():
        r = s.resource_ledger.record_intent(tid, 1, ResourceType.EXTERNAL, "pay://irrev", ResourceAction.CALL, "irrev", compensable=False)
        s.resource_ledger.confirm_applied(r.id)
    try:
        st = compensate_external(s.resource_ledger, r.id, d.compensate, d.is_comp, authorized=True); s.db.commit()
        auth = "accepted_bool_only:" + st
    except Exception as e:
        auth = "refused:" + type(e).__name__
    return dict(confirm_regressions=regress, cross_task_wrong_confirms=cross_confirmed,
                intent_after_cancel=after_cancel, authorized_flag=auth)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=1); ap.add_argument("--n", type=int, default=120)
    ap.add_argument("--variant", default="baseline", choices=["baseline", "fixed"])
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    out = dict(seed=a.seed, n=a.n, variant=a.variant)
    scen = {
        "S1_ack_loss": lambda r, g: s1_ack_loss(r, g, a.n, a.variant),
        "S1b_ack_loss_byzantine10": lambda r, g: s1_ack_loss(r, g, a.n, a.variant, byz=0.10),
        "S2_lag_nonidem": lambda r, g: s2_lag_retry(r, g, a.n, a.variant, idem=False),
        "S2_lag_idem": lambda r, g: s2_lag_retry(r, g, a.n, a.variant, idem=True),
        "S3_concurrent_nonidem": lambda r, g: s3_concurrent(r, g, a.n, a.variant, idem=False),
        "S3_concurrent_idem": lambda r, g: s3_concurrent(r, g, a.n, a.variant, idem=True),
        "S3b_concurrent_storeapi_nonidem": lambda r, g: s3_concurrent(r, g, a.n, a.variant, idem=False, api=True),
        "S3c_concurrent_4proc_nonidem": lambda r, g: s3_concurrent(r, g, a.n, a.variant, idem=False, procs=4, api=True),
        "S4_crash_mid": lambda r, g: s4_crash_mid(r, g, max(20, a.n // 4), a.variant),
        "S4b_crash_mid_slow_restart": lambda r, g: s4_crash_mid(r, g, max(20, a.n // 4), a.variant, restart_delay=0.7),
        "S5_late_apply": lambda r, g: s5_late_apply(r, g, a.n, a.variant),
        "S6_state_scope": lambda r, g: s6_state_and_scope(r, g, a.n, a.variant),
    }
    for name, fn in scen.items():
        if a.only and a.only not in name: continue
        with tempfile.TemporaryDirectory() as td:
            t0 = time.perf_counter()
            res = fn(td, random.Random(f"{a.seed}-{name}"))
            res["secs"] = round(time.perf_counter() - t0, 2)
            out[name] = res
    print(json.dumps(out, sort_keys=True, default=str))


if __name__ == "__main__":
    main()
