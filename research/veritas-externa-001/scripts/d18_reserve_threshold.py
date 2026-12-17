"""DUET-018: limiar de reserva anti-inanição do despacho adaptativo (A-adaptive, PROBATIO 002).
Simulação em tempo discreto (sem agentes reais). Compara: sem reserva, reserva atual (fila à frente),
idade fixa, dinâmica e dependente de confiança, com e sem 'fixar' a tarefa reservada quando a CPU esvazia.
  python3 d18_reserve_threshold.py --seeds 1,2,3,4,5 --out data/d18/results.json
"""
from __future__ import annotations
import argparse, json, math, random, statistics, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _probatio_adaptive_dispatch import Dispatcher, Task, make_dispatcher


class AgeReserve(Dispatcher):
    """Correção proposta P-A18: a reserva vale para a tarefa bloqueada MAIS ANTIGA cuja idade passou do
    limiar, esteja onde estiver na ordem EDF; enquanto ela espera, nada novo começa localmente; quando a
    carga zera, ela é a próxima (fixada). threshold(t, ctx) decide o limiar."""
    def __init__(self, threshold, pin=True, **kw):
        super().__init__(**kw)
        self.th = threshold
        self.pin = pin
        self.pinned = None
        self.reservations = 0

    def pick_local(self, queue, now, local_load, ctx=None):
        if self.pinned is not None:
            pt = next((t for t in queue if t.id == self.pinned), None)
            if pt is None:
                self.pinned = None
            elif local_load == 0:
                self.pinned = None
                return pt
            elif local_load + self.weight(pt) <= self.cap:
                self.pinned = None
                return pt
            else:
                return None  # segura a CPU para a reservada
        if "cpu" in self.comps and local_load > 0:
            blocked = [t for t in queue if local_load + self.weight(t) > self.cap]
            if blocked:
                old = min(blocked, key=lambda t: (t.arrival, t.id))
                if now - old.arrival >= self.th(old, ctx or {}, self):
                    self.reservations += 1
                    self._event("reserve", old.id, round(now - old.arrival, 1))
                    if self.pin:
                        self.pinned = old.id
                    return None
        # sem reserva: comportamento original mas sem o ramo reserve_after antigo
        for t in self.order(queue, now):
            if "cpu" in self.comps and local_load > 0 and local_load + self.weight(t) > self.cap:
                continue
            return t
        return None


def confidence(d, t):
    r = d.ratio.get(t.project, 1.0)
    return math.exp(-abs(math.log(r)))  # 1 = estimativas do projeto batem com o real


POLICIES = {
    "none": lambda: make_dispatcher("gov_rec", cpu_capacity=2, reserve_after=None),
    "current_hol_1000": lambda: make_dispatcher("gov_rec", cpu_capacity=2, reserve_after=1000),
    "age_fixed_200": lambda: AgeReserve(lambda t, c, d: 200, cpu_capacity=2),
    "age_fixed_500": lambda: AgeReserve(lambda t, c, d: 500, cpu_capacity=2),
    "age_fixed_1000": lambda: AgeReserve(lambda t, c, d: 1000, cpu_capacity=2),
    "age_fixed_500_nopin": lambda: AgeReserve(lambda t, c, d: 500, pin=False, cpu_capacity=2),
    # dinâmico: proporcional ao tamanho que se acredita ter a tarefa e à fila; limitado a [100, 1500]
    "dynamic_est_queue": lambda: AgeReserve(
        lambda t, c, d: min(1500, max(100, 5 * d.calibrated(t)[0] * (1 + c.get("qlen", 0) / 10))), cpu_capacity=2),
    # dinâmico pela folga do prazo: reserva quando consumiu 30% da folga (mín 100, máx 1500)
    "dynamic_slack": lambda: AgeReserve(
        lambda t, c, d: min(1500, max(100, 0.3 * (t.deadline - t.arrival - d.calibrated(t)[0]))), cpu_capacity=2),
    # dependente de confiança: estimativa confiável reserva cedo (300); pouco confiável espera até 3x
    "confidence": lambda: AgeReserve(
        lambda t, c, d: 300 * (1 + 2 * (1 - confidence(d, t))), cpu_capacity=2),
}


