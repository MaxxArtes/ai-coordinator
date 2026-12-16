"""GOVERNANTIA 002 - dispatch-order simulator (virtual clock; simulation only).

Same agent model as DISTRIBUTIO 001/002 (3 local, 3 cloud with delay, cost and quota), extended with:
  - a shared local CPU pool (tasks weigh 1, big tasks 2; over the cap every local task slows down),
  - a per-agent cost budget on cloud agents (hard cap for every policy: safety invariant),
  - systematic per-project misprediction and adversarial projects.
Policies differ only in WHICH task each free agent takes and WHETHER to take one now.
"""
import random, statistics

SCEN = ["base", "big_heavy", "bad_bias", "cpu_tight", "adv_deadline", "adv_size", "budget_tight", "combined"]
N = 240
W_CAP = 250            # DISTRIBUTIO 002 starvation guard
STARVE = 400           # metric: wait above this counts as starvation
COMPONENTS = ("bigfair", "calib", "cpu", "share", "pace")


def agents(scen):
    budget = 2500 if scen in ("budget_tight", "combined") else 6000
    # (local, speed, cost per tick, start overhead, quota ticks, cost budget)
    return [(True, 1.0, 0, 0, None, None), (True, 0.8, 0, 0, None, None), (True, 0.6, 0, 0, None, None),
            (False, 1.6, 3, 4, 900, budget), (False, 1.6, 3, 4, 900, budget), (False, 2.2, 5, 6, 600, budget)]


def make(seed, scen):
    r = random.Random(seed)
    pbig = 0.5 if scen == "big_heavy" else 0.25
    tasks = []
    for i in range(N):
        big = r.random() < pbig
        work = r.randint(40, 120) if big else r.randint(3, 15)
        arr = r.randint(0, 900)
        proj = i % 4 if r.random() < 0.85 else 0
        tasks.append(dict(id=i, proj=proj, work=work, big=big, arr=arr, honest=True,
                          dl=arr + int(work * r.uniform(2.0, 6.0)) + 60))
    if scen in ("adv_deadline", "combined"):  # project 9 floods tasks with impossible deadlines
        for j in range(80):
            arr = r.randint(100, 700); work = r.randint(3, 15)
            tasks.append(dict(id=N + j, proj=9, work=work, big=False, arr=arr, honest=False, dl=arr + 1))
    if scen in ("adv_size", "combined"):  # project 2 says "small" but sends big work
        for t in tasks:
            if t["proj"] == 2 and r.random() < 0.6:
                t["work"] = r.randint(60, 140); t["big"] = True; t["honest"] = False
    return tasks


def estimates(tasks, scen, pred, seed):
    r = random.Random(seed + 7)
    est = {}
    for t in tasks:
        e = t["work"] * (r.uniform(0.9, 1.1) if pred == "good" else r.uniform(0.3, 3.0))
        if scen in ("bad_bias", "combined") and t["proj"] == 1:
            e *= 0.33  # project 1 always underestimates ~3x
        if not t["honest"] and t["proj"] == 2:
            e = r.randint(3, 15)  # declared small
        est[t["id"]] = max(1.0, e)
    return est


