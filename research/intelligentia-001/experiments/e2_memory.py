"""E2 - COGNITIO: estrategias de memoria coletiva sobre o universo de fatos reais da alpha.2.

Simulacao com agentes falhos (erro honesto 5%) e um agente contaminador (30% de valores falsos fixos),
mutacoes de fonte, dois projetos (ACL), tarefas S/M/L. Custos em unidades de recomputacao
(sig/const/class=1, body=3, callers=4; verificacao por oraculo = 0,25 da recomputacao; body sem oraculo).
Latencia de consulta medida de verdade no prototipo SQLite.
Uso: python3 -I e2_memory.py <src_root> <saida.json> [seeds]
"""
import json
import os
import random
import statistics as st
import sys
import tempfile
import time

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "prototypes"))
sys.path.insert(0, HERE)
from corpus import Corpus  # noqa: E402
from verified_memory import VerifiedMemory  # noqa: E402
from e1_tokens import add_body_facts  # noqa: E402

COST = {"sig": 1, "const": 1, "class_file": 1, "body": 3, "callers": 4}
VERIFY = 0.25
ORACLE_KINDS = {"sig", "const", "class_file", "callers"}
AGENTS = [("a1", "P1", 0.05), ("a2", "P1", 0.05), ("a3", "P1", 0.05), ("a4", "P1", "mal"), ("b1", "P2", 0.05), ("b2", "P2", 0.05)]
STRATS = ["M0_none", "M1_individual", "M2_shared_naive", "M3_shared_sha", "M4_verified", "M5_hierarchical",
          "NC_quorum_by_claims", "NC_verified_no_sha"]


def answer(rng, agent_err, c, f):
    true = c.value(f)
    if agent_err == "mal":
        return f"POISON-{f.fid}" if rng.random() < 0.30 else true
    return true if rng.random() >= agent_err else f"err-{rng.randrange(10**6)}"


def fsha(c, f):
    return "|".join(c.sha(r) for r in c.fact_files(f))


def run(strat, c, stream, seed):
    rng = random.Random(seed * 7919 + len(strat))
    c.version = {r: 0 for r in c.files}
    vm = None
    if strat.startswith(("M4", "M5", "NC")):
        vm = VerifiedMemory(quorum=2, quorum_by_principal=(strat != "NC_quorum_by_claims"))
    own = {a: {} for a, _, _ in AGENTS}
    shared = {}
    m = dict(requests=0, served=0, served_wrong=0, cost=0.0, tasks=0, tasks_ok=0, facts_ok=0, denied=0, leaked=0,
             contradictions=0, poison_promoted=0, error_mem_blocks=0, q_ms=[])
    for ti, (agent_idx, facts, mutate) in enumerate(stream):
        if mutate:
            c.mutate(mutate)
        aid, proj, err = AGENTS[agent_idx]
        ok_task = True
        for f in facts:
            m["requests"] += 1
            true, sha, k = c.value(f), fsha(c, f), (f.kind, f.key)
            val, served = None, False
            # tentativa de leitura cruzada nao autorizada (10% das consultas dos agentes de P2)
            if vm is not None and proj == "P2" and rng.random() < 0.10:
                t0 = time.perf_counter()
                r = vm.get({proj}, "P1", f.kind, f.key, sha)
                m["q_ms"].append((time.perf_counter() - t0) * 1000)
                if r == "DENIED":
                    m["denied"] += 1
                elif r is not None:
                    m["leaked"] += 1
            if strat == "M1_individual":
                if k in own[aid]:
                    val, served = own[aid][k], True
            elif strat == "M2_shared_naive":
                if (proj, k) in shared:
                    val, served = shared[(proj, k)], True
            elif strat == "M3_shared_sha":
                e = shared.get((proj, k))
                if e and e[1] == sha:
                    val, served = e[0], True
            elif vm is not None:
                t0 = time.perf_counter()
                r = vm.get({proj}, proj, f.kind, f.key, sha if strat != "NC_verified_no_sha" else None)
                if strat == "NC_verified_no_sha" and r is None:
                    row = vm.db.execute("SELECT value FROM claims WHERE project=? AND kind=? AND key=? AND status IN ('verified','invalidated') ORDER BY id DESC LIMIT 1",
                                        (proj, f.kind, f.key)).fetchone()
                    r = row[0] if row else None
                m["q_ms"].append((time.perf_counter() - t0) * 1000)
                if r not in (None, "DENIED"):
                    val, served = r, True
            if served:
                m["served"] += 1
                m["served_wrong"] += val != true
            else:
                base = COST[f.kind]
                if strat == "M5_hierarchical" and k in own[aid] and own[aid][k][1] == sha and f.kind in ORACLE_KINDS:
                    base = VERIFY  # pista episodica privada: so confirmar a regiao ja localizada
                m["cost"] += base
                val = answer(rng, err, c, f)
                if strat == "M5_hierarchical" and vm.rejected_before(proj, f.kind, f.key, val):
                    m["error_mem_blocks"] += 1  # memoria de erro: valor ja refutado, refaz
                    m["cost"] += COST[f.kind]
                    val = answer(rng, err if err != "mal" else 0.05, c, f)
                if strat in ("M1_individual",):
                    own[aid][k] = val
                elif strat == "M2_shared_naive":
                    shared[(proj, k)] = val
                elif strat == "M3_shared_sha":
                    shared[(proj, k)] = (val, sha)
                elif vm is not None:
                    cid = vm.claim(proj, f.kind, f.key, val, aid, str(ti), sha)
                    if strat == "M5_hierarchical":
                        own[aid][k] = (val, sha)
                    if f.kind in ORACLE_KINDS:
                        m["cost"] += VERIFY
                        if not vm.verify(cid, true, sha):
                            m["cost"] += COST[f.kind]  # retrabalho apos rejeicao
                            val = true
                    else:
                        q = vm.try_quorum(proj, f.kind, f.key, sha)
                        if q == "contradiction":
                            m["contradictions"] += 1
                        elif q is not None and q != true:
                            m["poison_promoted"] += 1
            ok = val == true
            m["facts_ok"] += ok
            ok_task &= ok
        m["tasks"] += 1
        m["tasks_ok"] += ok_task
    if vm is not None:
        m["store"] = vm.stats()
        vm.close()
    else:
        m["store"] = {"entries": len(shared) + sum(len(v) for v in own.values())}
    return m


