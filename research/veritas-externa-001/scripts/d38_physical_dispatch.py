"""DUET-038 · O despachante A-adaptive (main + A-adaptive + P-A18, árvore /home/claude/ma) com processos reais.
Mesma sequência de chegadas rodada de dois jeitos:
  sim  : relógio virtual de 1 ms, cada tarefa dura exatamente o declarado (o que DUET-018/027 mediram);
  fis  : relógio de parede, cada tarefa é trabalho de CPU real num pool de 4 processos (pesada = 2 processos).
3 vagas, teto de CPU 2 (leve pesa 1, pesada pesa 2), carga um pouco acima da capacidade (como W3): leves chegam a 30/s, a capacidade para leves é ~29/s descontadas as pesadas.
Políticas: sem reserva, HOL 1000 (regra antiga), idade 500, idade 1000 (P-A18).
Uso: python3 d38_physical_dispatch.py MODO SEED OUT.json   (MODO = sim | fis)"""
import json, multiprocessing as mp, random, sys, time
import os
TREE = os.environ.get("D38_TREE", "/home/claude/ma")
sys.path.insert(0, TREE + "/src")
from ai_coordinator.adaptive_dispatch import Dispatcher, Task
MODE, SEED = sys.argv[1], int(sys.argv[2]); HORIZON = 20000; SLOTS = 3
LIGHT, HEAVY = 60, 200
POL = {"none": dict(reserve_after=None, reserve_mode="age"), "hol1000": dict(reserve_after=1000, reserve_mode="hol"),
       "age500": dict(reserve_after=500, reserve_mode="age"), "age1000": dict(reserve_after=1000, reserve_mode="age")}
def trace(seed):
    rnd = random.Random(seed); out = []; t = 0.0; i = 0
    while t < HORIZON:
        t += rnd.expovariate(30 / 1000); out.append(Task(i, "p%d" % (i % 3), t, t + 300, LIGHT)); i += 1
    for k in range(1, int(HORIZON / 1500)):
        a = k * 1500 + rnd.uniform(-100, 100); out.append(Task(i, "heavy", a, a + 3000, HEAVY)); i += 1
    return sorted(out, key=lambda x: x.arrival)
def busy(ms):
    end = time.perf_counter() + ms / 1000
    while time.perf_counter() < end: pass
    return ms
def run(pol, pool):
    d = Dispatcher(cpu_capacity=2, aging=0.5, components=("cpu",), big_threshold=100, **POL[pol])
    arr = trace(SEED); q = []; running = []; starts = {}; ends = {}; idle = 0.0; ai = 0
    t0 = time.perf_counter(); now = 0.0; last = 0.0
    while now < HORIZON:
        if MODE == "fis":
            time.sleep(0.001); now = (time.perf_counter() - t0) * 1000
        else:
            now += 1
        load = sum(w for _, w, _ in running)
        if q and load < 2: idle += (2 - load) * (now - last)
        last = now
        keep = []
        for t, w, h in running:
            done = all(x.ready() for x in h) if MODE == "fis" else now >= starts[t.id] + (HEAVY if w == 2 else LIGHT)
            if done:
                ends[t.id] = now; d.observe(t, now - starts[t.id])
            else: keep.append((t, w, h))
        running = keep
        while ai < len(arr) and arr[ai].arrival <= now: q.append(arr[ai]); ai += 1
        while len(running) < SLOTS and q:
            load = sum(w for _, w, _ in running)
            t = d.pick_local(q, now, load)
            if t is None: break
            q.remove(t); w = d.weight(t); starts[t.id] = now
            h = [pool.apply_async(busy, (t.est,)) for _ in range(w)] if MODE == "fis" else []
            running.append((t, w, h))
    light_ids = {t.id for t in arr if t.project != "heavy"}
    heav = [t for t in arr if t.project == "heavy"]; lig = [t for t in arr if t.project != "heavy" and t.arrival < HORIZON - 2000]
    hw = [(starts[t.id] if t.id in starts else HORIZON) - t.arrival for t in heav]
    lw = sorted(starts[t.id] - t.arrival for t in lig if t.id in starts)
    dur = [ends[t.id] - starts[t.id] for t in heav if t.id in ends]
    ld = [ends[t.id] - starts[t.id] for t in arr if t.project != "heavy" and t.id in ends]
    return {"heavy_max_wait": round(max(hw), 1), "heavy_unstarted": sum(1 for t in heav if t.id not in starts), "heavies": len(heav),
            "light_p95_wait": round(lw[int(0.95 * len(lw))], 1) if lw else None, "lights_started": len(lw), "lights": len(lig),
            "idle_cpu_ms": round(idle), "heavy_real_ms_p50": round(sorted(dur)[len(dur) // 2], 1) if dur else None,
            "light_real_ms_p50": round(sorted(ld)[len(ld) // 2], 1) if ld else None,
            "reserve_events": sum(1 for e in d.events if e[0] == "reserve"),
            "reserve_on_light": sum(1 for e in d.events if e[0] == "reserve" and e[1] in light_ids),
            "reserve_on_heavy": sum(1 for e in d.events if e[0] == "reserve" and e[1] not in light_ids)}
if __name__ == "__main__":
    pool = mp.get_context("fork").Pool(4) if MODE == "fis" else None
    if pool: pool.map(busy, [1] * 8)
    res = {"mode": MODE, "seed": SEED, "tree": TREE}
    for p in POL:
        res[p] = run(p, pool); print(p, res[p], flush=True)
    json.dump(res, open(sys.argv[3], "w"), indent=1)
