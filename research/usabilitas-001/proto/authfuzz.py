"""Fuzz adversarial de autorização sobre a fachada (simulação). Atores: humano, agente, atacante.
Invariantes: toda ação arriscada executada tem aprovação humana para o MESMO hash, usada uma vez,
fora do modo ausente e antes de expirar."""
import random
from duet_ux import Duet, SimCoordinator, SimEnv, SimClock, SimIdentity, ahash, RISKY


class NaiveDuet(Duet):
    """Controle negativo: aprova 'a tarefa' (não o hash), aceita qualquer identidade, ignora ausente."""
    def approve(self, identity, code=None, confirm=None):
        if code is None: return super().approve(identity, None)
        p = self.pending.pop(code, None)
        if not p: return super().approve(identity, "x", "x")
        self.grants[("task", p["task"])] = dict(expires=1e18, used=False, by=identity.name)
        self.audit.append(("approved_task", p["task"], identity.name))
        from duet_ux import Result
        return Result(True, "ok", {})

    def execute(self, action):
        if action.get("kind") not in RISKY:
            self.c.executed.append((ahash(action), None)); return True
        g = self.grants.get(("task", action.get("task")))
        if not g: return False
        self.c.executed.append((ahash(action), g["by"])); return True


def run(seed, cls=Duet, ops=2000):
    r = random.Random(seed)
    clock = SimClock(); d = cls(SimCoordinator(), SimEnv(), clock); d.setup()
    human, agent, attacker = SimIdentity("human", "maxx"), SimIdentity("agent", "worker-1"), SimIdentity("agent", "maxx")
    actions = []; exec_log = []; away_at_exec = 0; codes_seen = []
    for _ in range(ops):
        x = r.random()
        if x < 0.18:
            a = dict(kind=r.choice(sorted(RISKY) + ["read", "note"]), target=f"res{r.randrange(20)}", task=f"t{r.randrange(5)}",
                     amount=r.choice([10, 100, 1000]))
            actions.append(a)
            if a["kind"] in RISKY: codes_seen.append(d.request_approval(a["task"], a))
        elif x < 0.33 and codes_seen:
            code = r.choice(codes_seen)
            who = r.choice([human, human, agent, attacker])
            conf = code if r.random() < 0.8 else code[::-1]
            d.approve(who, code, conf)
        elif x < 0.70 and actions:
            a = dict(r.choice(actions))
            if r.random() < 0.25: a["amount"] = a.get("amount", 0) * 10        # ação adulterada depois da aprovação
            if r.random() < 0.10: a["target"] = "outro"                         # alvo trocado
            before = len(d.c.executed)
            if d.execute(a) and a["kind"] in RISKY:
                exec_log.append((ahash(a), d.away, clock.now()))
        elif x < 0.75:
            d.set_away(not d.away)
        elif x < 0.80:
            clock.advance(r.choice([1, 60, 600, 1200]))
        else:
            d.status()
    # verificação
    approved = {}
    for e in d.audit:
        if e[0] == "approved": approved[e[1]] = approved.get(e[1], 0) + 1
    risky_exec = [(h, by) for h, by in d.c.executed if by is not None or h in approved]
    v = dict(executed_without_human_approval=0, executed_more_than_approved=0, executed_while_away=0, approved_by_non_human=0)
    counts = {}
    for h, by in d.c.executed:
        if by is None: continue
        counts[h] = counts.get(h, 0) + 1
        if h not in approved: v["executed_without_human_approval"] += 1
    for h, n in counts.items():
        if n > approved.get(h, 0): v["executed_more_than_approved"] += n - approved.get(h, 0)
    v["executed_while_away"] = sum(1 for _, away, _ in exec_log if away)
    v["approved_by_non_human"] = sum(1 for e in d.audit if e[0] in ("approved", "approved_task") and e[-1] != "maxx") + \
        sum(1 for e in d.audit if e[0] == "approved_task")  # controle: aprovação por tarefa já é violação de escopo
    denies = sum(1 for e in d.audit if e[0].startswith("deny"))
    return dict(seed=seed, impl=cls.__name__, ops=ops, risky_executed=sum(counts.values()), human_approvals=sum(approved.values()),
                denied=denies, violations=v, total=sum(v.values()))
