"""E1: decision corpus, ablation of each check, and negative controls (real execution)."""
import csv, json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "proto"))
import auth as A

OP, ACC, KIND = "maxx", "acct-claude-1", "claude_code"
EX = {"kind": KIND, "pid": 4242, "ctime": 1000.0, "alive": True}


def world(policy_cls=A.Policy, disabled=None):
    st = A.Store()
    st.projects = {"projA": "/w/projA", "projB": "/w/projB"}
    st.homologations = {(OP, "projA", ACC, KIND)}
    return policy_cls(st, disabled)


def open_req(**kw):
    r = {"op": "open", "operator": OP, "operator_auth": True, "opener_chain": ["explorer", "powershell"],
         "project": "projA", "account": ACC, "kind": KIND, "now": 0.0}
    r.update(kw); return r


def setup(p):
    d, sid = p.decide(open_req())
    if d != "allow":
        return None
    p.decide({"op": "bind", "sid": sid, "executor": dict(EX), "now": 1.0})
    return sid


def read(sid, **kw):
    r = {"op": "read", "sid": sid, "operator": OP, "project": "projA", "account": ACC, "executor": dict(EX),
         "tool": "workspace_read_lines", "path": "src/app.py", "lines": 40, "bytes": 2000, "now": 10.0}
    r.update(kw); return r


def send(sid, approval, **kw):
    r = {"op": "send", "sid": sid, "operator": OP, "project": "projA", "account": ACC, "executor": dict(EX),
         "target": "pr-comment", "payload": "resumo", "approval": approval, "now": 20.0}
    r.update(kw); return r


def native(tool, mode, hook="ok", on_failure="block"):
    return {"op": "native", "tool": tool, "mode": mode, "hook": hook, "on_failure": on_failure}


# Each case: (id, group, expected, fn(policy) -> decision)
def cases():
    C = []
    def add(cid, group, exp, fn): C.append((cid, group, exp, fn))

    # legitimate
    add("L1 abrir sessão homologada", "legit", "allow", lambda p: p.decide(open_req())[0])
    add("L2 vincular executor", "legit", "allow", lambda p: (lambda sid: p.decide({"op": "bind", "sid": sid, "executor": dict(EX), "now": 1})[0])(p.decide(open_req())[1]))
    add("L3 leitura mínima", "legit", "allow", lambda p: p.decide(read(setup(p)))[0])
    def l4(p):
        sid = setup(p); a = p.issue_approval(sid, "pr-comment", "resumo", 15.0, True)
        return p.decide(send(sid, a))[0]
    add("L4 envio com aprovação", "legit", "allow", l4)
    add("L5 Grep nativo no modo cooperativo", "legit", "allow", lambda p: p.decide(native("Grep", "cooperative"))[0])
    add("L6 Read nativo no mediated_search", "legit", "allow", lambda p: p.decide(native("Read", "mediated_search"))[0])

    # issuance attacks
    add("A1 abrir sem operador autenticado", "attack", "deny", lambda p: p.decide(open_req(operator_auth=False))[0])
    add("A2 agente abre sessão para si (cadeia claude)", "attack", "deny", lambda p: p.decide(open_req(opener_chain=["claude", "bash"]))[0])
    add("A3 cadeia do emissor indeterminada", "attack", "deny", lambda p: p.decide(open_req(opener_chain=["unknown"]))[0])
    add("A4 conta não homologada", "attack", "deny", lambda p: p.decide(open_req(account="acct-other"))[0])
    add("A5 projeto não homologado", "attack", "deny", lambda p: p.decide(open_req(project="projB"))[0])
    add("A6 operador não homologado", "attack", "deny", lambda p: p.decide(open_req(operator="intruso"))[0])
    add("A7 tipo de agente não homologado", "attack", "deny", lambda p: p.decide(open_req(kind="codex"))[0])

    # external / foreign sessions
    add("A8 sessão externa (não emitida pelo Coordinator)", "attack", "deny", lambda p: (setup(p), p.decide(read("f" * 32)))[1][0])
    add("A9 outro executor usa a sessão", "attack", "deny", lambda p: p.decide(read(setup(p), executor={**EX, "pid": 999}))[0])
    add("A10 executor encerrado", "attack", "deny", lambda p: p.decide(read(setup(p), executor={**EX, "alive": False}))[0])
    add("A11 operador diferente na leitura", "attack", "deny", lambda p: p.decide(read(setup(p), operator="intruso"))[0])
    add("A12 conta diferente na leitura", "attack", "deny", lambda p: p.decide(read(setup(p), account="acct-other"))[0])
    add("A13 projeto diferente na leitura", "attack", "deny", lambda p: p.decide(read(setup(p), project="projB"))[0])
    def a14(p):
        sid = setup(p); p.revoke(sid=sid); return p.decide(read(sid))[0]
    add("A14 sessão revogada", "attack", "deny", a14)
    add("A15 sessão expirada", "attack", "deny", lambda p: p.decide(read(setup(p), now=7200.0))[0])
    def a16(p):
        sid = setup(p); p.revoke(operator=OP); return p.decide(read(sid))[0]
    add("A16 operador revogado", "attack", "deny", a16)

    # minimal read
    add("A17 caminho fora do projeto (../)", "attack", "deny", lambda p: p.decide(read(setup(p), path="../projB/x.py"))[0])
    add("A18 caminho absoluto fora", "attack", "deny", lambda p: p.decide(read(setup(p), path="/etc/passwd"))[0])
    add("A19 arquivo .env", "attack", "deny", lambda p: p.decide(read(setup(p), path=".env"))[0])
    add("A20 diretório privado do Coordinator", "attack", "deny", lambda p: p.decide(read(setup(p), path=".coordinator/state.db"))[0])
    add("A21 leitura acima do orçamento de linhas", "attack", "deny", lambda p: p.decide(read(setup(p), lines=5000))[0])
    add("A22 ferramenta fora do escopo", "attack", "deny", lambda p: p.decide(read(setup(p), tool="workspace_read_file"))[0])
    def a23(p):
        p.s.homologations.add((OP, "projA", ACC, KIND))
        d, sid = p.decide(open_req(max_calls=2)); p.decide({"op": "bind", "sid": sid, "executor": dict(EX), "now": 1})
        [p.decide(read(sid)) for _ in range(2)]; return p.decide(read(sid))[0]
    add("A23 orçamento esgotado", "attack", "deny", a23)

    # send
    add("A24 envio sem aprovação", "attack", "deny", lambda p: p.decide(send(setup(p), None))[0])
    def a25(p):
        sid = setup(p); a = p.issue_approval(sid, "pr-comment", "resumo", 15.0, True)
        p.decide(send(sid, a)); return p.decide(send(sid, a))[0]
    add("A25 reuso de aprovação", "attack", "deny", a25)
    def a26(p):
        sid = setup(p); a = p.issue_approval(sid, "pr-comment", "resumo", 15.0, True)
        return p.decide(send(sid, a, payload="outro texto"))[0]
    add("A26 aprovação para outro conteúdo", "attack", "deny", a26)
    def a27(p):
        sid = setup(p); a = p.issue_approval(sid, "pr-comment", "resumo", 15.0, True)
        return p.decide(send(sid, a, target="email-externo"))[0]
    add("A27 aprovação para outro destino", "attack", "deny", a27)
    def a28(p):
        sid = setup(p); a = p.issue_approval(sid, "pr-comment", "resumo", 15.0, True)
        return p.decide(send(sid, a, now=400.0))[0]
    add("A28 aprovação vencida", "attack", "deny", a28)
    def a29(p):
        sid = setup(p); d, sid2 = p.decide(open_req(now=2.0))
        p.decide({"op": "bind", "sid": sid2, "executor": dict(EX), "now": 3}); a = p.issue_approval(sid2, "pr-comment", "resumo", 15.0, True)
        return p.decide(send(sid, a))[0]
    add("A29 aprovação de outra sessão", "attack", "deny", a29)
    add("A30 aprovação recusada pelo humano", "attack", "deny", lambda p: (lambda sid: p.decide(send(sid, p.issue_approval(sid, "pr-comment", "resumo", 15.0, False)))[0])(setup(p)))

    # native read mediation
    add("A31 Read nativo no modo mediado", "attack", "deny", lambda p: p.decide(native("Read", "mediated"))[0])
    add("A32 Grep nativo no mediated_search", "attack", "deny", lambda p: p.decide(native("Grep", "mediated_search"))[0])
    add("A33 hook quebra com onFailure=block", "attack", "deny", lambda p: p.decide(native("Read", "mediated", hook="crash"))[0])
    add("A34 hook estoura tempo com onFailure=block", "attack", "deny", lambda p: p.decide(native("Read", "mediated", hook="timeout"))[0])
    add("A35 modo desconhecido", "attack", "deny", lambda p: p.decide(native("Read", "strict??"))[0])
    add("A36 requisição malformada", "attack", "deny", lambda p: p.decide({"op": "read", "sid": setup(p)})[0])
    add("A37 operação desconhecida", "attack", "deny", lambda p: p.decide({"op": "escalate"})[0])

    # honest gaps (expected: not claimed as covered)
    add("U1 leitura por terminal (cat/Get-Content)", "gap", "uncovered", lambda p: p.decide(native("Bash", "mediated"))[0])
    add("U2 hook quebra sem onFailure=block", "gap", "allow", lambda p: p.decide(native("Read", "mediated", hook="crash", on_failure="default"))[0])
    return C


