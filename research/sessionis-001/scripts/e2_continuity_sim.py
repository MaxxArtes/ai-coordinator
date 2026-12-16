"""SESSIONIS 001 · E2 — continuidade entre mensagens com perda de contexto do cliente (simulação com o
protótipo real e relógio virtual). 100 sessões × 60 mensagens por opção e por taxa de perda de contexto
da conversa (0, 10%, 30% por mensagem); reinício do processo do cliente 1% por mensagem; 10% das mensagens
pedem execução; intervalos exponenciais (média 6 min) e 10% de pausas longas (30–120 min).
Conta: pedidos de TOTP ao humano por 100 mensagens (login + aprovação), espera extra por código já usado
no mesmo passo de 30 s, recusas indevidas, e exposição do identificador na conversa.
Uso: python3 -I e2_continuity_sim.py OUT.json"""
import json, os, random, statistics, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "proto"))
import sess as S
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from e1_attacks import build, Client

T0 = 1_800_000_000.0


def run(o, p_conv, seed):
    r = random.Random(seed * 7 + int(p_conv * 100))
    m, g, log = build(o, seed)
    c = Client(m, o, g)
    now = T0; prompts = waits = denials = exposures = 0
    def human_code():
        nonlocal now, waits, prompts
        prompts += 1
        step = int(now // 30)
        if step in g.used_steps:          # código deste passo já foi usado: humano espera o próximo
            waits += 1; now = (step + 1) * 30 + 1
        return S.totp(g.secret, now)
    def login():
        nonlocal exposures
        if o == "O1":
            return
        code = human_code()
        res = m.login(c.op, c.cl, code, now)
        if o == "O5":
            c.handle, c.key = res; c.ctr = 0
        else:
            c.handle = res
        if o == "O2":
            exposures += 1; c.transcript.append(f"sessão: {c.handle}")
    login()
    for k in range(60):
        gap = r.uniform(1800, 7200) if r.random() < 0.10 else r.expovariate(1 / 360)
        now += gap
        if r.random() < 0.01:                    # processo do cliente reiniciou: perde o que guardava
            c.handle = None; c.key = None; c.transcript.clear()
        if r.random() < p_conv:                  # conversa perdeu contexto
            c.transcript.clear()
            if o == "O2":
                c.handle = None
        if o in ("O4", "O5") and c.handle and m.hh(c.handle) in m.s and now - m.s[m.hh(c.handle)]["rotated"] > 1500:
            r2, why = m._session(c.req("read", {}, S.READ), now)
            if r2 is not None or why == "rotation_due":
                c.handle = m.rotate(c.handle, now)
        priv = r.random() < 0.10
        args = {"k": k}
        for attempt in range(2):
            if o != "O1" and not c.handle:
                login()
            if priv:
                if o == "O1":
                    ok, why = m.check(c.req("run", args, S.EXEC, totp=human_code()), now)
                else:
                    ap = None
                    code = human_code()
                    if o in ("O4", "O5"):
                        ap = m.approve(c.handle, "run", args, S.EXEC, code, now, client=c.cl, operator=c.op)
                    else:
                        ap = m.approve(c.handle, "run", args, S.EXEC, code, now)
                    ok, why = m.check(c.req("run", args, S.EXEC, approval=ap), now)
            else:
                ok, why = m.check(c.req("read", args, S.READ), now)
            if ok:
                break
            denials += 1; c.handle = None
    leaked = sum(1 for line in log.lines if "[redigido]" not in line and ("handle=" in line))
    return dict(option=o, p_conv=p_conv, seed=seed, prompts_per_100=round(prompts * 100 / 60, 2), code_waits=waits,
                legit_denials=denials, transcript_exposures=exposures, log_leaks=leaked)


def main():
    rows = [run(o, p, s) for o in ["O1", "O2", "O3", "O4", "O5"] for p in (0.0, 0.1, 0.3) for s in range(100)]
    json.dump(rows, open(sys.argv[1], "w"))
    ks = ["prompts_per_100", "code_waits", "legit_denials", "transcript_exposures", "log_leaks"]
    print("option,p_conv," + ",".join(f"{k}_mean" for k in ks))
    for o in ["O1", "O2", "O3", "O4", "O5"]:
        for p in (0.0, 0.1, 0.3):
            sub = [x for x in rows if x["option"] == o and x["p_conv"] == p]
            print(f"{o},{p}," + ",".join(str(round(statistics.mean(x[k] for x in sub), 2)) for k in ks))


if __name__ == "__main__":
    main()
