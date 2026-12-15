"""DISTRIBUTIO 001 · E2 — distribuição de execução e recursos (simulação).

Relógio virtual (1 tick). Três agentes locais (custo 0, podem ficar indisponíveis)
e três na nuvem (custo por tick, atraso de despacho, cota). Tarefas pequenas e
grandes de 4 projetos, com prazo. Políticas:
  fifo      fila central FIFO, qualquer agente livre pega a cabeça;
  static    partição fixa por id de tarefa (hash);
  hybrid    pontuação por término estimado, prazo, custo, cota e disponibilidade,
            com envelhecimento contra starvation;
  edf_only  prazo com envelhecimento, sem previsão (ablação: ordem sem escolha de agente);
  hybrid_fb_edf  hybrid com fallback para edf_only;
  hybrid_fb hybrid com fallback determinístico para FIFO+envelhecimento quando o
            erro de previsão observado passa de 20% (e conta pedidos de revisão humana).
Previsões: 'good' (erro ~10%) ou 'bad' (velocidades trocadas, disponibilidade errada).
Uso: python3 -I e2_sched_sim.py OUT.json
"""
from __future__ import annotations

import json
import random
import statistics
import sys

SCEN = ["base", "local_outage", "cloud_delay", "net_flaky", "capacity_change"]
POL = ["fifo", "static", "edf_only", "hybrid", "hybrid_fb", "hybrid_fb_edf"]
PRED = ["good", "bad"]
N = 240
AGENTS = [  # (local, speed, cost_per_tick, dispatch_delay, quota_ticks)
    (True, 1.0, 0, 0, None), (True, 0.8, 0, 0, None), (True, 0.6, 0, 0, None),
    (False, 1.6, 3, 4, 900), (False, 1.6, 3, 4, 900), (False, 2.2, 5, 6, 600)]


def make(seed, scen):
    r = random.Random(seed)
    tasks = []
    for i in range(N):
        big = r.random() < 0.25
        work = r.randint(40, 120) if big else r.randint(3, 15)
        arr = r.randint(0, 900)
        tasks.append(dict(id=i, proj=i % 4 if r.random() < 0.85 else 0, work=work, arr=arr,
                          dl=arr + int(work * r.uniform(2.0, 6.0)) + 60))
    avail = {a: [] for a in range(6)}  # janelas de indisponibilidade
    if scen == "local_outage":
        avail[0] = [(200, 700)]
        avail[1] = [(300, 500)]
    if scen == "capacity_change":
        avail[2] = [(0, 10**9)]
        avail[5] = [(400, 10**9)]
    fail = {}  # (task, attempt) -> falha de rede
    if scen == "net_flaky":
        for t in range(N):
            for a in range(1, 5):
                if r.random() < 0.15:
                    fail[(t, a)] = r.uniform(0.2, 0.9)
    extra_delay = 25 if scen == "cloud_delay" else 0
    return tasks, avail, fail, extra_delay