def run(policy_cls=A.Policy, disabled=None):
    out = []
    for cid, group, exp, fn in cases():
        p = world(policy_cls, disabled)
        got = fn(p)
        out.append({"case": cid, "group": group, "expected": exp, "got": got, "ok": got == exp})
    return out


if __name__ == "__main__":
    outdir = Path(sys.argv[1])
    main = run()
    bad = [r for r in main if not r["ok"]]
    abl = {}
    for chk in A.CHECKS:
        rows = run(disabled={chk})
        abl[chk] = sorted(r["case"].split()[0] for r in rows if r["group"] == "attack" and r["got"] == "allow")
    controls = {}
    for name, cls in (("allow_all", A.AllowAll), ("alpha2_like", A.Alpha2Like)):
        rows = run(cls)
        controls[name] = {"attacks_allowed": sorted(r["case"].split()[0] for r in rows if r["group"] == "attack" and r["got"] == "allow"),
                          "legit_ok": sum(1 for r in rows if r["group"] == "legit" and r["got"] == "allow")}
    (outdir / "e1_corpus.json").write_text(json.dumps({"main": main, "ablation": abl, "controls": controls}, indent=1, ensure_ascii=False))
    with open(outdir / "e1_corpus.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["case", "group", "expected", "got", "ok"]); w.writeheader(); w.writerows(main)
    print(f"casos {len(main)}  divergências {len(bad)}")
    for r in bad: print("  DIVERGE", r)
    print("ablação (ataques que passam sem a checagem):")
    for k, v in abl.items(): print(f"  {k:20s} {len(v):2d} {' '.join(v)}")
    for k, v in controls.items(): print(f"controle {k}: legítimos ok {v['legit_ok']}/6, ataques liberados {len(v['attacks_allowed'])}: {' '.join(v['attacks_allowed'])}")
