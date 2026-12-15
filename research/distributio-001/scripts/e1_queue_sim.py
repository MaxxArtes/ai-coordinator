"""DISTRIBUTIO 001 · E1 — simulação de filas e protocolos de entrega.

Simulação em relógio virtual (1 tick = 1 s). Nada aqui chama rede, agentes reais
ou APIs pagas. Compara quatro modelos de fila e ablações de lease, fencing e
idempotência, sob falhas pré-amostradas por semente (mesmas falhas para todos os
modelos numa mesma semente).

Modelos:
  gh_file   arquivo único no GitHub com escrita condicionada (CAS por SHA/ref):
            atômico, latência alta, conflito quando dois escrevem no mesmo tick.
  issues    Issues/labels: sem CAS; a listagem é vista com atraso (consistência
            eventual), então dois agentes podem reivindicar a mesma tarefa.
  sqlite    SQLite local: atômico e rápido, mas só alcançável por agentes locais.
  dist_txn  fila transacional distribuída (modelo): atômica, lease + fencing.

Variantes: full (lease+fencing+idempotência), no_fencing, no_idem, no_lease.
Uso: python3 -I e1_queue_sim.py OUT.json
"""
from __future__ import annotations

import json
import random
import statistics
import sys
from dataclasses import dataclass, field

BACKENDS = {
    # op_latency: ticks por operação de fila; visibility_lag: atraso de leitura
    # cas: escrita condicionada; local_only: só agentes locais alcançam
    "gh_file": dict(op_latency=2, visibility_lag=0, cas=True, local_only=False, whole_file=True),
    "issues": dict(op_latency=2, visibility_lag=3, cas=False, local_only=False, whole_file=False),
    "sqlite": dict(op_latency=0, visibility_lag=0, cas=True, local_only=True, whole_file=False),
    "dist_txn": dict(op_latency=1, visibility_lag=0, cas=True, local_only=False, whole_file=False),
}
VARIANTS = {
    "full": dict(lease=True, fencing=True, idem=True),
    "no_fencing": dict(lease=True, fencing=False, idem=True),
    "no_idem": dict(lease=True, fencing=True, idem=False),
    "no_lease": dict(lease=False, fencing=True, idem=True),
    "none": dict(lease=True, fencing=False, idem=False),
}
N_TASKS = 160
N_LOCAL, N_CLOUD = 3, 3
LEASE = 30
HEARTBEAT = 10
HORIZON = 6000
ROW_BYTES = 180  # bytes por linha de tarefa no arquivo da fila


@dataclass
class Task:
    tid: int
    dur: int
    arrival: int
    state: str = "READY"  # READY CLAIMED DONE CANCELLED
    holder: int | None = None
    token: int = 0
    lease_until: int = 0
    claimed_at_visible: int = -1
    done_at: int | None = None
    attempts: int = 0
    cancel_at: int | None = None


@dataclass
class Worker:
    wid: int
    local: bool
    task: int | None = None
    token: int = 0
    finish_at: int = 0
    start_at: int = 0
    down_until: int = 0
    paused_until: int = 0
    next_hb: int = 0


def faults_for(seed: int):
    r = random.Random(seed * 7919 + 1)
    durs = [max(3, int(r.lognormvariate(3.0, 0.7))) for _ in range(N_TASKS)]
    arrivals = sorted(r.randint(0, 600) for _ in range(N_TASKS))
    crash = {}  # (tid, attempt) -> fraction of execution
    pause = {}
    lostack = set()
    for t in range(N_TASKS):
        for a in range(1, 6):
            x = r.random()
            if x < 0.06:
                crash[(t, a)] = r.uniform(0.1, 0.9)
            elif x < 0.11:
                pause[(t, a)] = (r.uniform(0.2, 0.8), r.randint(LEASE + 5, LEASE + 60))
            elif x < 0.17:
                lostack.add((t, a))
    cancels = {t: arrivals[t] + r.randint(0, 900) for t in r.sample(range(N_TASKS), 12)}
    cancel_delay = {t: r.randint(0, 25) for t in cancels}  # entrega fora de ordem
    restarts = [r.randint(300, 900), r.randint(1200, 1800)]
    ack_delay = {(t, a): r.choice([0, 0, 0, 1, 2, 5, 40]) for t in range(N_TASKS) for a in range(1, 6)}
    return dict(durs=durs, arrivals=arrivals, crash=crash, pause=pause, lostack=lostack,
                cancels=cancels, cancel_delay=cancel_delay, restarts=restarts, ack_delay=ack_delay)


