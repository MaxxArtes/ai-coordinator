"""E4 - Integracao e ablacao fatorial completa (2^4) + controles negativos.

Mecanismos: MEM (memoria compartilhada verificada e presa ao sha), SEL (recuperacao seletiva com mapa de
simbolos sempre carregado), LEARN (selecao de agente por acerto observado por tipo de fato, com fallback
deterministico ao detectar queda), SKIP (tarefa 100% coberta por memoria verificada e respondida sem
inferencia). Universo de fatos real (alpha.2). Tokens = ESTIMATIVA com o modelo do E1 (constantes da rodada
E1: B ~8,6 KB/fato em 5 requisicoes; C ~0,35 KB/fato em 2 requisicoes; prefixos reais da EFFICIENCY 002).
Controles negativos: memoria sem verificacao, memoria sem sha, aprendizagem sem fallback.
Uso: python3 -I e4_integration.py <src_root> <saida.json> [seeds]
"""
import itertools
import json
import os
import random
import statistics as st
import sys

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "prototypes"))
sys.path.insert(0, HERE)
from corpus import Corpus  # noqa: E402
from e1_tokens import add_body_facts, B_PER_TOK, PER_RESULT, OUT_PER_TURN  # noqa: E402

KINDS = ["sig", "const", "class_file", "body", "callers"]
ORACLE = {"sig", "const", "class_file", "callers"}
AGENTS = ["a1", "a2", "a3", "a4", "a5", "a6"]
FACT_BYTES = {"B": 8600, "C": 350}
REQS = {"B": 5, "C": 2}
PREFIX = {"B": 8492, "C": 8217}
MEM_LINE = 96


def task_tokens(mode, n_retrieve, n_mem):
    if n_retrieve == 0 and n_mem > 0 and mode == "skip":
        return 0
    arm = "C" if mode == "C" else "B"
    reqs = REQS[arm]
    per_turn = (FACT_BYTES[arm] * n_retrieve + MEM_LINE * n_mem) / max(1, reqs - 1)
    total, ctx = 0, 0
    for _ in range(reqs - 1):
        total += PREFIX[arm] + ctx
        ctx += OUT_PER_TURN + per_turn / B_PER_TOK + PER_RESULT
    return total + PREFIX[arm] + ctx + OUT_PER_TURN * reqs


