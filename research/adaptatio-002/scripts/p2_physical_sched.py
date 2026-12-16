"""P2 (physical, Linux): the prototype dispatcher driving REAL processes.

3 local slots. A task is real CPU work: small = 1 burner process, big = 2 burner processes
(weight 2). Time unit U = 10 ms of one CPU. Deadlines, arrivals and waits are wall clock.
Scenarios: base (4 CPUs, cap 4), tight (burners pinned to 2 CPUs with taskset, cap 2),
adv_size (project 2 declares small and sends big). Predictions: good (+-10%), bad (x0.3..x3),
broken (30% NaN, 10% predictor raises, rest bad). Policies: fifo, edf_a05, gov_rec.
Every number here is measured on this Linux container; nothing is Windows.
"""
import json, math, os, random, shutil, statistics, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "proto"))
from adaptive_dispatch import Task, make_dispatcher  # noqa: E402

BURN = os.path.join(HERE, "burn.py"); PY = sys.executable
U = 0.01
N = 60
SLOTS = 3


def make(seed, scen):
    r = random.Random(seed)
    tasks = []
    for i in range(N):
        big = r.random() < 0.25
        work = r.randint(40, 120) if big else r.randint(3, 15)
        arr = r.randint(0, 600)
        proj = f"p{i % 4 if r.random() < 0.85 else 0}"
        tasks.append(dict(id=i, proj=proj, work=work, big=big, arr=arr, honest=True,
                          dl=arr + int(work * r.uniform(2.0, 6.0)) + 60))
    if scen == "adv_size":
        for t in tasks:
            if t["proj"] == "p2" and r.random() < 0.6:
                t["work"] = r.randint(60, 140); t["big"] = True; t["honest"] = False
    return tasks


def estimate(t, pred, r):
    if not t["honest"]:
        return float(r.randint(3, 15))  # declared small
    if pred == "good":
        return t["work"] * r.uniform(0.9, 1.1)
    if pred == "broken":
        x = r.random()
        if x < 0.3:
            return float("nan")
        if x < 0.4:
            return "RAISE"
    return t["work"] * r.uniform(0.3, 3.0)


def run(seed, scen, pol, pred, iters):
    tasks = make(seed, scen)
    r = random.Random(seed + 7)
    est = {t["id"]: estimate(t, pred, r) for t in tasks}

    def predictor(task):
        v = est[task.id]
        if v == "RAISE":
            raise RuntimeError("predictor down")
        return v

    cap = 2 if scen == "tight" else 4
    pin = ["taskset", "-c", "0,1"] if scen == "tight" and shutil.which("taskset") else []
    d = make_dispatcher(pol, cpu_capacity=cap, predictor=predictor)
    by = {t["id"]: t for t in tasks}
    objs = {t["id"]: Task(t["id"], t["proj"], t["arr"], t["dl"], None) for t in tasks}
    pending = sorted(tasks, key=lambda t: t["arr"])
    queue, running = [], {}  # running: slot -> (task_id, [procs], start_units, weight_believed)
    started, done = {}, {}
    over_samples = samples = 0
    t0 = time.perf_counter()
    while len(done) < len(tasks):
        now = (time.perf_counter() - t0) / U
        while pending and pending[0]["arr"] <= now:
            queue.append(objs[pending.pop(0)["id"]])
        for s, (tid, ps, st, wb) in list(running.items()):
            if all(p.poll() is not None for p in ps):
                done[tid] = now; del running[s]
                d.observe(objs[tid], by[tid]["work"], used=by[tid]["work"] * len(ps))
        real_load = sum(len(ps) for _, ps, _, _ in running.values())
        samples += 1; over_samples += real_load > cap
        for s in range(SLOTS):
            if s in running or not queue:
                continue
            believed = sum(wb for _, _, _, wb in running.values())
            pick = d.pick_local(queue, now, believed)
            if pick is None:
                break
            queue.remove(pick)
            t = by[pick.id]; n = 2 if t["big"] else 1
            ps = [subprocess.Popen(pin + [PY, "-I", BURN, str(t["work"]), str(iters)]) for _ in range(n)]
            running[s] = (pick.id, ps, now, d.weight(pick)); started[pick.id] = now
        time.sleep(0.004)
    end = (time.perf_counter() - t0) / U
    hon = [i for i in by if by[i]["honest"]]
    waits = sorted(started[i] - by[i]["arr"] for i in hon)
    pct = lambda v, p: v[min(len(v) - 1, int(p * len(v)))]
    slow = {}
    for i in hon:
        slow.setdefault(by[i]["proj"], []).append((done[i] - by[i]["arr"]) / by[i]["work"])
    ms = [statistics.mean(v) for v in slow.values()]
    jain = sum(1 / x for x in ms) ** 2 / (len(ms) * sum((1 / x) ** 2 for x in ms))
    return dict(seed=seed, scen=scen, pol=pol, pred=pred, n=len(tasks), done=len(done),
                dup=len(started) - len(set(started)),
                miss=sum(1 for i in hon if done[i] > by[i]["dl"]),
                big_miss=sum(1 for i in hon if by[i]["big"] and done[i] > by[i]["dl"]),
                wait_p50=round(pct(waits, .5), 1), wait_p95=round(pct(waits, .95), 1), max_wait=round(waits[-1], 1),
                starved=sum(1 for w in waits if w > 400), jain=round(jain, 4), makespan=round(end, 1),
                over_frac=round(over_samples / max(1, samples), 4),
                fallbacks=len({e[1] for e in d.events if e[0] == "fallback"}),
                pred_errors=len({e[1] for e in d.events if e[0] == "predictor_error"}))


def main(out, seeds):
    iters = json.load(open(os.path.join(HERE, "..", "data", "p1_contention.json")))["iters_per_10ms"]
    rows = []
    plan = [(s, sc, p, pr) for s in seeds for sc in ("base", "tight", "adv_size") for pr in ("good", "bad")
            for p in ("fifo", "edf_a05", "gov_rec")]
    plan += [(s, "base", p, "broken") for s in seeds for p in ("edf_a05", "gov_rec")]
    for k, (s, sc, p, pr) in enumerate(plan):
        row = run(s, sc, p, pr, iters); rows.append(row)
        print(k + 1, len(plan), json.dumps(row), flush=True)
        json.dump(rows, open(out, "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1], [int(x) for x in sys.argv[2].split(",")])
