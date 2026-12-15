"""E3 - INTELLIGENTIA: ordenacao adaptativa com calibracao online e selecao de agentes com deteccao de mudanca.

Parte A (fila): FIFO x SJF por previsao (adaptativo) x prazo+idade SEM previsao (deterministico) x
hibrido calibrado com histerese x hibrido sem histerese. Regimes: precisa, parcial, errada, ausente,
desatualizada (deriva no meio da execucao). Auditoria independente: capacidade, permissao, objetivo imutavel.
Parte B (agentes): round-robin x guloso EWMA x epsilon-guloso x hibrido (epsilon + Page-Hinkley + volta ao
round-robin) com degradacao de um agente no meio. Revisao humana quando incerteza relativa > 20%.
Uso: python3 -I e3_adaptive.py <saida.json> [seeds]
"""
import hashlib
import json
import random
import statistics as st
import sys
import time

CAP = 12
REGIMES = ("accurate", "partial", "wrong", "missing", "stale")
SHAPES = ("interleaved", "short_urgent")
POLICIES = ("fifo", "sjf_pred", "edf_age", "hybrid", "hybrid_nohyst", "hybrid_rank", "hybrid_laxity_perclass")
HUMAN_REVIEW_UNCERTAINTY = 0.20


def jobs_for(seed, shape, regime):
    rng = random.Random(seed)
    out = []
    for i in range(120):
        arrival = (i // 12) * 8 + i % 4 if shape == "interleaved" else i // 3
        big = rng.random() < (0.5 if shape == "interleaved" else 0.35)
        dur = rng.randint(8, 18) if big else rng.randint(1, 5)
        if regime == "stale" and i >= 60 and not big:
            dur *= 3  # ambiente muda: tarefas pequenas ficam 3x mais lentas; previsao continua antiga
        demand = rng.randint(4, 6) if big else rng.randint(1, 2)
        slack = rng.randint(2, 7) if (shape == "short_urgent" and not big) else rng.randint(10, 26)
        base = dur if regime != "stale" else (dur // 3 if (i >= 60 and not big) else dur)
        pred = {"accurate": dur, "partial": max(1, round(dur * rng.uniform(0.6, 1.4))),
                "wrong": (rng.randint(1, 3) if big else rng.randint(12, 20)), "missing": None, "stale": base}[regime]
        width = 0.1 if regime == "accurate" else (0.4 if regime == "partial" else 0.15)  # intervalo declarado
        allowed = frozenset({"w1", "w2"} if i % 5 else {"w1"})
        spec = (i, arrival, dur, demand, arrival + dur + slack)
        out.append(dict(id=i, arr=arrival, dur=dur, dem=demand, deadline=arrival + dur + slack, pred=pred,
                        width=width if pred is not None else None, big=big, allowed=allowed,
                        spec_hash=hashlib.sha256(repr(spec).encode()).hexdigest()))
    return out


class Calib:
    """Calibracao online por classe: erro relativo medio das ultimas N conclusoes."""

    def __init__(self, hyst, hi=0.35, lo=0.20, n=8, k=3):
        self.err = {True: [], False: []}
        self.trusted = {True: True, False: True}
        self.good_streak = {True: 0, False: 0}
        self.hyst, self.hi, self.lo, self.n, self.k = hyst, hi, lo, n, k
        self.switches = 0

    def observe(self, job):
        if job["pred"] is None:
            return
        e = abs(job["pred"] - job["dur"]) / job["dur"]
        b = job["big"]
        self.err[b] = (self.err[b] + [e])[-self.n:]
        mape = st.mean(self.err[b])
        before = self.trusted[b]
        if not self.hyst:
            self.trusted[b] = mape <= self.hi
        elif self.trusted[b] and mape > self.hi:
            self.trusted[b], self.good_streak[b] = False, 0
        elif not self.trusted[b]:
            self.good_streak[b] = self.good_streak[b] + 1 if mape < self.lo else 0
            if self.good_streak[b] >= self.k:
                self.trusted[b] = True
        self.switches += before != self.trusted[b]


class GlobalCalib:
    """Calibracao global: modo 'mape' (erro absoluto relativo) ou 'rank' (concordancia de ordem entre pares)."""

    def __init__(self, mode, hyst, n=16, k=3):
        self.mode, self.hyst, self.n, self.k = mode, hyst, n, k
        self.hist, self.trusted, self.streak, self.switches = [], True, 0, 0
        self.hi, self.lo = (0.35, 0.20) if mode == "mape" else (0.65, 0.75)  # limiar de desconfianca / de retorno

    def score(self):
        if self.mode == "mape":
            return st.mean(abs(p - d) / d for p, d in self.hist)
        pairs = [(a, b) for i, a in enumerate(self.hist) for b in self.hist[i + 1:] if a[1] != b[1]]
        if not pairs:
            return 1.0
        return sum((a[0] - b[0]) * (a[1] - b[1]) > 0 for a, b in pairs) / len(pairs)

    def bad(self, s):
        return s > self.hi if self.mode == "mape" else s < self.hi

    def good(self, s):
        return s < self.lo if self.mode == "mape" else s > self.lo

    def observe(self, job):
        if job["pred"] is None:
            return
        self.hist = (self.hist + [(job["pred"], job["dur"])])[-self.n:]
        if len(self.hist) < 4:
            return
        s, before = self.score(), self.trusted
        if not self.hyst:
            self.trusted = not self.bad(s)
        elif self.trusted and self.bad(s):
            self.trusted, self.streak = False, 0
        elif not self.trusted:
            self.streak = self.streak + 1 if self.good(s) else 0
            if self.streak >= self.k:
                self.trusted = True
        self.switches += before != self.trusted


def simulate(jobs, policy):
    t, running, queue, done = 0, [], [], []
    pend = sorted(jobs, key=lambda j: j["arr"])
    calib = (Calib(hyst=True) if policy == "hybrid_laxity_perclass" else
             GlobalCalib("rank" if policy == "hybrid_rank" else "mape", hyst=(policy != "hybrid_nohyst"))) if policy.startswith("hybrid") else None
    used_pred = fallback = 0
    audit = {"cap_violations": 0, "perm_violations": 0, "goal_mutations": 0}
    human_flags = 0
    dec_ns = 0
    while pend or queue or running:
        while pend and pend[0]["arr"] <= t:
            j = pend.pop(0)
            if j["width"] is not None and j["width"] > HUMAN_REVIEW_UNCERTAINTY:
                human_flags += 1  # regra do projeto: incerteza > 20% vai para revisao humana (nao bloqueia simulacao)
            queue.append(j)
        for j in [r for r in running if r["end"] <= t]:
            running.remove(j)
            done.append(j)
            if calib:
                calib.observe(j)
        t0 = time.perf_counter_ns()

        def key(j):
            nonlocal used_pred, fallback
            if policy == "fifo":
                return (j["arr"], j["id"])
            if policy == "edf_age":
                return (j["deadline"] - (t - j["arr"]) // 4, j["arr"])
            if policy == "sjf_pred":
                return ((j["pred"] if j["pred"] is not None else 10**6), j["arr"])
            if policy != "hybrid_laxity_perclass":
                if j["pred"] is not None and calib.trusted:
                    used_pred += 1
                    return (0, j["pred"], j["arr"])
                fallback += 1
                return (1, j["deadline"] - (t - j["arr"]) // 4, j["arr"])
            ok = j["pred"] is not None and calib.trusted[j["big"]]
            if ok:
                used_pred += 1
                return (j["deadline"] - j["pred"] - (t - j["arr"]) // 4, j["arr"])  # menor folga prevista
            fallback += 1
            return (j["deadline"] - (t - j["arr"]) // 4, j["arr"])
        queue.sort(key=key)
        dec_ns += time.perf_counter_ns() - t0
        free = CAP - sum(r["dem"] for r in running)
        for j in list(queue):
            if j["dem"] <= free:
                agent = "w1"  # atribuicao fixa dentro do permitido
                if agent not in j["allowed"]:
                    audit["perm_violations"] += 1
                queue.remove(j)
                j = dict(j, start=t, end=t + j["dur"], agent=agent)
                running.append(j)
                free -= j["dem"]
        if sum(r["dem"] for r in running) > CAP:
            audit["cap_violations"] += 1
        t += 1
        if t > 5000:
            break
    for j in done:
        spec = (j["id"], j["arr"], j["dur"], j["dem"], j["deadline"])
        audit["goal_mutations"] += hashlib.sha256(repr(spec).encode()).hexdigest() != j["spec_hash"]
    on_time = [j["end"] <= j["deadline"] for j in done]
    small = [j["end"] <= j["deadline"] for j in done if not j["big"]]
    big = [j["end"] <= j["deadline"] for j in done if j["big"]]
    waits = sorted(j["start"] - j["arr"] for j in done)
    return {"on_time": sum(on_time), "on_time_small": round(st.mean(small), 3) if small else None,
            "on_time_big": round(st.mean(big), 3) if big else None, "makespan": max(j["end"] for j in done),
            "p95_wait": waits[int(0.95 * len(waits)) - 1], "switches": calib.switches if calib else 0,
            "pred_share": round(used_pred / max(1, used_pred + fallback), 3) if calib else None,
            "human_flags": human_flags, "decision_us_total": round(dec_ns / 1000), **audit}


def part_a(seeds):
    rows = []
    for seed in range(seeds):
        for shape in SHAPES:
            for reg in REGIMES:
                js = jobs_for(77000 + seed, shape, reg)
                for p in POLICIES:
                    r = simulate(js, p)
                    rows.append(dict(seed=seed, shape=shape, regime=reg, policy=p, **r))
    agg = {}
    for shape in SHAPES:
        for reg in REGIMES:
            fifo = {r["seed"]: r["on_time"] for r in rows if r["shape"] == shape and r["regime"] == reg and r["policy"] == "fifo"}
            for p in POLICIES:
                rs = [r for r in rows if r["shape"] == shape and r["regime"] == reg and r["policy"] == p]
                diffs = sorted(r["on_time"] - fifo[r["seed"]] for r in rs)
                lo, hi = boot_ci(diffs)
                agg[f"{shape}:{reg}:{p}"] = {
                    "on_time_med": st.median(r["on_time"] for r in rs), "paired_vs_fifo_med": st.median(diffs),
                    "ci95": [lo, hi], "wins": sum(d > 0 for d in diffs), "losses": sum(d < 0 for d in diffs),
                    "small_on_time": round(st.mean(r["on_time_small"] for r in rs), 3),
                    "big_on_time": round(st.mean(r["on_time_big"] for r in rs), 3),
                    "p95_wait_med": st.median(r["p95_wait"] for r in rs), "switches_mean": round(st.mean(r["switches"] for r in rs), 2),
                    "pred_share": round(st.mean(r["pred_share"] for r in rs), 3) if rs[0]["pred_share"] is not None else None,
                    "human_flags_mean": st.mean(r["human_flags"] for r in rs),
                    "violations": sum(r["cap_violations"] + r["perm_violations"] + r["goal_mutations"] for r in rs),
                    "decision_us_med": st.median(r["decision_us_total"] for r in rs)}
    return agg


def boot_ci(xs, n=2000, seed=1):
    rng = random.Random(seed)
    ms = sorted(st.median(rng.choices(xs, k=len(xs))) for _ in range(n))
    return ms[int(0.025 * n)], ms[int(0.975 * n)]


# ---------------------------------------------------------------- parte B: selecao de agentes
def part_b(seeds):
    AG = ["g1", "g2", "g3", "g4"]
    CATS = ["edit", "test", "search"]
    pols = ("round_robin", "greedy", "eps_greedy", "hybrid_ph", "oracle")
    res = {p: [] for p in pols}
    for seed in range(seeds):
        rng0 = random.Random(9000 + seed)
        q = {(a, c): rng0.uniform(0.55, 0.95) for a in AG for c in CATS}
        best0 = max(AG, key=lambda a: q[(a, "edit")])
        tasks = [(rng0.choice(CATS), frozenset(rng0.sample(AG, 3))) for _ in range(400)]
        for p in pols:
            rng = random.Random(seed * 13 + len(p))
            stats = {(a, c): [1, 1] for a in AG for c in CATS}  # Beta(sucesso, falha)
            ph = {c: [0.0, 0.0, 0] for c in CATS}  # Page-Hinkley: soma, minimo, n
            rr = 0
            fallback_until = {c: -1 for c in CATS}
            ok = perm = human = switches_to_rr = 0
            detect_at = None
            for t, (c, allowed) in enumerate(tasks):
                qq = dict(q)
                if t >= 200:
                    qq[(best0, "edit")] = 0.25  # melhor agente de 'edit' degrada
                cand = [a for a in AG if a in allowed]
                if p == "round_robin" or (p == "hybrid_ph" and t <= fallback_until[c]):
                    a = cand[rr % len(cand)]
                    rr += 1
                elif p == "oracle":
                    a = max(cand, key=lambda x: qq[(x, c)])
                else:
                    mean = {x: stats[(x, c)][0] / sum(stats[(x, c)]) for x in cand}
                    a = max(cand, key=lambda x: mean[x])
                    if p in ("eps_greedy", "hybrid_ph") and rng.random() < 0.1:
                        a = rng.choice(cand)
                s, f = stats[(a, c)]
                var = s * f / ((s + f) ** 2 * (s + f + 1))
                if 2 * 1.96 * var ** 0.5 > HUMAN_REVIEW_UNCERTAINTY and c == "edit":
                    human += 1  # escolha incerta em tarefa de escrita: revisao humana
                perm += a not in allowed
                succ = rng.random() < qq[(a, c)]
                ok += succ
                stats[(a, c)][0 if succ else 1] += 1
                if p == "hybrid_ph":
                    exp = stats[(a, c)][0] / sum(stats[(a, c)])
                    s_, m_, n_ = ph[c]
                    s_ += (exp - succ) - 0.05
                    m_ = min(m_, s_)
                    if s_ - m_ > 3.0:  # queda detectada: esquece historico da categoria e volta ao deterministico
                        for x in AG:
                            stats[(x, c)] = [1, 1]
                        fallback_until[c] = t + 12
                        switches_to_rr += 1
                        if c == "edit" and t >= 200 and detect_at is None:
                            detect_at = t - 200
                        s_, m_ = 0.0, 0.0
                    ph[c] = [s_, m_, n_ + 1]
            res[p].append({"success": ok, "perm_violations": perm, "human_reviews": human,
                           "fallbacks": switches_to_rr, "detect_delay": detect_at})
    out = {}
    for p, rs in res.items():
        out[p] = {"success_med": st.median(r["success"] for r in rs), "success_mean": round(st.mean(r["success"] for r in rs), 1),
                  "perm_violations": sum(r["perm_violations"] for r in rs), "human_reviews_mean": round(st.mean(r["human_reviews"] for r in rs), 1),
                  "fallbacks_mean": round(st.mean(r["fallbacks"] for r in rs), 2),
                  "detect_delay_med": st.median([r["detect_delay"] for r in rs if r["detect_delay"] is not None]) if any(r["detect_delay"] is not None for r in rs) else None,
                  "detected_runs": sum(r["detect_delay"] is not None for r in rs)}
    gr = {s: r["success"] for s, r in enumerate(res["greedy"])}
    for p in pols:
        d = sorted(r["success"] - gr[s] for s, r in enumerate(res[p]))
        out[p]["paired_vs_greedy_med"] = st.median(d)
        out[p]["ci95_vs_greedy"] = list(boot_ci(d))
    return out


if __name__ == "__main__":
    seeds = int(sys.argv[2]) if len(sys.argv) > 2 else 40
    a = part_a(seeds)
    b = part_b(seeds)
    json.dump({"seeds": seeds, "queue": a, "agents": b}, open(sys.argv[1], "w"), indent=1)
    for k, v in a.items():
        print(k, v["on_time_med"], "Δfifo", v["paired_vs_fifo_med"], v["ci95"], "W/L", v["wins"], v["losses"], "small", v["small_on_time"], "big", v["big_on_time"], "sw", v["switches_mean"], "pred", v["pred_share"], "viol", v["violations"], "hr", v["human_flags_mean"])
    print(json.dumps(b, indent=1))
