"""DISTRIBUTIO 002 · E2 — ordem de despacho: EDF+envelhecimento contra FIFO e alternativas (simulação).

Mesmo modelo de agentes da DISTRIBUTIO 001 (3 locais, 3 nuvem com atraso, custo e cota). Qualquer agente
livre pega a cabeça da fila; a diferença está só na ORDEM. Políticas:
  fifo           chegada
  edf_a05        prazo − 0,5·idade (vencedora da DISTRIBUTIO 001)
  edf_a10        prazo − 1,0·idade (envelhecimento mais forte)
  edf_cap        edf_a05, mas quem espera mais que W=250 ticks passa à frente (guarda de starvation)
  lsf            folga estimada (prazo − agora − trabalho estimado) − 0,5·idade; usa previsão de tamanho
  edf_bigres     edf_a05, mas o agente local mais rápido dá preferência a tarefa grande que espera >150
  edf_cap_bigres edf_cap + reserva para grandes
Previsão de tamanho: good (erro ±10%) ou bad (×0,3–3). Cenários: os 5 da DISTRIBUTIO 001 +
big_heavy (50% grandes) + quota_tight (cota de nuvem 1/3).
Uso: python3 -I e2_sched_sim.py OUT.json
"""
import json, random, statistics, sys

SCEN = ["base", "local_outage", "cloud_delay", "net_flaky", "capacity_change", "big_heavy", "quota_tight"]
POL = ["fifo", "edf_a05", "edf_a10", "edf_cap", "lsf", "edf_bigres", "edf_cap_bigres"]
PRED = ["good", "bad"]
N, W_CAP, BIG_WAIT = 240, 250, 150


def agents(scen):
    q = 1 / 3 if scen == "quota_tight" else 1
    return [(True, 1.0, 0, 0, None), (True, 0.8, 0, 0, None), (True, 0.6, 0, 0, None),
            (False, 1.6, 3, 4, int(900 * q)), (False, 1.6, 3, 4, int(900 * q)), (False, 2.2, 5, 6, int(600 * q))]


def make(seed, scen):
    r = random.Random(seed)
    pbig = 0.5 if scen == "big_heavy" else 0.25
    tasks = []
    for i in range(N):
        big = r.random() < pbig
        work = r.randint(40, 120) if big else r.randint(3, 15)
        arr = r.randint(0, 900)
        tasks.append(dict(id=i, proj=i % 4 if r.random() < 0.85 else 0, work=work, big=big, arr=arr,
                          dl=arr + int(work * r.uniform(2.0, 6.0)) + 60))
    avail = {a: [] for a in range(6)}
    if scen == "local_outage":
        avail[0] = [(200, 700)]; avail[1] = [(300, 500)]
    if scen == "capacity_change":
        avail[2] = [(0, 10**9)]; avail[5] = [(400, 10**9)]
    fail = {}
    if scen == "net_flaky":
        for t in range(N):
            for a in range(1, 5):
                if r.random() < 0.15:
                    fail[(t, a)] = r.uniform(0.2, 0.9)
    return tasks, avail, fail, (25 if scen == "cloud_delay" else 0)


