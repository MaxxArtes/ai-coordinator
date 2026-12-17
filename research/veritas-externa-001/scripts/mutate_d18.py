"""Mutação de P-A18 (AgeReserve). Critério: na sobrecarga W3 (horizonte 3000, semente 1) a espera máxima
das pesadas com idade fixa 500 deve ficar <= 500 + 300; em W1 estável (horizonte 3000) nada piora (máx <= 150).
Um mutante é morto se viola qualquer critério."""
import inspect, json, random, sys, textwrap
sys.path.insert(0, __file__.rsplit("/", 1)[0])
import d18_reserve_threshold as D
SRC = textwrap.dedent(inspect.getsource(D.AgeReserve.pick_local))
MUTANTS = {
    "M1_newest_blocked": ("min(blocked, key=lambda t: (t.arrival, t.id))", "max(blocked, key=lambda t: (t.arrival, t.id))"),
    "M2_no_hold": ("return None  # segura a CPU para a reservada", "pass"),
    "M3_never_reserve": ("if now - old.arrival >= self.th(old, ctx or {}, self):", "if now - old.arrival >= 10 ** 9:"),
    "M4_drain_returns_edf_head": ("        elif local_load == 0:\n            self.pinned = None\n            return pt",
                                  "        elif local_load == 0:\n            self.pinned = None\n            return next(iter(self.order(queue, now)))"),
    "M5_only_queue_head": ("blocked = [t for t in queue if local_load + self.weight(t) > self.cap]",
                           "blocked = [t for t in list(self.order(queue, now))[:1] if local_load + self.weight(t) > self.cap]"),
}
def check():
    r3 = D.simulate("age_fixed_500", D.workload("W3_overload", random.Random(1), 3000), random.Random(1), 3000)
    r1 = D.simulate("age_fixed_500", D.workload("W1_steady", random.Random(1), 3000), random.Random(1), 3000)
    ok = r3["heavy_max_wait"] <= 800 and r1["heavy_max_wait"] <= 150
    return ok, {"W3_heavy_max": r3["heavy_max_wait"], "W3_unstarted": r3["heavy_unstarted"], "W1_heavy_max": r1["heavy_max_wait"]}
orig = D.AgeReserve.pick_local
res = {}
ok, m = check(); res["original"] = {"passes": ok, **m}
for name, (a, b) in MUTANTS.items():
    assert SRC.count(a) == 1, name
    ns = {}; exec(SRC.replace(a, b), D.__dict__, ns); D.AgeReserve.pick_local = ns["pick_local"]
    try:
        ok, m = check()
    finally:
        D.AgeReserve.pick_local = orig
    res[name] = {"killed": not ok, **m}
print(json.dumps(res, indent=1)); open(sys.argv[1], "w").write(json.dumps(res)) if len(sys.argv) > 1 else None
