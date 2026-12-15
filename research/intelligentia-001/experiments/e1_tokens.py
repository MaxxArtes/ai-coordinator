"""E1 - EFFICIENCY COGNITIVA: bracos A-E sobre o codigo real da alpha.2 (89f3b4f).

Sem chamada de modelo. Bytes e evidencias sao reais (saida real das ferramentas simuladas sobre o
corpus); tokens sao ESTIMATIVAS calibradas na telemetria real da EFFICIENCY 002 (E0):
  tokens(resultado) = bytes / 2,17 + 233 por resultado;  prefixo por requisicao = valor real medido
  no braco equivalente (A=7703, B=8492 modo mediado local H, C/E=8217 alwaysLoad I, E_min=4645 D).
Uso: python3 -I e1_tokens.py <src_root> <saida.json> [seeds]
"""
import json
import os
import random
import statistics as st
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "prototypes"))
from corpus import Corpus  # noqa: E402

B_PER_TOK, PER_RESULT, OUT_PER_TURN, ANSWER_OUT = 2.17, 233, 80, 120
PREFIX = {"A": 7703, "B": 8492, "C": 8217, "D": 8492, "E": 8217, "E_min": 4645}
ENVELOPE = {"search": 531 / 429, "outline": 5261 / 2019, "read": 1209 / 824}  # format_compare EFF-002
TOOLSEARCH_BYTES, DENIED_BYTES, MEM_LINE = 1500, 220, 96


def tok(nbytes):
    return nbytes / B_PER_TOK + PER_RESULT if nbytes else 0


def name_of(f):
    if f.kind in ("sig", "body"):
        return f.key.split("::")[1].split("@")[0]
    if f.kind == "const":
        return f.key.split("::")[1]
    return f.key


class Memory:
    """Memoria verificada compartilhada: chave -> (valor, sha dos arquivos de evidencia)."""

    def __init__(self, check_sha=True, namespaced=True):
        self.d, self.check, self.ns = {}, check_sha, namespaced
        self.hits = self.stale_served = self.invalidated = 0

    def get(self, c, f):
        e = self.d.get(self.k(f))
        if not e:
            return None
        val, shas = e
        if self.check and any(c.sha(r) != s for r, s in shas.items()):
            del self.d[self.k(f)]
            self.invalidated += 1
            return None
        self.hits += 1
        if val != c.value(f):
            self.stale_served += 1
        return val

    def put(self, c, f, val):
        self.d[self.k(f)] = (val, {r: c.sha(r) for r in c.fact_files(f)})

    def k(self, f):
        return (f.kind, f.key) if self.ns else f.key

    def nbytes(self):
        return sum(len(str(k)) + len(v) + 64 * len(s) for k, (v, s) in self.d.items())