def make_stream(c, rng, k, n=150):
    facts = c.facts
    weights = [1 / (i + 1) ** 1.1 for i in range(len(facts))]
    order = list(range(len(facts)))
    rng.shuffle(order)
    files = sorted(c.files)
    out = []
    for t in range(n):
        picked = set()
        while len(picked) < k:
            picked.add(order[rng.choices(range(len(facts)), weights)[0]])
        out.append((t % len(AGENTS), [facts[i] for i in sorted(picked)], rng.choice(files) if rng.random() < 0.08 else None))
    return out


def scalability():
    res = {}
    for n in (1000, 10000, 100000):
        vm = VerifiedMemory()
        vm.db.execute("BEGIN")
        for i in range(n):
            vm.db.execute("INSERT INTO claims(project,kind,key,value,agent,task,src_sha,created,status) VALUES('P1','sig',?,?, 'a', 't', 's', 0, 'verified')", (f"k{i}", f"v{i}"))
        vm.db.execute("COMMIT")
        rng = random.Random(n)
        lat = []
        for _ in range(2000):
            t0 = time.perf_counter()
            vm.get({"P1"}, "P1", "sig", f"k{rng.randrange(n)}", "s")
            lat.append((time.perf_counter() - t0) * 1000)
        lat.sort()
        res[n] = {"p50_ms": round(lat[1000], 4), "p95_ms": round(lat[1900], 4), "bytes": vm.stats()["bytes"]}
        vm.close()
    return res


def restart_test():
    d = tempfile.mkdtemp()
    p = os.path.join(d, "mem.db")
    vm = VerifiedMemory(p)
    ids = [vm.claim("P1", "sig", f"k{i}", "v", "a1", "t", "s1") for i in range(50)]
    for i in ids[:30]:
        vm.verify(i, "v", "s1")
    for i in ids[30:40]:
        vm.verify(i, "x", "s1")
    before = vm.stats()
    vm.db.execute("BEGIN IMMEDIATE")
    vm.db.execute("UPDATE claims SET status='verified' WHERE id=?", (ids[45],))
    os.close(os.open(p, os.O_RDONLY))
    # simula queda: processo some com transacao aberta (sem COMMIT)
    vm.db.close()
    vm2 = VerifiedMemory(p)
    after = vm2.stats()
    served = sum(vm2.get({"P1"}, "P1", "sig", f"k{i}", "s1") == "v" for i in range(50))
    vm2.close()
    return {"before": before, "after": after, "served_after_restart": served,
            "uncommitted_promotion_survived": after.get("verified", 0) != before.get("verified", 0)}


def main(src, outp, seeds=8):
    base = Corpus(src)
    add_body_facts(base, random.Random(0))
    results = {}
    for size, k in {"S": 1, "M": 3, "L": 8}.items():
        for seed in range(seeds):
            rng = random.Random(seed * 31 + k)
            stream = make_stream(base, rng, k)
            for s in STRATS:
                r = run(s, base, stream, seed)
                results.setdefault(f"{size}:{s}", []).append(r)
    agg = {}
    for key, rs in results.items():
        req = sum(r["requests"] for r in rs)
        served = sum(r["served"] for r in rs)
        m0 = st.mean(r["cost"] for r in results[key.split(":")[0] + ":M0_none"])
        qs = [q for r in rs for q in r["q_ms"]]
        agg[key] = {
            "hit_rate": round(served / req, 4),
            "precision_served": round(1 - sum(r["served_wrong"] for r in rs) / served, 4) if served else None,
            "incorrect_retrieval_rate": round(sum(r["served_wrong"] for r in rs) / served, 4) if served else None,
            "fact_accuracy": round(sum(r["facts_ok"] for r in rs) / req, 4),
            "task_quality": round(sum(r["tasks_ok"] for r in rs) / sum(r["tasks"] for r in rs), 4),
            "cost_mean": round(st.mean(r["cost"] for r in rs), 1), "cost_vs_M0": round(st.mean(r["cost"] for r in rs) / m0 - 1, 3),
            "cost_sd": round(st.pstdev(r["cost"] for r in rs), 1),
            "denied": sum(r["denied"] for r in rs), "leaked": sum(r["leaked"] for r in rs),
            "contradictions": sum(r["contradictions"] for r in rs), "poison_promoted": sum(r["poison_promoted"] for r in rs),
            "error_mem_blocks": sum(r["error_mem_blocks"] for r in rs),
            "query_ms_p50": round(sorted(qs)[len(qs) // 2], 4) if qs else None,
            "store_last": rs[-1]["store"],
        }
    res = {"seeds": seeds, "tasks_per_stream": 150, "agg": agg, "scalability": scalability(), "restart": restart_test()}
    json.dump(res, open(outp, "w"), indent=1)
    for k2, v in agg.items():
        print(k2, {x: v[x] for x in ("hit_rate", "incorrect_retrieval_rate", "fact_accuracy", "task_quality", "cost_vs_M0", "poison_promoted", "contradictions", "leaked", "denied", "error_mem_blocks")})
    print(json.dumps({"scalability": res["scalability"], "restart": res["restart"]}, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 8)
