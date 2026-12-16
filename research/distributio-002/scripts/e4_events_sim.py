"""DISTRIBUTIO 002 · E4 — eventos + reconciliação e transporte incremental (simulação, relógio em minutos).

200 dias, ~6 mudanças de estado/dia. Eventos têm número de sequência por emissor; o canal perde 5%,
duplica 5% e atrasa até 10 min (reordena). Modos do consumidor:
  poll60_full     consulta a cada 60 min lendo o arquivo inteiro (como a fila hoje)
  poll60_incr     consulta a cada 60 min lendo só o que mudou desde o último commit visto
  ev_only         só eventos, sem dedupe
  ev_dedupe       só eventos, com inbox (dedupe por id)
  ev_gap          eventos + dedupe + detecção de buraco na sequência → busca pontual do que falta
  ev_gap_rec60    ev_gap + reconciliação incremental a cada 60 min
  ev_gap_rec_day  ev_gap + reconciliação incremental 1×/dia
Mede: nunca vistas, duplicatas aplicadas, atraso p50/p95/p99, chamadas/dia e bytes/dia (tamanho da fila
cresce com o histórico: 120 B por linha). Uso: python3 -I e4_events_sim.py OUT.json
"""
import json, random, statistics, sys

DAYS, RATE, ROW = 200, 6, 120
MODES = ["poll60_full", "poll60_incr", "ev_only", "ev_dedupe", "ev_gap", "ev_gap_rec60", "ev_gap_rec_day"]


def run(seed, mode, loss=0.05, dup=0.05):
    r = random.Random(seed)
    T = DAYS * 1440
    changes = sorted(r.uniform(0, T) for _ in range(int(DAYS * RATE)))
    deliveries = []  # (arrival, seq)
    for s, t in enumerate(changes):
        if r.random() >= loss:
            deliveries.append((t + r.uniform(0, 10), s))
            if r.random() < dup:
                deliveries.append((t + r.uniform(0, 30), s))
    deliveries.sort()
    seen, applied_dups, calls, bytes_ = {}, 0, 0, 0
    if mode.startswith("poll"):
        for k in range(0, int(T) + 60, 60):
            calls += 1
            vis = [s for s, t in enumerate(changes) if t <= k and s not in seen] if False else None
            # leitura: inteiro = todas as linhas existentes; incremental = só as novas + cabeçalho
            n_exist = sum(1 for t in changes if t <= k) if mode == "poll60_full" else None
            new = [s for s in range(len(changes)) if s not in seen and changes[s] <= k]
            bytes_ += (n_exist * ROW + 200) if mode == "poll60_full" else (len(new) * ROW + 200)
            for s in new:
                seen[s] = k
    else:
        rec_every = {"ev_gap_rec60": 60, "ev_gap_rec_day": 1440}.get(mode)
        next_rec = rec_every
        hi = -1
        di = 0
        events = deliveries
        def recon(now):
            nonlocal calls, bytes_
            calls += 1
            new = [s for s in range(len(changes)) if s not in seen and changes[s] <= now]
            bytes_ += len(new) * ROW + 200
            for s in new:
                seen[s] = now
        for at, s in events:
            while rec_every and next_rec <= at:
                recon(next_rec); next_rec += rec_every
            calls += 1; bytes_ += ROW
            if s in seen:
                if mode == "ev_only":
                    applied_dups += 1
                continue
            seen[s] = at
            if mode.startswith("ev_gap") and s > hi + 1:
                # buraco: busca pontual das sequências que faltam (podem ainda estar a caminho)
                calls += 1
                miss = [x for x in range(hi + 1, s) if x not in seen and changes[x] <= at]
                bytes_ += len(miss) * ROW + 200
                for x in miss:
                    seen[x] = at
            hi = max(hi, s)
        while rec_every and next_rec <= T + rec_every:
            recon(next_rec); next_rec += rec_every
    delays = sorted(seen[s] - changes[s] for s in seen)
    pct = lambda p: round(delays[min(len(delays) - 1, int(p * len(delays)))], 2)
    return dict(seed=seed, mode=mode, changes=len(changes), never_seen=len(changes) - len(seen),
                dup_applied=applied_dups, delay_p50=pct(.5), delay_p95=pct(.95), delay_p99=pct(.99),
                calls_per_day=round(calls / DAYS, 1), kbytes_per_day=round(bytes_ / DAYS / 1024, 1))


def main():
    rows = [run(s, m) for s in range(8) for m in MODES]
    json.dump(rows, open(sys.argv[1], "w"))
    ks = ["never_seen", "dup_applied", "delay_p50", "delay_p95", "delay_p99", "calls_per_day", "kbytes_per_day"]
    print("mode," + ",".join(ks))
    for m in MODES:
        sub = [x for x in rows if x["mode"] == m]
        print(m + "," + ",".join(str(round(statistics.median(x[k] for x in sub), 2)) for k in ks))


if __name__ == "__main__":
    main()
