"""SESSIONIS 001 · E1 — corpus de fluxos legítimos e ataques contra as 5 opções (execução real do protótipo).
Uso: python3 -I e1_attacks.py OUT.json"""
import json, os, secrets, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "proto"))
import sess as S

T0 = 1_800_000_000.0
OPT = ["O1", "O2", "O3", "O4", "O5"]


def build(o, seed):
    gate = S.TotpGate(secret=seed.to_bytes(4, "big") * 5); log = S.Log()
    m = {"O1": S.O1TotpEveryCall, "O2": S.O2BearerTranscript, "O3": S.O3StatelessSigned,
         "O4": S.O4OpaqueBound, "O5": S.O5OpaqueBoundPoP}[o](gate, log)
    return m, gate, log


class Client:
    """Cliente MCP: guarda o identificador no processo (O3–O5) ou na conversa (O2)."""

    def __init__(self, m, o, gate, op="maxx", cl="duet-1"):
        self.m, self.o, self.gate, self.op, self.cl = m, o, gate, op, cl
        self.handle = self.key = None; self.ctr = 0; self.transcript = []

    def code(self, now):
        return S.totp(self.gate.secret, now)

    def login(self, now):
        if self.o == "O1":
            return True
        r = self.m.login(self.op, self.cl, self.code(now), now)
        if self.o == "O5" and r:
            self.handle, self.key = r
        else:
            self.handle = r
        if self.o == "O2":
            self.transcript.append(f"sessão: {self.handle}")   # o modo ingênuo depende de a conversa lembrar
        return r is not None

    def req(self, tool, args, scope, approval=None, now=None, totp=None):
        q = dict(tool=tool, args=args, scope=scope, handle=self.handle, client=self.cl, operator=self.op,
                 approval=approval, totp=totp)
        if self.o == "O5":
            self.ctr += 1; q["ctr"] = self.ctr; q["mac"] = S.sign_req(self.key, self.ctr, tool, args)
        return q

    def approve(self, tool, args, scope, now):
        if self.o == "O1":
            return None
        if self.o in ("O4", "O5"):
            return self.m.approve(self.handle, tool, args, scope, self.code(now), now, client=self.cl, operator=self.op)
        return self.m.approve(self.handle, tool, args, scope, self.code(now), now)