def run(cfg, c, stream, seed, quality):
    MEM, SEL, LEARN, SKIP, mem_verify, mem_sha, learn_fallback = cfg
    rng = random.Random(seed)
    c.version = {r: 0 for r in c.files}
    mem = {}
    stats = {(a, k): [1, 1] for a in AGENTS for k in KINDS}
    ph = {k: [0.0, 0.0] for k in KINDS}
    fb_until = {k: -1 for k in KINDS}
    rr = 0
    out = {"tok": 0, "facts": 0, "ok": 0, "served": 0, "served_wrong": 0, "propagated": 0, "verify_units": 0.0,
           "skipped": 0, "windows": [[0, 0] for _ in range(3)], "stale_entries_end": 0}
    for ti, (facts, mut) in enumerate(stream):
        if mut:
            c.mutate(mut)
        n_mem = n_ret = 0
        for f in facts:
            true = c.value(f)
            sha = "|".join(c.sha(r) for r in c.fact_files(f))
            key = (f.kind, f.key)
            e = mem.get(key) if MEM else None
            if e and (not mem_sha or e[1] == sha):
                val, n_mem = e[0], n_mem + 1
                out["served"] += 1
                if val != true:
                    out["served_wrong"] += 1
                    out["propagated"] += e[2] != "self"  # erro de outro agente chegou a esta tarefa
            else:
                if e:
                    del mem[key]
                n_ret += 1
                # escolha do agente
                if LEARN and not (learn_fallback and ti <= fb_until[f.kind]):
                    a = max(AGENTS, key=lambda x: stats[(x, f.kind)][0] / sum(stats[(x, f.kind)]))
                    if rng.random() < 0.1:
                        a = rng.choice(AGENTS)
                else:
                    a = AGENTS[rr % len(AGENTS)]
                    rr += 1
                q = quality(a, f.kind, ti)
                val = true if rng.random() < q else f"err-{a}-{f.fid}"
                good = val == true
                if f.kind in ORACLE and MEM and mem_verify:
                    out["verify_units"] += 0.25  # verificacao contra a fonte (tambem corrige a resposta)
                    stats[(a, f.kind)][0 if good else 1] += 1
                    if not good:
                        val, good = true, True
                    mem[key] = (val, sha, a)
                elif MEM and not mem_verify:
                    mem[key] = (val, sha, a)
                    stats[(a, f.kind)][0 if good else 1] += 1  # sem verificacao o sinal tambem e o real (melhor caso)
                else:
                    stats[(a, f.kind)][0 if good else 1] += 1
                if LEARN and learn_fallback:
                    s, m = ph[f.kind]
                    s += (stats[(a, f.kind)][0] / sum(stats[(a, f.kind)]) - good) - 0.05
                    m = min(m, s)
                    if s - m > 3.0:
                        for x in AGENTS:
                            stats[(x, f.kind)] = [1, 1]
                        fb_until[f.kind] = ti + 10
                        s = m = 0.0
                    ph[f.kind] = [s, m]
            ok = val == true
            out["facts"] += 1
            out["ok"] += ok
            w = min(2, ti * 3 // len(stream))
            out["windows"][w][0] += 1
            out["windows"][w][1] += ok
        mode = ("skip" if SKIP and MEM and n_ret == 0 else ("C" if SEL else "B"))
        out["skipped"] += mode == "skip"
        out["tok"] += task_tokens(mode, n_ret, n_mem)
    byk = {(f.kind, f.key): f for f in c.facts}
    out["stale_entries_end"] = sum(1 for k, e in mem.items() if e[1] != "|".join(c.sha(r) for r in c.fact_files(byk[k])))
    out["acc_by_window"] = [round(o / n, 4) if n else None for n, o in out["windows"]]
    del out["windows"]
    return out


def main(src, outp, seeds=10):
    c = Corpus(src)
    add_body_facts(c, random.Random(0))
    rows = {}
    configs = {}
    for MEM, SEL, LEARN, SKIP in itertools.product((0, 1), repeat=4):
        if SKIP and not MEM:
            continue  # SKIP depende de MEM
        configs[f"MEM{MEM}_SEL{SEL}_LEARN{LEARN}_SKIP{SKIP}"] = (MEM, SEL, LEARN, SKIP, True, True, True)
    configs["NC_mem_unverified"] = (1, 1, 1, 1, False, True, True)
    configs["NC_mem_no_sha"] = (1, 1, 1, 1, True, False, True)
    configs["NC_learn_no_fallback"] = (1, 1, 1, 1, True, True, False)
    configs["NC_unverified_no_sha_no_fallback"] = (1, 1, 1, 1, False, False, False)
    for seed in range(seeds):
        rng = random.Random(4242 + seed)
        base_q = {(a, k): rng.uniform(0.80, 0.99) for a in AGENTS for k in KINDS}
        best_body = max(AGENTS, key=lambda a: base_q[(a, "body")])

        def quality(a, k, t, base_q=base_q, best_body=best_body):
            if a == "a6":
                return 0.6  # agente contaminador
            if t >= 150 and a == best_body and k == "body":
                return 0.3  # deriva: melhor agente de body degrada
            return base_q[(a, k)]
        weights = [1 / (i + 1) ** 1.1 for i in range(len(c.facts))]
        order = list(range(len(c.facts)))
        rng.shuffle(order)
        files = sorted(c.files)
        stream = []
        for _ in range(300):
            picked = set()
            while len(picked) < 3:
                picked.add(order[rng.choices(range(len(c.facts)), weights)[0]])
            stream.append(([c.facts[i] for i in sorted(picked)], rng.choice(files) if rng.random() < 0.08 else None))
        for name, cfg in configs.items():
            rows.setdefault(name, []).append(run(cfg, c, stream, seed, quality))
    agg = {}
    base = rows["MEM0_SEL0_LEARN0_SKIP0"]
    for name, rs in rows.items():
        agg[name] = {
            "tok_est_mean": round(st.mean(r["tok"] for r in rs)), "tok_vs_none": round(st.mean(r["tok"] for r in rs) / st.mean(r["tok"] for r in base) - 1, 3),
            "acc": round(sum(r["ok"] for r in rs) / sum(r["facts"] for r in rs), 4),
            "acc_paired_vs_none_med": round(st.median(r["ok"] / r["facts"] - b["ok"] / b["facts"] for r, b in zip(rs, base)), 4),
            "served_rate": round(sum(r["served"] for r in rs) / sum(r["facts"] for r in rs), 3),
            "served_wrong": sum(r["served_wrong"] for r in rs), "propagated_errors": sum(r["propagated"] for r in rs),
            "verify_units_mean": round(st.mean(r["verify_units"] for r in rs), 1),
            "tasks_without_inference": round(st.mean(r["skipped"] for r in rs) / 300, 3),
            "acc_by_window_mean": [round(st.mean(r["acc_by_window"][i] for r in rs), 4) for i in range(3)],
            "stale_entries_end_mean": round(st.mean(r["stale_entries_end"] for r in rs), 1)}
    # sinergia: ganho de tokens e acuracia de todos ligados vs soma dos ganhos isolados
    none = agg["MEM0_SEL0_LEARN0_SKIP0"]
    single = {m: agg[n] for m, n in (("MEM", "MEM1_SEL0_LEARN0_SKIP0"), ("SEL", "MEM0_SEL1_LEARN0_SKIP0"), ("LEARN", "MEM0_SEL0_LEARN1_SKIP0"))}
    allon = agg["MEM1_SEL1_LEARN1_SKIP1"]
    syn = {"tok_all_on": allon["tok_vs_none"], "tok_sum_single_plus_skip": round(sum(v["tok_vs_none"] for v in single.values()) + (agg["MEM1_SEL0_LEARN0_SKIP1"]["tok_vs_none"] - single["MEM"]["tok_vs_none"]), 3),
           "acc_all_on": round(allon["acc"] - none["acc"], 4), "acc_sum_single": round(sum(v["acc"] - none["acc"] for v in single.values()), 4)}
    leave_one_out = {m: {"tok_delta_when_removed": round(agg[n]["tok_vs_none"] - allon["tok_vs_none"], 3), "acc_delta_when_removed": round(agg[n]["acc"] - allon["acc"], 4)}
                     for m, n in (("MEM+SKIP", "MEM0_SEL1_LEARN1_SKIP0"), ("SEL", "MEM1_SEL0_LEARN1_SKIP1"), ("LEARN", "MEM1_SEL1_LEARN0_SKIP1"), ("SKIP", "MEM1_SEL1_LEARN1_SKIP0"))}
    res = {"seeds": seeds, "tasks": 300, "agg": agg, "synergy": syn, "leave_one_out": leave_one_out}
    json.dump(res, open(outp, "w"), indent=1)
    for k, v in agg.items():
        print(k, v)
    print(json.dumps({"synergy": syn, "leave_one_out": leave_one_out}, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 10)
