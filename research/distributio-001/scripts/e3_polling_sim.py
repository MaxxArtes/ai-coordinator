"""DISTRIBUTIO 001 · E3a — polling de 5/20/60 min contra eventos (simulação).

Nada aqui altera agendamentos reais nem consulta o GitHub. Modela um dia de 24 h
com janela ativa 08h–22h (a consulta real hoje é de hora em hora nessa janela).
Tarefas chegam por Poisson (média 6/dia, 70% dentro da janela). Eventos podem se
perder (5%); a variante 'events+recon60' faz uma consulta de reconciliação a cada
60 min para pegar o que se perdeu.
Uso: python3 -I e3_polling_sim.py OUT.json
"""
import json
import random
import statistics
import sys

DAY = 24 * 60
ACTIVE = (8 * 60, 22 * 60)
MODES = ["poll5", "poll20", "poll60", "poll60_window", "events", "events+recon60"]


def arrivals(r):
    n = max(1, int(r.gauss(6, 2)))
    out = []
    for _ in range(n):
        if r.random() < 0.7:
            out.append(r.uniform(*ACTIVE))
        else:
            out.append(r.uniform(0, DAY))
    return sorted(out)


def run(seed, mode):
    r = random.Random(seed)
    arr = arrivals(r)
    lost = {i for i in range(len(arr)) if r.random() < 0.05}
    calls = 0
    pickups = []
    if mode.startswith("poll"):
        step = int(mode[4:].split("_")[0])
        window = mode.endswith("window")
        polls = [t for t in range(0, DAY + 1, step) if not window or ACTIVE[0] <= t <= ACTIVE[1]]
        calls = len(polls)
        for a in arr:
            nxt = [p for p in polls if p >= a]
            # no modo janela, o que chega após 22h espera até 8h do dia seguinte
            pickups.append((nxt[0] if nxt else DAY + ACTIVE[0]) - a)
    else:
        recon = list(range(0, DAY + 1, 60)) if mode == "events+recon60" else []
        calls = len(arr) + len(recon)  # um evento entregue por tarefa + reconciliações
        for i, a in enumerate(arr):
            if i not in lost:
                pickups.append(r.uniform(0.05, 0.5))  # entrega do evento em segundos
            elif recon:
                pickups.append(min(p for p in recon if p >= a) - a)
            else:
                pickups.append(None)  # perdida até alguém olhar
    missed = sum(1 for p in pickups if p is None)
    lat = sorted(p for p in pickups if p is not None)
    return dict(seed=seed, mode=mode, tasks=len(arr), calls_per_day=calls, missed=missed,
                p50_min=round(lat[len(lat) // 2], 2) if lat else None,
                p95_min=round(lat[int(.95 * len(lat))], 2) if lat else None,
                max_min=round(lat[-1], 2) if lat else None)


def main():
    rows = [run(s, m) for s in range(200) for m in MODES]
    json.dump(rows, open(sys.argv[1], "w"))
    print("mode,calls_per_day,p50_min,p95_min,max_min,missed_total")
    for m in MODES:
        sub = [x for x in rows if x["mode"] == m]
        med = lambda k: round(statistics.median(x[k] for x in sub if x[k] is not None), 2)
        print(f"{m},{med('calls_per_day')},{med('p50_min')},{med('p95_min')},{med('max_min')},{sum(x['missed'] for x in sub)}")


if __name__ == "__main__":
    main()
