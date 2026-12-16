"""P3 (simulation, virtual clock): the SAME prototype code (proto/adaptive_dispatch.py) inside
the GOVERNANTIA 002 world (3 local + 3 cloud agents, budgets, adversaries), extended with:
  * contention model: 'assumed' (GOVERNANTIA: slow = cap/load) or 'measured' (P1 fit on this
    Linux container: effective capacity 3.4 of 4 vCPUs, i.e. slow = (0.85*cap)/load, capped at 1),
  * predictions: good / bad / broken (30% NaN, 10% predictor raises),
  * scenario adv_adaptive: project 2 is honest for its first 40% of tasks, then sends big work
    declared small (games the calibration EWMA),
  * policies: fifo, edf_a05 (rollback), gov_norsv (GOVERNANTIA 002 recommendation, no
    reservation), gov_rsv250 / gov_rsv1000 (head-of-line reservation after 250 / 1000 ticks).
"""
import json, math, os, random, statistics, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "proto"))
sys.path.insert(0, os.path.join(HERE, "..", "..", "governantia-002", "scripts"))
import sched as G  # noqa: E402  (GOVERNANTIA 002 world: agents, task sets, metrics)
from adaptive_dispatch import Task, make_dispatcher, Dispatcher  # noqa: E402

SCEN = G.SCEN + ["adv_adaptive"]


def make(seed, scen):
    if scen != "adv_adaptive":
        return G.make(seed, scen)
    tasks = G.make(seed, "base"); r = random.Random(seed + 99)
    p2 = [t for t in tasks if t["proj"] == 2]
    p2.sort(key=lambda t: t["arr"])
    for t in p2[int(0.4 * len(p2)):]:
        if r.random() < 0.7:
            t["work"] = r.randint(60, 140); t["big"] = True; t["honest"] = False
    return tasks


def estimates(tasks, scen, pred, seed):
    base_scen = "adv_size" if scen == "adv_adaptive" else scen
    est = G.estimates(tasks, base_scen, "bad" if pred == "broken" else pred, seed)
    if pred == "broken":
        r = random.Random(seed + 13)
        for k in est:
            x = r.random()
            est[k] = float("nan") if x < 0.3 else ("RAISE" if x < 0.4 else est[k])
    return est


def run(seed, scen, pol, pred, contention):
    tasks = make(seed, scen); AG = G.agents(scen); n = len(tasks)
    est = estimates(tasks, scen, pred, seed)

    def predictor(t):
        v = est[t.id]
        if v == "RAISE":
            raise RuntimeError("down")
        return v

    cpu_cap = 2 if scen in ("cpu_tight", "combined") else 4
    eff = cpu_cap * (0.85 if contention == "measured" else 1.0)
    kw = {}
    if pol == "gov_norsv":
        kw["reserve_after"] = None
    elif pol.startswith("gov_rsv"):
        kw["reserve_after"] = float(pol[7:])
    d = make_dispatcher("gov_rec" if pol.startswith("gov_") else pol, cpu_capacity=cpu_cap,
                        predictor=predictor, **kw)
    by = {t["id"]: t for t in tasks}
    obj = {t["id"]: Task(t["id"], t["proj"], t["arr"], t["dl"]) for t in tasks}
    queue, busy = [], [None] * 6
    quota, spent = [0] * 6, [0] * 6
    done, started, progress = {}, {}, {}
    cpu_over = 0; srt = sorted(tasks, key=lambda t: t["arr"]); ti = 0; now = 0
    while now < 30000 and len(done) < n:
        while ti < n and srt[ti]["arr"] <= now:
            queue.append(obj[srt[ti]["id"]]); ti += 1
        load = sum((2 if by[b[0]]["big"] else 1) for a, b in enumerate(busy) if b and AG[a][0])
        slow = min(1.0, eff / load) if load else 1.0
        cpu_over += load > cpu_cap
        for a in range(6):
            b = busy[a]
            if not b:
                continue
            tid, st = b; loc, speed, cost = AG[a][0], AG[a][1], AG[a][2]
            spent[a] += cost
            if not loc:
                quota[a] += 1
            if now - st >= AG[a][3]:
                progress[tid] = progress.get(tid, 0) + speed * (slow if loc else 1.0)
            if progress.get(tid, 0) >= by[tid]["work"]:
                done[tid] = now; busy[a] = None
                d.observe(obj[tid], by[tid]["work"])
        if queue:
            believed = sum(d.weight(obj[b[0]]) for a, b in enumerate(busy) if b and AG[a][0])
            for a in range(6):
                if busy[a] is not None or not queue:
                    continue
                loc, speed, cost, ovh, q, bud = AG[a]
                if q is not None and quota[a] >= q:
                    continue
                if loc:
                    pick = d.pick_local(queue, now, believed)
                else:
                    pick = None
                    for t in d.order(queue, now):
                        need = d.calibrated(t)[0] / speed + ovh
                        if Dispatcher.fits_budget(spent[a], cost, need, bud):
                            pick = t; break
                if pick is None:
                    continue
                queue.remove(pick); busy[a] = (pick.id, now); started.setdefault(pick.id, now)
                if loc:
                    believed += d.weight(pick)
        now += 1
        for a in range(6):  # budget safety: preempt before overspending (same as GOVERNANTIA)
            b = busy[a]
            if b and AG[a][5] is not None and spent[a] + AG[a][2] > AG[a][5]:
                queue.append(obj[b[0]]); busy[a] = None; progress[b[0]] = 0
    m = G.metrics(tasks, done, started, now, cpu_over, spent, AG, seed, scen, pol, pred, set())
    m["contention"] = contention
    m["fallbacks"] = len({e[1] for e in d.events if e[0] == "fallback"})
    m["reserves"] = sum(1 for e in d.events if e[0] == "reserve")
    m.pop("comps", None)
    return m


def main(out, seeds):
    rows = []
    pols = ("fifo", "edf_a05", "gov_norsv", "gov_rsv250", "gov_rsv1000")
    for s in seeds:
        for sc in SCEN:
            for pr in ("good", "bad", "broken"):
                for c in ("assumed", "measured"):
                    for p in pols:
                        rows.append(run(1000 + s, sc, p, pr, c))
        print("seed", s, len(rows), flush=True)
    json.dump(rows, open(out, "w"))


if __name__ == "__main__":
    a, b = map(int, sys.argv[2].split(":"))
    main(sys.argv[1], range(a, b))