def run_task(arm, c, facts, mem, dyn=True):
    """Devolve trace: lista de turnos (bytes de resultado), evidencias entregues, respostas da memoria."""
    t0 = time.perf_counter()
    turns, ev, answered_mem = [], set(), {}
    todo = list(facts)
    rework = 0
    if mem is not None:
        mem_bytes = 0
        for f in list(todo):
            v = mem.get(c, f)
            mem_bytes += MEM_LINE
            if v is not None:
                answered_mem[f.fid] = v
                todo.remove(f)
    else:
        mem_bytes = 0

    def need(f):
        return not c.evidence(f) <= ev

    if arm == "A":
        b = 0
        for f in todo:
            out, e, _ = c.grep(name_of(f))
            b += len(out.encode())
            ev |= e
        turns.append(b)
        files = sorted({r for f in todo for r in c.fact_files(f)})
        b = 0
        for r in files:
            out, e = c.read_full(r)
            b += len(out.encode())
            ev |= e
        if files:
            turns.append(b)
        miss = [f for f in todo if need(f)]
        if miss:  # retrabalho: grep truncado -> le arquivos restantes
            rework += 1
            b = 0
            for f in miss:
                for r in c.fact_files(f):
                    out, e = c.read_full(r)
                    b += len(out.encode())
                    ev |= e
            turns.append(b)
    elif arm in ("B", "D", "D_naive"):
        first = TOOLSEARCH_BYTES + DENIED_BYTES + mem_bytes
        turns.append(first)
        if todo:
            b = 0
            for f in todo:
                out, e, _ = c.grep(name_of(f))
                b += len(out.encode()) * ENVELOPE["search"]
                ev |= e
            turns.append(b)
            files = sorted({r for f in todo for r in c.fact_files(f)})
            b = 0
            for r in files:
                out, _ = c.outline(r)
                b += len(out.encode()) * ENVELOPE["outline"]
            turns.append(b)
            b = 0
            for f in todo:
                for r, a, z in _ranges(c, f, dyn=True):
                    out, e = c.read_range(r, a, z, pad=2)
                    b += len(out.encode()) * ENVELOPE["read"]
                    ev |= e
            turns.append(b)
    else:  # C, E, E_min: mapa de simbolos sempre carregado, uma chamada em lote, formato compacto
        b = mem_bytes
        for f in todo:
            for r, a, z in _ranges(c, f, dyn=dyn):
                out, e = c.read_range(r, a, z, pad=0)
                b += len(out.encode())
                ev |= e
        turns.append(b)
        miss = [f for f in todo if need(f)]
        if miss:  # janela insuficiente -> retrabalho com intervalo completo
            rework += 1
            b = 0
            for f in miss:
                for r, a, z in _ranges(c, f, dyn=True):
                    out, e = c.read_range(r, a, z)
                    b += len(out.encode())
                    ev |= e
            turns.append(b)
    wall = (time.perf_counter() - t0) * 1000
    answers = {}
    for f in facts:
        if f.fid in answered_mem:
            answers[f.fid] = answered_mem[f.fid]
        elif c.evidence(f) <= ev:
            answers[f.fid] = c.value(f)
        else:
            answers[f.fid] = None
    return turns, answers, rework, wall, len(answered_mem)


def _ranges(c, f, dyn):
    if f.kind == "callers":
        return [(r, ln, ln) for r, ln in sorted(c.evidence(f))]
    lines = sorted(f.lines)
    if f.kind == "body" and not dyn:
        return [(f.file, lines[0], lines[0] + 2)]  # janela fixa pequena (controle)
    return [(f.file, lines[0], lines[-1])]


def cost(arm, turns, nfacts):
    """Estimativa de tokens: cada requisicao rele prefixo + contexto acumulado."""
    P = PREFIX[arm.split("_naive")[0]]
    total_in, ctx = 0, 0
    reqs = len(turns) + 1  # +1 requisicao final de resposta
    for b in turns:
        total_in += P + ctx
        ctx += OUT_PER_TURN + tok(b)
    total_in += P + ctx
    out = OUT_PER_TURN * len(turns) + ANSWER_OUT + 30 * nfacts
    return total_in, out, reqs


def add_body_facts(c, rng):
    from corpus import Fact
    nid = len(c.facts)
    for name, locs in sorted(c.defs.items()):
        for r, a, z in locs:
            if 6 <= z - a <= 60 and c.lines[r][a - 1].lstrip().startswith(("def ", "async def")) and not name.startswith("__"):
                c.facts.append(Fact(nid, "body", f"{r}::{name}@{a}#body", f"body{a}", r, range(a, z + 1)))
                nid += 1