def run(backend: str, variant: str, seed: int) -> dict:
    B, V = BACKENDS[backend], VARIANTS[variant]
    F = faults_for(seed)
    rr = random.Random(seed)
    tasks = [Task(i, F["durs"][i], F["arrivals"][i]) for i in range(N_TASKS)]
    workers = [Worker(i, i < N_LOCAL) for i in range(N_LOCAL + N_CLOUD)]
    # sink: efeitos externos aceitos
    sink_effects: dict[int, list] = {}
    sink_max_token: dict[int, int] = {}
    sink_tomb: dict[int, int] = {}  # tid -> tick em que a lápide de cancelamento chegou
    pending_acks = []  # (deliver_at, tid, token, wid)
    calls = bytes_moved = conflicts = 0
    overlaps = stale_rejected = stale_accepted = 0
    after_cancel_violation = compensations = 0
    exec_log: dict[int, set] = {}
    queue_down = set()
    for s in F["restarts"]:
        queue_down.update(range(s, s + 15))

    def file_bytes():
        return N_TASKS * ROW_BYTES

    def queue_op(n=1):
        nonlocal calls, bytes_moved
        calls += n
        bytes_moved += n * (file_bytes() if B["whole_file"] else ROW_BYTES)

    for now in range(HORIZON):
        # cancelamentos (registrados na fila; lápide chega ao sink com atraso)
        for t, at in F["cancels"].items():
            tk = tasks[t]
            if now == at and tk.state in ("READY", "CLAIMED"):
                tk.state = "CANCELLED"
                tk.token += 1
                queue_op()
            if now == at + F["cancel_delay"][t] and tasks[t].state == "CANCELLED":
                sink_tomb.setdefault(t, now)
                if V["fencing"]:
                    sink_max_token[t] = max(sink_max_token.get(t, 0), tasks[t].token)
                if sink_effects.get(t):
                    compensations += 1  # efeito antes da lápide: compensar
        down = now in queue_down
        # ACKs atrasados / fora de ordem
        still = []
        for (at, t, tok, wid) in pending_acks:
            if at > now or down:
                still.append((at, t, tok, wid))
                continue
            tk = tasks[t]
            queue_op()
            if tk.state == "CLAIMED" and (not V["fencing"] or tok == tk.token):
                tk.state, tk.done_at, tk.holder = "DONE", now, None
            elif tk.state == "CLAIMED" and V["fencing"] and tok != tk.token:
                stale_rejected += 1
        pending_acks = still
        # lease expirada volta para READY
        if V["lease"]:
            for tk in tasks:
                if tk.state == "CLAIMED" and tk.lease_until < now:
                    tk.state, tk.holder = "READY", None
        # trabalhadores
        attempts_this_tick = []
        for w in workers:
            if now < w.down_until or now < w.paused_until:
                continue
            if w.task is not None:
                tk = tasks[w.task]
                exec_log.setdefault(w.task, set())
                # heartbeat renova lease
                if V["lease"] and now >= w.next_hb and not down:
                    queue_op()
                    if tk.state == "CLAIMED" and tk.holder == w.wid and (not V["fencing"] or tk.token == w.token):
                        tk.lease_until = now + LEASE
                    w.next_hb = now + HEARTBEAT
                a = w.attempt
                frac = (now - w.start_at) / max(1, w.finish_at - w.start_at)
                if (w.task, a) in F["crash"] and frac >= F["crash"][(w.task, a)]:
                    w.task, w.down_until = None, now + rr.randint(20, 90)
                    continue
                if (w.task, a) in F["pause"] and frac >= F["pause"][(w.task, a)][0] and not getattr(w, "paused_done", False):
                    w.paused_until = now + F["pause"][(w.task, a)][1]
                    w.paused_done = True
                    w.finish_at += F["pause"][(w.task, a)][1]
                    continue
                if now >= w.finish_at:
                    t = w.task
                    # checagem de cancelamento pelo próprio trabalhador (visão atrasada)
                    accepted = True
                    if V["fencing"] and sink_max_token.get(t, 0) > w.token:
                        accepted = False
                        stale_rejected += 1
                    elif V["idem"] and sink_effects.get(t):
                        accepted = False  # deduplicado pela chave idempotente
                    if accepted:
                        if V["fencing"]:
                            sink_max_token[t] = max(sink_max_token.get(t, 0), w.token)
                        if not V["fencing"] and tk.token > w.token and tk.state != "CANCELLED":
                            stale_accepted += 1
                        sink_effects.setdefault(t, []).append((w.wid, w.token, now))
                        if t in sink_tomb:
                            after_cancel_violation += 1
                    if (t, a) in F["lostack"] or down:
                        pass  # ACK perdido: lease expira e a tarefa é reentregue
                    else:
                        pending_acks.append((now + F["ack_delay"].get((t, a), 0), t, w.token, w.wid))
                    w.task = None
                    w.paused_done = False
                continue
            if down:
                continue
            attempts_this_tick.append(w)
        # reivindicação
        rr.shuffle(attempts_this_tick)
        claimed_now: set[int] = set()
        for w in attempts_this_tick:
            if B["local_only"] and not w.local:
                continue
            lag = B["visibility_lag"]
            cands = [tk for tk in tasks if tk.arrival <= now and (
                tk.state == "READY" or (lag and tk.state == "CLAIMED" and now - tk.claimed_at_visible < lag))]
            if not cands:
                continue
            queue_op()  # leitura
            tk = cands[0]
            if B["cas"] and (tk.tid in claimed_now or (B["whole_file"] and claimed_now)):
                conflicts += 1
                queue_op()
                continue
            if not V["lease"] and tk.state != "READY" and not lag:
                continue
            claimed_now.add(tk.tid)
            queue_op()  # escrita
            tk.attempts += 1
            tk.token += 1
            tk.state, tk.holder = "CLAIMED", w.wid
            tk.claimed_at_visible = now
            tk.lease_until = now + LEASE + B["op_latency"] if V["lease"] else 10**9
            w.task, w.token, w.attempt = tk.tid, tk.token, tk.attempts
            w.start_at = now + B["op_latency"]
            w.finish_at = w.start_at + tk.dur
            w.next_hb = now + HEARTBEAT
            w.paused_done = False
        # sobreposição: duas execuções vivas da mesma tarefa
        live = {}
        for w in workers:
            if w.task is not None and now >= w.start_at:
                live.setdefault(w.task, 0)
                live[w.task] += 1
        overlaps += sum(1 for v in live.values() if v > 1)
        if all(tk.state in ("DONE", "CANCELLED") for tk in tasks) and not pending_acks:
            break

    lat = sorted(tk.done_at - tk.arrival for tk in tasks if tk.done_at is not None)
    def pct(p):
        return lat[min(len(lat) - 1, int(p * len(lat)))] if lat else None
    not_cancelled = [tk for tk in tasks if tk.tid not in F["cancels"]]
    lost = sum(1 for tk in not_cancelled if tk.state != "DONE")
    dup = sum(1 for t, e in sink_effects.items() if len(e) > 1)
    recovered = sum(1 for tk in not_cancelled if tk.state == "DONE" and tk.attempts > 1)
    return dict(backend=backend, variant=variant, seed=seed, end_tick=now,
                done=sum(tk.state == "DONE" for tk in tasks), lost=lost, dup_effects=dup,
                recovered=recovered, overlaps_ticks=overlaps, stale_rejected=stale_rejected,
                stale_accepted=stale_accepted, effect_after_cancel=after_cancel_violation,
                compensations=compensations, conflicts=conflicts, calls=calls, bytes=bytes_moved,
                p50=pct(0.5), p95=pct(0.95), p99=pct(0.99),
                unreachable_cloud=B["local_only"])


def main():
    out = sys.argv[1]
    rows = []
    for seed in range(32):
        for b in BACKENDS:
            for v in VARIANTS:
                rows.append(run(b, v, seed))
    json.dump(rows, open(out, "w"))
    keys = ["done", "lost", "dup_effects", "recovered", "stale_accepted", "stale_rejected",
            "effect_after_cancel", "compensations", "conflicts", "calls", "bytes", "p50", "p95", "p99", "end_tick"]
    print("backend,variant," + ",".join(keys))
    for b in BACKENDS:
        for v in VARIANTS:
            sub = [r for r in rows if r["backend"] == b and r["variant"] == v]
            vals = []
            for k in keys:
                xs = [r[k] for r in sub if r[k] is not None]
                vals.append(str(statistics.median(xs)) if xs else "NA")
            print(f"{b},{v}," + ",".join(vals))


if __name__ == "__main__":
    main()