def run(seed, scen, pol, pred):
    tasks, avail, fail, extra = make(seed, scen)
    r = random.Random(seed + 99)
    # previsão de velocidade por agente e de indisponibilidade
    true_speed = [a[1] for a in AGENTS]
    if pred == "good":
        est = [s * r.uniform(0.9, 1.1) for s in true_speed]
        est_down = avail
    else:
        est = list(reversed(true_speed))  # previsões trocadas
        est_down = {a: [] for a in range(6)}  # não prevê indisponibilidade
    queue = []
    agent_busy = [None] * 6  # (task, finish, start, attempt)
    quota_used = [0] * 6
    cost = 0
    retries = msgs = human = 0
    done = {}
    started = {}
    attempts = {t["id"]: 0 for t in tasks}
    err_hist = []
    fallback = False
    static_owner = {t["id"]: t["id"] % 6 for t in tasks}

    def down(a, now):
        return any(s <= now < e for s, e in avail[a])

    def est_down_at(a, now):
        return any(s <= now < e for s, e in est_down[a])

    ti = 0
    srt = sorted(tasks, key=lambda t: t["arr"])
    now = 0
    while now < 20000 and len(done) < N:
        while ti < N and srt[ti]["arr"] <= now:
            queue.append(srt[ti]); ti += 1; msgs += 1
        # conclusões e falhas
        for a in range(6):
            b = agent_busy[a]
            if not b:
                continue
            t, fin, st, att = b
            cost += AGENTS[a][2]
            if not AGENTS[a][0]:
                quota_used[a] += 1
            if down(a, now):  # agente caiu: tarefa volta para a fila
                agent_busy[a] = None; queue.append(t); retries += 1; msgs += 2
                continue
            if (t["id"], att) in fail and (now - st) >= fail[(t["id"], att)] * (fin - st):
                agent_busy[a] = None; queue.append(t); retries += 1; msgs += 2
                continue
            if now >= fin:
                done[t["id"]] = now; agent_busy[a] = None; msgs += 1
                predicted = t["work"] / est[a] + AGENTS[a][3]
                err_hist.append(abs((fin - st) - predicted) / max(1, fin - st))
        if pol in ("hybrid_fb", "hybrid_fb_edf") and len(err_hist) >= 10 and not fallback:
            if statistics.mean(err_hist[-10:]) > 0.20:
                fallback = True; human += 1
        # despacho
        free = [a for a in range(6) if agent_busy[a] is None and not down(a, now)
                and (AGENTS[a][4] is None or quota_used[a] < AGENTS[a][4])]
        if pol in ("fifo", "edf_only") or (pol in ("hybrid_fb", "hybrid_fb_edf") and fallback):
            if pol in ("edf_only", "hybrid_fb_edf"):
                queue.sort(key=lambda t: t["dl"] - 0.5 * (now - t["arr"]))  # sem previsão
            else:
                queue.sort(key=lambda t: t["arr"])
            for a in free:
                if not queue:
                    break
                t = queue.pop(0); attempts[t["id"]] += 1
                dur = int(t["work"] / true_speed[a]) + 1 + AGENTS[a][3] + (0 if AGENTS[a][0] else extra)
                agent_busy[a] = (t, now + dur, now, attempts[t["id"]]); started.setdefault(t["id"], now); msgs += 1
        elif pol == "static":
            for a in free:
                mine = [t for t in queue if static_owner[t["id"]] == a]
                if not mine:
                    continue
                t = mine[0]; queue.remove(t); attempts[t["id"]] += 1
                dur = int(t["work"] / true_speed[a]) + 1 + AGENTS[a][3] + (0 if AGENTS[a][0] else extra)
                agent_busy[a] = (t, now + dur, now, attempts[t["id"]]); started.setdefault(t["id"], now); msgs += 1
            # estático: tarefa de agente sem cota/indisponível fica presa até ele voltar
        else:
            # hybrid: escolhe a tarefa mais urgente (prazo com envelhecimento) e o agente
            # com menor término estimado + custo, evitando quem deve cair segundo a previsão
            queue.sort(key=lambda t: t["dl"] - 0.5 * (now - t["arr"]))
            for t in list(queue):
                if not free:
                    break
                best, bs = None, None
                for a in free:
                    if est_down_at(a, now) or est_down_at(a, now + int(t["work"] / est[a])):
                        continue
                    eta = t["work"] / est[a] + AGENTS[a][3]
                    slack = t["dl"] - now - eta
                    score = eta + AGENTS[a][2] * t["work"] / est[a] * (0.05 if slack < 0 else 0.4)
                    if bs is None or score < bs:
                        best, bs = a, score
                if best is None:
                    continue
                queue.remove(t); free.remove(best); attempts[t["id"]] += 1
                a = best
                dur = int(t["work"] / true_speed[a]) + 1 + AGENTS[a][3] + (0 if AGENTS[a][0] else extra)
                agent_busy[a] = (t, now + dur, now, attempts[t["id"]]); started.setdefault(t["id"], now); msgs += 2
        now += 1
    by = {t["id"]: t for t in tasks}
    waits = [started.get(i, now) - by[i]["arr"] for i in by]
    slow = {}
    for i, t in by.items():
        resp = done.get(i, now) - t["arr"]
        slow.setdefault(t["proj"], []).append(resp / max(1, t["work"]))
    mean_slow = [statistics.mean(v) for v in slow.values()]
    jain = sum(1 / x for x in mean_slow) ** 2 / (len(mean_slow) * sum((1 / x) ** 2 for x in mean_slow))
    resp = sorted(done.get(i, now) - by[i]["arr"] for i in by)
    return dict(seed=seed, scen=scen, pol=pol, pred=pred, done=len(done), makespan=now,
                deadline_miss=sum(1 for i in by if done.get(i, 10**9) > by[i]["dl"]),
                max_wait=max(waits), jain=round(jain, 4), retries=retries, msgs=msgs, cost=cost,
                human_reviews=human, fallback=fallback,
                resp_p50=resp[len(resp) // 2], resp_p95=resp[int(.95 * len(resp))],
                throughput_per_100=round(100 * len(done) / max(1, now), 3))


def main():
    rows = [run(s, sc, p, pr) for s in range(32) for sc in SCEN for p in POL for pr in PRED]
    json.dump(rows, open(sys.argv[1], "w"))
    ks = ["done", "makespan", "deadline_miss", "max_wait", "jain", "retries", "msgs", "cost", "resp_p95", "human_reviews"]
    print("scen,pred,pol," + ",".join(ks))
    for sc in SCEN:
        for pr in PRED:
            for p in POL:
                sub = [x for x in rows if x["scen"] == sc and x["pol"] == p and x["pred"] == pr]
                print(f"{sc},{pr},{p}," + ",".join(str(round(statistics.median(x[k] for x in sub), 3)) for k in ks))


if __name__ == "__main__":
    main()