def main(src, outp, seeds=10):
    sizes = {"S": 1, "M": 3, "L": 8}
    arms = ["A", "B", "C", "D", "E", "E_min", "D_naive", "C_fixed", "E_collide"]
    rows = []
    t_index = time.perf_counter()
    base = Corpus(src)
    index_ms = (time.perf_counter() - t_index) * 1000
    for seed in range(seeds):
        for size, k in sizes.items():
            rng = random.Random(1000 * seed + k)
            c = Corpus(src)
            add_body_facts(c, rng)
            facts = c.facts
            # popularidade Zipf: agentes perguntam repetidamente sobre os mesmos fatos centrais
            weights = [1 / (i + 1) ** 1.1 for i in range(len(facts))]
            order = list(range(len(facts)))
            rng.shuffle(order)
            stream = []
            for _ in range(40):
                picked = set()
                while len(picked) < k:
                    picked.add(order[rng.choices(range(len(facts)), weights)[0]])
                stream.append([facts[i] for i in sorted(picked)])
            muts = [rng.random() < 0.10 for _ in stream]
            mut_files = [rng.choice(sorted(c.files)) for _ in stream]
            for arm in arms:
                c.version = {r: 0 for r in c.files}
                mem = Memory(check_sha=not arm.endswith("_naive"), namespaced=arm != "E_collide") if arm in ("D", "E", "E_min", "D_naive", "E_collide") else None
                for ti, task in enumerate(stream):
                    if muts[ti]:
                        c.mutate(mut_files[ti])
                    real_arm = {"C_fixed": "C", "E_collide": "E"}.get(arm, arm)
                    turns, ans, rework, wall, n_mem = run_task(real_arm, c, task, mem, dyn=(arm != "C_fixed"))
                    truth = {f.fid: c.value(f) for f in task}
                    correct = sum(ans[f] == truth[f] for f in truth)
                    wrong = sum(ans[f] is not None and ans[f] != truth[f] for f in truth)
                    missing = sum(ans[f] is None for f in truth)
                    no_model = mem is not None and n_mem == len(task)
                    tin, tout, reqs = cost(real_arm, turns, len(task))
                    if mem is not None:
                        for f in task:
                            if ans[f.fid] is not None and ans[f.fid] == c.value(f) or arm.endswith("_naive") and ans[f.fid] is not None:
                                mem.put(c, f, ans[f.fid])
                    rows.append({"seed": seed, "size": size, "arm": arm, "task": ti, "req": reqs, "ctx_bytes": round(sum(turns)),
                                 "tok_in_est": round(tin), "tok_out_est": tout, "correct": correct, "wrong": wrong,
                                 "missing": missing, "n": len(task), "rework": rework, "wall_ms": round(wall, 3),
                                 "deterministic_answerable": bool(no_model)})
                if mem is not None:
                    rows.append({"seed": seed, "size": size, "arm": arm, "mem_summary": True, "hits": mem.hits,
                                 "stale_served": mem.stale_served, "invalidated": mem.invalidated, "mem_bytes": mem.nbytes()})
    # agregacao
    agg = {}
    for size in sizes:
        for arm in arms:
            rs = [r for r in rows if r.get("arm") == arm and r.get("size") == size and "req" in r]
            ms = [r for r in rows if r.get("arm") == arm and r.get("size") == size and r.get("mem_summary")]
            per_seed_tok = [sum(r["tok_in_est"] + r["tok_out_est"] for r in rs if r["seed"] == s) for s in range(seeds)]
            n = sum(r["n"] for r in rs)
            agg[f"{size}:{arm}"] = {
                "tasks": len(rs), "tok_total_est_per_task_med": st.median(r["tok_in_est"] + r["tok_out_est"] for r in rs),
                "tok_total_est_per_stream_mean": round(st.mean(per_seed_tok)), "tok_stream_sd": round(st.pstdev(per_seed_tok)),
                "ctx_bytes_per_task_med": st.median(r["ctx_bytes"] for r in rs), "requests_med": st.median(r["req"] for r in rs),
                "accuracy": round(sum(r["correct"] for r in rs) / n, 4), "wrong_rate": round(sum(r["wrong"] for r in rs) / n, 4),
                "missing_rate": round(sum(r["missing"] for r in rs) / n, 4), "rework_per_task": round(st.mean(r["rework"] for r in rs), 3),
                "retrieval_wall_ms_med": round(st.median(r["wall_ms"] for r in rs), 3),
                "tasks_answerable_without_model": round(st.mean(r["deterministic_answerable"] for r in rs), 3),
                "mem": {k: sum(m[k] for m in ms) for k in ("hits", "stale_served", "invalidated")} if ms else None,
                "mem_bytes_med": st.median(m["mem_bytes"] for m in ms) if ms else None,
            }
    for size in sizes:
        a = agg[f"{size}:A"]["tok_total_est_per_stream_mean"]
        for arm in arms:
            agg[f"{size}:{arm}"]["delta_vs_A"] = round(agg[f"{size}:{arm}"]["tok_total_est_per_stream_mean"] / a - 1, 3)
    res = {"note": "tokens = ESTIMATIVA calibrada (E0); bytes, evidencias, acerto e tempos sao medidos", "seeds": seeds,
           "facts": len(base.facts), "files": len(base.files), "index_build_ms": round(index_ms, 1), "agg": agg}
    json.dump({**res, "rows": rows}, open(outp, "w"))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 10)
