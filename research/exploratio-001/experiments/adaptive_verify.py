"""Risk/frequency/age ablation for deterministic reads under a common budget."""
import json
import random
from statistics import median


POLICIES = ("none", "always", "risk_only", "adaptive")
SCENARIOS = ("routine", "novel", "drift", "imperfect", "cost_shift")


def workload(seed, count, scenario):
    rng = random.Random(seed)
    for task in range(count):
        key = task if scenario == "novel" else rng.randrange(16)
        high_risk = rng.random() < 0.18
        cost = rng.randint(2, 7)
        version = int(scenario == "drift" and task >= count // 2)
        error = rng.random() < (0.20 if scenario == "imperfect" else 0.04)
        has_independent_receipt = rng.random() < 0.08
        if scenario == "cost_shift" and task >= count//2:
            cost *= 2
        yield task, key, version, high_risk, cost, error, has_independent_receipt


def evaluate(seed, count, scenario, policy):
    budget = count * 5
    work = checked = reused = correct = wrong = withheld = exhausted = hypotheses = 0
    checked_cost = 0
    memory = {}
    demand = {}
    observed = errors = 0
    for task, key, version, high_risk, cost, error, independent in workload(seed, count, scenario):
        ident = (version, key)
        expected = version * 1000 + key
        demand[ident] = demand.get(ident, 0) + 1
        stored = memory.get(ident)
        if stored is not None and task - stored[0] <= 36:
            reused += 1
            correct += int(stored[1] == expected)
            wrong += int(stored[1] != expected)
            continue
        unreliable = observed >= 4 and errors / observed >= 0.15
        has_reuse_value = demand[ident] >= 2 and cost <= 5
        authorize_verify = (policy == "always" or high_risk
                            or (policy == "adaptive" and (has_reuse_value or unreliable)))
        # A prevalidated receipt stands in for independent evidence in the simulator.
        independently_verified = independent
        verify = authorize_verify and not independently_verified
        if work + 3 + cost * verify > budget:
            if high_risk:
                withheld += 1
            else:
                exhausted += 1
            continue
        work += 3 + cost * verify
        candidate = expected + int(error)
        if verify or independently_verified:
            checked += int(verify)
            checked_cost += cost * verify
            observed += 1
            errors += int(candidate != expected)
            corrected = expected
            if policy != "none":
                memory[ident] = (task, corrected)
            correct += 1
        else:
            hypotheses += 1
            # This is scored as a provisional answer, never committed to memory.
            correct += int(candidate == expected)
            wrong += int(candidate != expected)
    assert correct + wrong + withheld + exhausted == count
    return dict(correct=correct, wrong=wrong, withheld_high_risk=withheld,
                budget_exhausted=exhausted, work=work, verification_cost=checked_cost,
                checks=checked, reused=reused, hypotheses=hypotheses, budget=budget)


def run():
    rows = [dict(seed=seed, count=count, scenario=scenario, policy=policy,
                 **evaluate(seed,count,scenario,policy))
            for seed in range(44400,44432) for count in (60,180)
            for scenario in SCENARIOS for policy in POLICIES]
    keys = ("correct", "wrong", "withheld_high_risk", "budget_exhausted",
            "work", "verification_cost", "reused", "hypotheses")
    summary = []
    for count in (60,180):
        for scenario in SCENARIOS:
            for policy in POLICIES:
                group = [r for r in rows if (r["count"],r["scenario"],r["policy"]) ==
                         (count,scenario,policy)]
                summary.append(dict(count=count, scenario=scenario, policy=policy,
                    **{k:median(r[k] for r in group) for k in keys}))
    return {"rows":rows,"summary":summary}


if __name__ == "__main__":
    print(json.dumps(run(),separators=(",",":")))