def run(seed, scen, pol, pred):
    tasks, avail, fail, extra = make(seed, scen)
    AG = agents(scen)
    r = random.Random(seed + 7)
    est = {t["id"]: t["work"] * (r.uniform(0.9, 1.1) if pred == "good" else r.uniform(0.3, 3.0)) for t in tasks}
    queue, busy, quota = [], [None] * 6, [0] * 6
    done, started, att = {}, {}, {t["id"]: 0 for t in tasks}
    msgs = retries = cost = 0
    srt = sorted(tasks, key=lambda t: t["arr"]); ti = 0; now = 0

    def down(a):
        return any(s <= now < e for s, e in avail[a])

    def key(t):
        age = now - t["arr"]
        if pol == "fifo":
            return (0, t["arr"])
        if pol == "edf_a10":
            return (0, t["dl"] - 1.0 * age)
        if pol == "lsf":
            return (0, t["dl"] - now - est[t["id"]] - 0.5 * age)
        guard = pol in ("edf_cap", "edf_cap_bigres") and (now - t["arr"]) > W_CAP
        return (0 if guard else 1, t["dl"] - 0.5 * age)

    while now < 20000 and len(done) < N:
        while ti < N and srt[ti]["arr"] <= now:
            queue.append(srt[ti]); ti += 1; msgs += 1
        for a in range(6):
            b = busy[a]
            if not b:
                continue
            t, fin, st, k = b
            cost += AG[a][2]
            if not AG[a][0]:
                quota[a] += 1
            if down(a) or ((t["id"], k) in fail and (now - st) >= fail[(t["id"], k)] * (fin - st)):
                busy[a] = None; queue.append(t); retries += 1; msgs += 2
            elif now >= fin:
                done[t["id"]] = now; busy[a] = None; msgs += 1
        free = [a for a in range(6) if busy[a] is None and not down(a) and (AG[a][4] is None or quota[a] < AG[a][4])]
        queue.sort(key=key)
        if pol in ("edf_bigres", "edf_cap_bigres") and 0 in free:
            bigs = [t for t in queue if est[t["id"]] >= 40 and now - t["arr"] > BIG_WAIT]
            if bigs:
                t = bigs[0]; queue.remove(t); free.remove(0); att[t["id"]] += 1
                dur = int(t["work"] / AG[0][1]) + 1
                busy[0] = (t, now + dur, now, att[t["id"]]); started.setdefault(t["id"], now); msgs += 1
        for a in free:
            if not queue:
                break
            t = queue.pop(0); att[t["id"]] += 1
            dur = int(t["work"] / AG[a][1]) + 1 + AG[a][3] + (0 if AG[a][0] else extra)
            busy[a] = (t, now + dur, now, att[t["id"]]); started.setdefault(t["id"], now); msgs += 1
        now += 1
    by = {t["id"]: t for t in tasks}
    waits = sorted(started.get(i, now) - by[i]["arr"] for i in by)
    resp = sorted(done.get(i, now) - by[i]["arr"] for i in by)
    slow = {}
    for i, t in by.items():
        slow.setdefault(t["proj"], []).append((done.get(i, now) - t["arr"]) / max(1, t["work"]))
    ms = [statistics.mean(v) for v in slow.values()]
    jain = sum(1 / x for x in ms) ** 2 / (len(ms) * sum((1 / x) ** 2 for x in ms))
    bigs = [i for i in by if by[i]["big"]]
    pct = lambda v, p: v[min(len(v) - 1, int(p * len(v)))]
    return dict(seed=seed, scen=scen, pol=pol, pred=pred, done=len(done), makespan=now,
                deadline_miss=sum(1 for i in by if done.get(i, 10**9) > by[i]["dl"]),
                big_miss=sum(1 for i in bigs if done.get(i, 10**9) > by[i]["dl"]), n_big=len(bigs),
                max_wait=waits[-1], wait_p99=pct(waits, .99), starved=sum(1 for w in waits if w > 400),
                resp_p50=pct(resp, .5), resp_p95=pct(resp, .95), resp_p99=pct(resp, .99),
                jain=round(jain, 4), retries=retries, msgs=msgs, cost=cost,
                throughput_per_100=round(100 * len(done) / max(1, now), 3))


def main():
    rows = [run(s, sc, p, pr) for s in range(32) for sc in SCEN for p in POL for pr in PRED]
    json.dump(rows, open(sys.argv[1], "w"))
    ks = ["deadline_miss", "big_miss", "max_wait", "wait_p99", "starved", "makespan", "resp_p50", "resp_p95",
          "resp_p99", "jain", "throughput_per_100", "msgs"]
    print("scen,pred,pol," + ",".join(ks))
    for sc in SCEN:
        for pr in PRED:
            for p in POL:
                sub = [x for x in rows if x["scen"] == sc and x["pol"] == p and x["pred"] == pr]
                print(f"{sc},{pr},{p}," + ",".join(str(round(statistics.median(x[k] for x in sub), 3)) for k in ks))


if __name__ == "__main__":
    main()