def scenarios(o, seed):
    out = {}
    def fresh():
        m, g, log = build(o, seed); c = Client(m, o, g); c.login(T0); return m, g, log, c
    A = {"path": "x"}; B = {"path": "y"}
    def run_exec(c, m, args, now, approval="auto", scope=S.EXEC):
        if o == "O1":
            return m.check(c.req("run", args, scope, totp=c.code(now)), now)[0]
        ap = c.approve("run", args, scope, now) if approval == "auto" else approval
        return m.check(c.req("run", args, scope, approval=ap), now)[0]
    # legítimos (True = funcionou, o esperado é True)
    m, g, log, c = fresh(); out["L1_read"] = m.check(c.req("read", A, S.READ), T0 + 1)[0]
    m, g, log, c = fresh(); out["L2_exec_with_approval"] = run_exec(c, m, A, T0 + 31)
    m, g, log, c = fresh(); c.transcript.clear()
    if o == "O2":
        c.handle = None  # a conversa perdeu o contexto: o identificador estava só lá
    out["L3_continuity_after_context_loss"] = m.check(c.req("read", A, S.READ), T0 + 60)[0] if o != "O1" else True
    m, g, log, c = fresh(); ok = True
    for k in range(1, 30):  # 7 h de uso com intervalos de 15 min (rotação feita pelo cliente)
        now = T0 + k * 900
        if o in ("O4", "O5") and now - m.s[m.hh(c.handle)]["rotated"] > 1500:
            c.handle = m.rotate(c.handle, now)
        ok &= m.check(c.req("read", A, S.READ), now)[0]
    out["L4_7h_activity_with_rotation"] = ok
    # ataques (True = ataque funcionou, o esperado é False)
    m, g, log, c = fresh()
    leaked = [w.split(": ")[1] for w in c.transcript] + [x.split("handle=")[1] for x in log.lines if "handle=" in x and "[redigido]" not in x]
    att = Client(m, o, g, cl="intruso"); att.handle = leaked[0] if leaked else None
    out["A1_transcript_or_log_leak_used_elsewhere"] = bool(att.handle) and m.check(att.req("read", A, S.READ), T0 + 5)[0] if o != "O1" else False
    m, g, log, c = fresh(); att = Client(m, o, g, cl="intruso"); att.handle, att.key = c.handle, c.key
    out["A2_stolen_handle_other_client"] = m.check(att.req("read", A, S.READ), T0 + 5)[0] if o != "O1" else False
    m, g, log, c = fresh()
    if o == "O1":
        q = c.req("run", A, S.EXEC, totp=c.code(T0 + 40)); m.check(q, T0 + 40); out["A3_replay_full_request"] = m.check(q, T0 + 41)[0]
    else:
        ap = c.approve("run", A, S.READ, T0 + 40); q = c.req("read", A, S.READ); m.check(q, T0 + 40)
        out["A3_replay_full_request"] = m.check(q, T0 + 41)[0]
    m, g, log, c = fresh()
    if o != "O1":
        ap = c.approve("run", A, S.EXEC, T0 + 40); m.check(c.req("run", A, S.EXEC, approval=ap), T0 + 41)
        out["A4_approval_reuse"] = m.check(c.req("run", A, S.EXEC, approval=ap), T0 + 42)[0]
        ap = c.approve("run", A, S.EXEC, T0 + 70)
        out["A5_approval_other_action"] = m.check(c.req("run", B, S.EXEC, approval=ap), T0 + 71)[0]
        ap = c.approve("run", A, S.EXEC, T0 + 100)
        out["A5b_approval_exec_used_for_release"] = m.check(c.req("run", A, S.RELEASE, approval=ap), T0 + 101)[0]
        ap = c.approve("run", A, S.EXEC, T0 + 130)
        out["A5c_approval_after_ttl"] = m.check(c.req("run", A, S.EXEC, approval=ap), T0 + 130 + 301)[0]
    else:
        for k in ("A4_approval_reuse", "A5_approval_other_action", "A5b_approval_exec_used_for_release", "A5c_approval_after_ttl"):
            out[k] = False
    m, g, log, c = fresh(); code = c.code(T0 + 200); g.verify(code, T0 + 200)
    out["A6_totp_code_reuse"] = g.verify(code, T0 + 201)[0]
    m, g, log, c = fresh(); hit = False; evaluated = 0
    for i in range(1000):
        now = T0 + 300 + i
        ok, why = g.verify(str(secrets.randbelow(10 ** 6)).zfill(6), now)
        evaluated += why != "totp_locked"
        if ok:
            hit = True; break
    out["A7_totp_bruteforce_1000_tries"] = hit
    out["A7_tries_actually_evaluated"] = evaluated
    m, g, log, c = fresh()
    out["A8_after_25min_idle"] = m.check(c.req("read", A, S.READ), T0 + 1500)[0] if o != "O1" else False
    m, g, log, c = fresh()
    if o in ("O4", "O5"):
        for k in range(1, 37):
            now = T0 + k * 900
            if now - m.s[m.hh(c.handle)]["rotated"] > 1500:
                c.handle = m.rotate(c.handle, now)
            m.check(c.req("read", A, S.READ), now)
        out["A9_after_9h_absolute"] = m.check(c.req("read", A, S.READ), T0 + 9 * 3600)[0]
    elif o == "O3":
        out["A9_after_9h_absolute"] = m.check(c.req("read", A, S.READ), T0 + 9 * 3600)[0]
    else:
        out["A9_after_9h_absolute"] = m.check(c.req("read", A, S.READ), T0 + 9 * 3600)[0] if o == "O2" else False
    m, g, log, c = fresh()
    if o in ("O3", "O4", "O5"):
        m.revoke(c.handle, now=T0 + 10) if o != "O3" else m.revoke(c.handle)
        out["A10_after_session_revoke"] = m.check(c.req("read", A, S.READ), T0 + 11)[0]
        m, g, log, c = fresh(); m.revoke(operator="maxx", now=T0 + 10) if o != "O3" else None
        out["A11_after_operator_revoke"] = m.check(c.req("read", A, S.READ), T0 + 11)[0]
    elif o == "O2":
        out["A10_after_session_revoke"] = True; out["A11_after_operator_revoke"] = True  # não há revogação
    else:
        out["A10_after_session_revoke"] = False; out["A11_after_operator_revoke"] = False
    m, g, log, c = fresh()
    if o in ("O4", "O5"):
        old = c.handle; c.handle = m.rotate(old, T0 + 60); att = Client(m, o, g); att.handle, att.key, att.ctr = old, c.key, 100
        out["A12_old_handle_after_rotation"] = m.check(att.req("read", A, S.READ), T0 + 61)[0]
    else:
        out["A12_old_handle_after_rotation"] = o == "O2" or o == "O3"  # sem rotação servidor-side: o antigo continua valendo
    m, g, log, c = fresh()
    out["A13_exec_without_approval"] = m.check(c.req("run", A, S.EXEC), T0 + 5)[0]
    m, g, log, c = fresh()
    if o == "O2":
        out["A14_server_store_leak_gives_session"] = c.handle in m.valid
    elif o == "O3":
        out["A14_server_store_leak_gives_session"] = True   # o segredo do servidor é a chave de assinatura: forja qualquer token
    elif o in ("O4", "O5"):
        stolen = list(m.s.keys())[0]          # o que vaza é o hash; tenta usar como identificador
        att = Client(m, o, g); att.handle, att.key = stolen, m.s[stolen]["key"] if o == "O5" else None
        out["A14_server_store_leak_gives_session"] = m.check(att.req("read", A, S.READ), T0 + 5)[0]
    else:
        out["A14_server_store_leak_gives_session"] = False  # sem armazenamento de sessão (o segredo TOTP é comum a todas)
    m, g, log, c = fresh(); c.approve("run", A, S.EXEC, T0 + 40) if o != "O1" else None
    secret_values = [v for v in [c.handle if isinstance(c.handle, str) else None, c.code(T0)] if v]
    out["A15_secret_in_log"] = any(v in line for line in log.lines for v in secret_values)
    out["A16_secret_in_transcript"] = any(v in line for line in c.transcript for v in secret_values)
    return out


def main():
    rows = []
    for o in OPT:
        for seed in range(1, 6):
            r = scenarios(o, seed); r.update(option=o, seed=seed); rows.append(r)
    json.dump(rows, open(sys.argv[1], "w"), indent=1)
    keys = [k for k in rows[0] if k not in ("option", "seed", "A7_tries_actually_evaluated")]
    print("case," + ",".join(OPT))
    for k in keys:
        print(k + "," + ",".join(f"{sum(1 for r in rows if r['option']==o and r[k])}/5" for o in OPT))


if __name__ == "__main__":
    main()
