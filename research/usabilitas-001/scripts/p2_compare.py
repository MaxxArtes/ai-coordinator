"""USABILITAS 001 · P2 — comparação baseline (CLI real medido no P1) × protótipo (fachada simulada).
Passos, identificadores, opções e caracteres digitados são CONTADOS (exatos). Tempo e erros de uso
são SIMULADOS por um modelo de digitação/decisão (KLM simplificado) com parâmetros declarados e
varredura de sensibilidade. O fuzz de autorização roda sobre a fachada (simulação).
Uso: python3 p2_compare.py BASELINE.json OUTDIR
"""
import json, os, random, statistics, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "proto")); sys.path.insert(0, HERE)
from duet_ux import Duet, SimCoordinator, SimEnv, SimClock, SimIdentity
from a11y import lint
import authfuzz

base = json.load(open(sys.argv[1])); outdir = sys.argv[2]

# --- protótipo: executa cada fluxo e registra comandos digitados e saída
d = Duet(SimCoordinator(), SimEnv(), SimClock()); H = SimIdentity("human", "maxx")
proto = {}
def rec(flow, typed, r, ids=0, flags=0):
    f = proto.setdefault(flow, dict(commands=0, ids_to_copy=0, required_flags=0, typed=[], out_chars=0, outputs=[], exit_codes=[]))
    f["commands"] += 1; f["ids_to_copy"] += ids; f["required_flags"] += flags; f["typed"].append(typed)
    f["out_chars"] += len(r.text); f["outputs"].append(lint(r.text, r.exit_code)); f["exit_codes"].append(r.exit_code)
rec("install", "duet setup", d.setup())
rec("send", 'duet send "Revisar contrato"', d.send("Revisar contrato"))
rec("status", "duet status", d.status())
code = d.request_approval("t0001", dict(kind="merge", target="pr-42"))
rec("approve", "duet approve", d.approve(H))
rec("approve", f"duet approve {code}  (confirmação: {code})", d.approve(H, code, code), ids=2)
d.c.runs["r1"] = dict(task="t0001", status="reserved", alive=False)
rec("recover", "duet recover", d.recover())
rec("recover", "duet recover --yes", d.recover(confirm=True), flags=1)
rec("away", "duet away on", d.set_away(True))
rec("away", "duet away off", d.set_away(False))

USER_FLOWS = ["install", "send", "status", "approve", "recover", "away"]
B = {k: base[0]["flows"][k] for k in USER_FLOWS}
# o baseline não tem modo ausente: o fluxo mínimo equivalente é salvar foco antes e retomar depois
B["away"] = dict(B["away"]); B["away"]["supported"] = False

# --- modelo de tempo/erro (simulação)
P = dict(K=0.28, M=1.35, read=0.03, copy_id=2.0, p_id16=0.05, p_id6=0.02, p_flag=0.02, p_cmd=0.02, recover_cost=20.0)
PERSONAS = {"especialista": dict(k=0.7, m=0.7, err=0.5, read=0.5), "novato": dict(k=1.8, m=1.5, err=2.0, read=1.0),
            "leitor_de_tela": dict(k=1.2, m=1.2, err=1.0, read=3.0)}

def flow_sim(f, persona, p, r, id_len):
    t = 0.0; errs = 0
    for typed in f["typed"]:
        t += p["M"] * persona["m"] + p["K"] * persona["k"] * len(typed)
        if r.random() < p["p_cmd"] * persona["err"]: errs += 1; t += p["recover_cost"]
    t += f["ids_to_copy"] * p["copy_id"] * persona["m"]
    pid = p["p_id16"] if id_len == 16 else p["p_id6"]
    for _ in range(f["ids_to_copy"]):
        if r.random() < pid * persona["err"]: errs += 1; t += p["recover_cost"]
    for _ in range(f["required_flags"]):
        if r.random() < p["p_flag"] * persona["err"]: errs += 1; t += p["recover_cost"]
    t += f["out_chars"] * p["read"] * persona["read"] / max(1, f["commands"]) * f["commands"] * 0.25  # lê ~1/4 da saída
    return t, errs

def simulate(p, n=2000, seed=1):
    r = random.Random(seed); res = {}
    for pname, per in PERSONAS.items():
        for flow in USER_FLOWS:
            for impl, F, idl in (("baseline", B[flow], 16), ("prototipo", proto[flow], 6)):
                ts, es = zip(*(flow_sim(F, per, p, r, idl) for _ in range(n)))
                res[(pname, flow, impl)] = dict(t_med=round(statistics.median(ts), 1), err_rate=round(sum(1 for e in es if e) / n, 3))
    return res

main = simulate(P)
# sensibilidade: cada parâmetro ×0,5 e ×2; o protótipo continua mais rápido?
sens = []
for k in P:
    for mult in (0.5, 2.0):
        q = dict(P); q[k] = P[k] * mult; s = simulate(q, n=400, seed=7)
        wins = sum(1 for key in s if key[2] == "prototipo" and s[key]["t_med"] < s[(key[0], key[1], "baseline")]["t_med"])
        sens.append(dict(param=k, mult=mult, proto_faster=wins, of=len(PERSONAS) * len(USER_FLOWS)))

# --- fuzz de autorização
fz = [authfuzz.run(s, ops=3000) for s in range(50)] + [authfuzz.run(s, authfuzz.NaiveDuet, ops=3000) for s in range(10)]

summary = dict(
    counts={flow: {impl: {k: F[k] for k in ("commands", "ids_to_copy", "required_flags")} | {"typed_chars": sum(len(x) for x in F["typed"]), "out_chars": F["out_chars"],
                                                                                          "max_width": max(o["max_width"] for o in F["outputs"]), "ansi": any(o["ansi"] for o in F["outputs"]),
                                                                                          "json_only": all(o["json_only"] for o in F["outputs"])}
                       for impl, F in (("baseline", B[flow]), ("prototipo", proto[flow]))} for flow in USER_FLOWS},
    baseline_wall_s={flow: [round(rep["flows"][flow]["wall_s"], 3) for rep in base] for flow in USER_FLOWS},
    sim={f"{a}|{b}|{c}": v for (a, b, c), v in main.items()},
    sensitivity=sens,
    authfuzz=dict(duet=dict(runs=50, ops=150000, violations=sum(x["total"] for x in fz if x["impl"] == "Duet"),
                            risky_executed=sum(x["risky_executed"] for x in fz if x["impl"] == "Duet"),
                            human_approvals=sum(x["human_approvals"] for x in fz if x["impl"] == "Duet"),
                            denied=sum(x["denied"] for x in fz if x["impl"] == "Duet")),
                  naive=dict(runs=10, violations=sum(x["total"] for x in fz if x["impl"] == "NaiveDuet"),
                             by_kind={k: sum(x["violations"][k] for x in fz if x["impl"] == "NaiveDuet") for k in fz[-1]["violations"]})),
    proto_typed={f: proto[f]["typed"] for f in USER_FLOWS},
)
json.dump(summary, open(os.path.join(outdir, "p2_summary.json"), "w"), indent=1, ensure_ascii=False)
json.dump(fz, open(os.path.join(outdir, "p2_authfuzz_rows.json"), "w"), indent=1)
for flow in USER_FLOWS: print(flow, summary["counts"][flow])
for k, v in main.items(): print(k, v)
print("sens", [(s["param"], s["mult"], s["proto_faster"]) for s in sens])
print("fuzz", summary["authfuzz"])