def workload(name, rng, horizon):
    """Gera (chegada, projeto, est_declarada, duracao_real, prazo)."""
    out = []
    light_rate = {"W3_overload": 0.70}.get(name, 0.5)
    for now in range(horizon):
        if rng.random() < light_rate:
            dur = 3 if not (name == "W6_behavior_change" and now > horizon // 2) else 6
            out.append((now, "A", 3.0, dur, now + 30))
        if now % 500 == 250:
            dl = now + (100000 if name == "W2_far_deadline" else 5000)
            est, dur, proj = 80.0, 80, "B"
            if name == "W4_misestimate" and rng.random() < 0.3:
                est = 3.0  # pesada declarada como leve (vai rodar como peso 1 e demorar 80)
            out.append((now, proj, est, dur, dl))
        if name == "W4_misestimate" and rng.random() < 0.02:
            out.append((now, "C", 80.0, 3, now + 400))  # leve declarada pesada (projeto C)
    return out


def simulate(policy, wl, rng, horizon, slots=3, outage=False):
    d = POLICIES[policy]()
    arrivals = sorted(wl)
    i, nid, queue, running = 0, 0, [], []
    meta = {}
    waits = {"heavy": [], "light": []}
    misses = 0; done = 0; idle_with_queue = 0; started = set()
    for now in range(horizon):
        while i < len(arrivals) and arrivals[i][0] <= now:
            a, proj, est, dur, dl = arrivals[i]
            t = Task(nid, proj, a, dl, est); meta[nid] = (dur, dur >= 40); queue.append(t); nid += 1; i += 1
        fin = [r for r in running if r[1] <= now]
        for tid, end, w, t in fin:
            d.observe(t, meta[tid][0]); done += 1
            if end > t.deadline: misses += 1
        running = [r for r in running if r[1] > now]
        cap_slots = slots if not (outage and (now // 1000) % 3 == 1) else 1
        while len(running) < cap_slots and queue:
            load = sum(w for _, _, w, _ in running)
            if isinstance(d, AgeReserve):
                p = d.pick_local(queue, now, load, {"qlen": len(queue)})
            else:
                p = d.pick_local(queue, now, load)
            if p is None:
                break
            queue.remove(p)
            dur, heavy = meta[p.id]
            waits["heavy" if heavy else "light"].append(now - p.arrival)
            running.append((p.id, now + dur, d.weight(p), p))
        if queue and len(running) < cap_slots:
            idle_with_queue += cap_slots - len(running)
    # tarefas que nunca começaram contam com espera = horizonte - chegada (censura)
    unstarted_heavy = [horizon - t.arrival for t in queue if meta[t.id][1]]
    hw = waits["heavy"] + unstarted_heavy
    lw = waits["light"]
    q = lambda xs, p: (sorted(xs)[min(len(xs) - 1, int(p * len(xs)))] if xs else None)
    return dict(heavy_n=len(hw), heavy_unstarted=len(unstarted_heavy), heavy_max_wait=max(hw) if hw else None,
                heavy_p95=q(hw, .95), heavy_p50=q(hw, .5), light_p50=q(lw, .5), light_p95=q(lw, .95),
                deadline_miss_pct=round(100 * misses / max(1, done), 2), idle_slot_ticks=idle_with_queue,
                reservations=getattr(d, "reservations", sum(1 for e in d.events if e[0] == "reserve")))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--seeds", default="1,2,3,4,5")
    ap.add_argument("--horizon", type=int, default=20000); ap.add_argument("--out", default="")
    ap.add_argument("--workloads", default="W1_steady,W2_far_deadline,W3_overload,W4_misestimate,W5_outage,W6_behavior_change")
    a = ap.parse_args()
    wls = a.workloads.split(",")
    res = {}
    for w in wls:
        for p in POLICIES:
            runs = []
            for s in [int(x) for x in a.seeds.split(",")]:
                rng = random.Random(f"{s}-{w}")
                wl = workload(w if w != "W5_outage" else "W1_steady", rng, a.horizon)
                runs.append(simulate(p, wl, random.Random(s), a.horizon, outage=(w == "W5_outage")))
            res[f"{w}|{p}"] = runs
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True); Path(a.out).write_text(json.dumps(res))
    def agg(runs, k):
        v = [r[k] for r in runs if r[k] is not None]
        return (round(statistics.mean(v), 1), round(statistics.pstdev(v), 1)) if v else (None, None)
    print("workload|policy  heavy_max  heavy_p95  unstarted  light_p95  miss%  idle  reserv")
    for key, runs in res.items():
        print(key, agg(runs, "heavy_max_wait"), agg(runs, "heavy_p95"), agg(runs, "heavy_unstarted"),
              agg(runs, "light_p95"), agg(runs, "deadline_miss_pct"), agg(runs, "idle_slot_ticks"), agg(runs, "reservations"))


if __name__ == "__main__":
    main()