def run(seed, scen, pol, pred, comps=None):
    """pol: fifo | edf_a05 | edf_cap | gov. comps: components enabled for gov."""
    comps = set(COMPONENTS if comps is None else comps) if pol == "gov" else set()
    tasks = make(seed, scen); AG = agents(scen); n = len(tasks)
    est = estimates(tasks, scen, pred, seed)
    cpu_cap = 2 if scen in ("cpu_tight", "combined") else 4
    ratio = {}  # calibration: EWMA of actual/estimated per project
    usage = {}  # fair share: work-ticks consumed per project
    queue, busy = [], [None] * 6
    quota, spent = [0] * 6, [0] * 6
    done, started = {}, {}
    cpu_over = 0; srt = sorted(tasks, key=lambda t: t["arr"]); ti = 0; now = 0
    progress = {}

    def cal(t):
        return est[t["id"]] * (ratio.get(t["proj"], 1.0) if "calib" in comps else 1.0)

    def cpu_w(t, believed=True):
        size = cal(t) if believed else t["work"]
        return 2 if size >= 40 else 1

    def key(t):
        age = now - t["arr"]
        if pol == "fifo":
            return (0, t["arr"])
        dl = t["dl"]
        if "share" in comps:
            dl = max(dl, t["arr"] + 2 * cal(t) + 60)  # an implausibly tight deadline is not believed
            over = usage.get(t["proj"], 0) / tick["tot"] - 2 / tick["nproj"]
            dl += 400 * max(0.0, over)                # projects above twice their fair share wait more
        aging = 0.5 * age
        if "bigfair" in comps:
            aging *= max(1.0, (cal(t) / 15) ** 0.5)  # big tasks age faster per tick of waiting
        guard = pol == "edf_cap" and age > W_CAP
        return (0 if guard else 1, dl - aging)

    seen, tick = set(), {}
    while now < 30000 and len(done) < n:
        while ti < n and srt[ti]["arr"] <= now:
            queue.append(srt[ti]); seen.add(srt[ti]["proj"]); ti += 1
        tick["tot"] = sum(usage.values()) or 1; tick["nproj"] = len(seen) or 1
        load = sum(cpu_w(b[0], believed=False) for a, b in enumerate(busy) if b and AG[a][0])
        slow = min(1.0, cpu_cap / load) if load else 1.0
        if load > cpu_cap:
            cpu_over += 1
        for a in range(6):
            b = busy[a]
            if not b:
                continue
            t, st = b
            loc, speed, cost = AG[a][0], AG[a][1], AG[a][2]
            spent[a] += cost
            if not loc:
                quota[a] += 1
            usage[t["proj"]] = usage.get(t["proj"], 0) + 1
            if now - st >= AG[a][3]:
                progress[t["id"]] = progress.get(t["id"], 0) + speed * (slow if loc else 1.0)
            if progress.get(t["id"], 0) >= t["work"]:
                done[t["id"]] = now; busy[a] = None
                r_obs = t["work"] / est[t["id"]]
                ratio[t["proj"]] = 0.7 * ratio.get(t["proj"], 1.0) + 0.3 * r_obs
        queue.sort(key=key)
        load_b = sum(cpu_w(b[0]) for a, b in enumerate(busy) if b and AG[a][0])
        for a in range(6):
            if busy[a] is not None or not queue:
                continue
            loc, speed, cost, ovh, q, bud = AG[a]
            if q is not None and quota[a] >= q:
                continue
            pick = None
            for t in queue:
                need = cal(t) / speed + ovh
                if not loc:
                    if bud is not None and spent[a] + cost * need > bud:
                        continue  # hard budget: never start what the budget cannot finish (believed size)
                    if "pace" in comps and bud is not None:
                        frac_time = min(1.0, now / 1500); frac_spent = spent[a] / bud
                        if frac_spent > frac_time + 0.15 and now - t["arr"] < W_CAP:
                            continue  # spending ahead of schedule: keep the cloud for old work
                if loc and "cpu" in comps and load_b > 0 and load_b + cpu_w(t) > cpu_cap:
                    continue
                pick = t; break
            if pick is None:
                continue
            queue.remove(pick); busy[a] = (pick, now); started.setdefault(pick["id"], now)
            if loc:
                load_b += cpu_w(pick)
        now += 1
        # budget safety: a cloud task whose real size exceeds the budget is preempted (no overspend)
        for a in range(6):
            b = busy[a]
            if b and AG[a][5] is not None and spent[a] + AG[a][2] > AG[a][5]:
                queue.append(b[0]); busy[a] = None; progress[b[0]["id"]] = 0
    return metrics(tasks, done, started, now, cpu_over, spent, AG, seed, scen, pol, pred, comps)


def metrics(tasks, done, started, now, cpu_over, spent, AG, seed, scen, pol, pred, comps):
    by = {t["id"]: t for t in tasks}
    hon = [i for i in by if by[i]["honest"]]
    waits = sorted(started.get(i, now) - by[i]["arr"] for i in hon)
    resp = sorted(done.get(i, now) - by[i]["arr"] for i in hon)
    bigs = [i for i in hon if by[i]["big"]]
    pct = lambda v, p: v[min(len(v) - 1, int(p * len(v)))]
    slow = {}
    for i in hon:
        t = by[i]; slow.setdefault(t["proj"], []).append((done.get(i, now) - t["arr"]) / max(1, t["work"]))
    ms = [statistics.mean(v) for v in slow.values()]
    jain = sum(1 / x for x in ms) ** 2 / (len(ms) * sum((1 / x) ** 2 for x in ms))
    big_wait = sorted(started.get(i, now) - by[i]["arr"] for i in bigs) or [0]
    return dict(seed=seed, scen=scen, pol=pol, pred=pred, comps=sorted(comps), done=len(done), n=len(tasks),
                makespan=now, miss=sum(1 for i in hon if done.get(i, 10**9) > by[i]["dl"]),
                big_miss=sum(1 for i in bigs if done.get(i, 10**9) > by[i]["dl"]), n_big=len(bigs),
                wait_p50=pct(waits, .5), wait_p99=pct(waits, .99), max_wait=waits[-1],
                big_wait_p95=pct(big_wait, .95), starved=sum(1 for w in waits if w > STARVE),
                resp_p95=pct(resp, .95), jain=round(jain, 4),
                throughput=round(100 * len(done) / max(1, now), 3), cpu_over=cpu_over,
                budget_over=sum(1 for a in range(6) if AG[a][5] is not None and spent[a] > AG[a][5]))
