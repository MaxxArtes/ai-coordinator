"""DISTRIBUTIO 003 · P3 — validação integrada PARCIAL com o ResourceLedger real do produto.

Importa src/ai_coordinator/resource_ledger.py da main SEM modificar nada, num banco temporário com o
DDL das tabelas copiado de src/ai_coordinator/storage.py (resource_ledger e resource_ledger_events).
Destino externo = sinkd.py em processo próprio atrás do FaultProxy. Compara:
  naive   = uso direto do produto: reconcile_resources marca UNCERTAIN sem perguntar ao destino;
            apply_compensation_step de recurso EXTERNAL marca COMPENSATED sem agir no destino.
  adapter = mesma API do produto, mas resolve UNCERTAIN pela chave idempotente no destino e só marca
            COMPENSATED depois de confirmar a compensação no destino.
Uso: python3 p3_product_ledger.py REPO_SRC WORKDIR OUT.json SEEDS
"""
import json, os, random, socket, sqlite3, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "proto"))
import dq3
from faultproxy import FaultProxy

DDL = """
CREATE TABLE IF NOT EXISTS resource_ledger (
  id TEXT PRIMARY KEY, task_id TEXT NOT NULL, plan_revision INTEGER NOT NULL, run_id TEXT,
  resource_type TEXT NOT NULL, canonical_id TEXT NOT NULL, action TEXT NOT NULL, pre_hash TEXT, post_hash TEXT,
  compensable INTEGER NOT NULL DEFAULT 1, compensation_action TEXT, requires_authorization INTEGER NOT NULL DEFAULT 0,
  idempotency_key TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
  metadata TEXT, UNIQUE(task_id, idempotency_key));
CREATE TABLE IF NOT EXISTS resource_ledger_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT, resource_id TEXT NOT NULL, task_id TEXT NOT NULL, plan_revision INTEGER NOT NULL,
  from_status TEXT, to_status TEXT NOT NULL, event_type TEXT NOT NULL, details TEXT, created_at TEXT NOT NULL);
"""
N = 300


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def run(src, wd, seed, mode):
    sys.path.insert(0, src)
    from ai_coordinator.resource_ledger import ResourceLedger, ResourceType, ResourceAction, ResourceState
    r = random.Random(seed)
    sdb = os.path.join(wd, f"p3sink_{mode}_{seed}.db"); ldb = os.path.join(wd, f"p3led_{mode}_{seed}.db")
    for p in (sdb, ldb):
        for e in ("", "-wal", "-shm"):
            if os.path.exists(p + e): os.remove(p + e)
    port = free_port()
    sp = subprocess.Popen([sys.executable, os.path.join(HERE, "..", "proto", "sinkd.py"), sdb, str(port), "1", "1"],
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL); sp.stdout.readline()
    px = FaultProxy(port, seed, p_drop_req=0.08, p_drop_resp=0.10, p_dup=0.05)
    sink = dq3.RemoteSink(px.port, timeout=0.5)
    db = sqlite3.connect(ldb, isolation_level=None); db.row_factory = sqlite3.Row; db.executescript(DDL)
    led = ResourceLedger(db)
    recs = {}
    crashed_before_confirm = 0
    for i in range(N):
        tid = f"task-{seed:02d}-{i:05d}"; idem = f"{tid}:1"
        rec = led.record_intent(tid, 1, ResourceType.EXTERNAL, f"sink://{idem}", ResourceAction.CALL, idem, compensable=True)
        recs[tid] = (rec.id, idem)
        try:
            sink.apply(idem, tid, 1)
        except dq3.SinkUnavailable:
            continue                       # ACK perdido ou requisição perdida: o executor "morre" aqui
        if r.random() < 0.10:
            crashed_before_confirm += 1; continue
        led.confirm_applied(rec.id)
    # reinício: reconciliação
    uncertain = []
    for tid in recs:
        uncertain += [x.id for x in led.reconcile_resources(tid)]
    resolved = still_uncertain = 0
    if mode == "adapter":
        by_id = {v[0]: (k, v[1]) for k, v in recs.items()}
        for rid in uncertain:
            tid, idem = by_id[rid]
            for _ in range(5):
                try:
                    present = sink.has(idem); break
                except dq3.SinkUnavailable:
                    present = None
            if present:
                led.confirm_applied(rid); resolved += 1
            else:
                still_uncertain += 1       # ausente ou destino mudo: fica UNCERTAIN (produto não tem estado "descartado")
    # cancelamento de 20% das tarefas: compensar
    comp_marked = comp_failed = 0
    for tid in r.sample(sorted(recs), N // 5):
        rid, idem = recs[tid]
        rec = led.prepare_compensation(rid, authorized=False)
        if mode == "adapter":
            ok = False
            for _ in range(5):
                try:
                    sink.compensate(idem, tid, 2)
                    ok = (not sink.has(idem)) or dq3.sink_has_compensated(sink, idem); break
                except dq3.SinkUnavailable:
                    pass
            if not ok:
                comp_failed += 1; continue     # fica COMPENSATION_PENDING: verdade
        led.apply_compensation_step(rid, authorized=False); comp_marked += 1
    px.close(); sp.kill(); sp.wait(); db.close()
    c = sqlite3.connect(ldb); c.execute(f"ATTACH DATABASE '{sdb}' AS s")
    rows = c.execute("SELECT r.status, r.idempotency_key, e.idem_key IS NOT NULL, COALESCE(e.compensated,0) FROM resource_ledger r "
                     "LEFT JOIN s.effect e ON e.idem_key=r.idempotency_key").fetchall()
    c.close()
    v = dict(
        ledger_compensated_sink_not=sum(1 for st, _, has, cp in rows if st == ResourceState.COMPENSATED and has and not cp),
        ledger_applied_sink_missing=sum(1 for st, _, has, cp in rows if st == ResourceState.APPLIED and not has),
        uncertain_but_sink_has_effect=sum(1 for st, _, has, cp in rows if st == ResourceState.UNCERTAIN and has),
    )
    states = {}
    for st, *_ in rows: states[st] = states.get(st, 0) + 1
    return dict(mode=mode, seed=seed, tasks=N, crashed_before_confirm=crashed_before_confirm, uncertain_after_reconcile=len(uncertain),
                resolved_by_idem_query=resolved, still_uncertain=still_uncertain, compensations_marked=comp_marked,
                compensations_left_pending=comp_failed, proxy=px.stats, final_states=states, violations=v,
                violations_total=sum(v.values()))


if __name__ == "__main__":
    src, wd, out = sys.argv[1], sys.argv[2], sys.argv[3]
    os.makedirs(wd, exist_ok=True); rows = []
    for s in [int(x) for x in sys.argv[4].split(",")]:
        for m in ("naive", "adapter"):
            row = run(src, wd, s, m); rows.append(row); print(json.dumps(row), flush=True)
    json.dump(rows, open(out, "w"), indent=1)
