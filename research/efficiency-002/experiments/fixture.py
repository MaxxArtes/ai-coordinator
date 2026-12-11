"""Deterministic synthetic repository for the efficiency-002 benchmark."""
from pathlib import Path
import random

ANSWER = {"compute_tariff_params": ["plan", "usage_kwh", "region", "*", "discount"],
          "retry_limit": 7, "reconcile_owner": "LedgerSync", "reconcile_file": "pkg/sync/ledger.py"}
TASK = ("Answer from the code in this repository, citing nothing else:\n"
        "1) the parameter list of function compute_tariff;\n"
        "2) the value assigned to RETRY_LIMIT;\n"
        "3) which class defines a method named reconcile, and in which file.\n"
        "Reply with ONLY a JSON object: {\"compute_tariff_params\": [...], \"retry_limit\": N, "
        "\"reconcile_owner\": \"ClassName\", \"reconcile_file\": \"relative/path.py\"}. "
        "Write `*` for a bare keyword-only marker.")

MODULES = ["pkg/billing/rates.py", "pkg/billing/invoice.py", "pkg/net/policy.py", "pkg/net/client.py",
           "pkg/sync/ledger.py", "pkg/sync/queue.py", "pkg/util/text.py", "pkg/util/timefmt.py",
           "pkg/core/models.py", "pkg/core/registry.py"]


def filler(rng, prefix, n):
    out = []
    for i in range(n):
        name = f"{prefix}_{rng.choice(['load','emit','scan','merge','check','bind'])}_{i}"
        out.append(f"def {name}(value, limit=10):\n    \"\"\"Helper {i} for {prefix}.\"\"\"\n"
                   f"    total = 0\n    for item in range(limit):\n        total += (value * item) % {rng.randint(3, 97)}\n"
                   f"    return total\n\n")
    return "".join(out)


def build(root: Path, seed: int = 2):
    rng = random.Random(seed)
    for rel in MODULES:
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        (p.parent / "__init__.py").touch()
        body = f'"""Module {rel}."""\nimport math\n\n' + filler(rng, p.stem, 22)
        if rel == "pkg/billing/rates.py":
            body += ("def compute_tariff(plan, usage_kwh, region, *, discount=0.0):\n"
                     "    base = plan.rate * usage_kwh\n    return base * (1 - discount)\n\n")
        if rel == "pkg/net/policy.py":
            body = body.replace("import math\n", "import math\n\nRETRY_LIMIT = 7\nRETRY_BACKOFF = 1.5\n")
            body += "def retry_hint():\n    # RETRY_LIMIT_OLD = 3 (legacy)\n    return RETRY_LIMIT\n"
        if rel == "pkg/sync/ledger.py":
            body += ("class LedgerSync:\n    def __init__(self, store):\n        self.store = store\n\n"
                     "    def reconcile(self, batch):\n        return [b for b in batch if b]\n")
        if rel == "pkg/sync/queue.py":
            body += "class QueueSync:\n    def reconcile_later(self, batch):\n        return batch\n"
        p.write_text(body + filler(rng, p.stem + "_tail", 18))
    return root


def score(answer: dict) -> dict:
    checks = {
        "params": [str(x).strip() for x in answer.get("compute_tariff_params", [])] in (
            ANSWER["compute_tariff_params"], ["plan", "usage_kwh", "region", "*", "discount=0.0"]),
        "retry": answer.get("retry_limit") in (7, "7"),
        "owner": answer.get("reconcile_owner") == ANSWER["reconcile_owner"],
        "file": str(answer.get("reconcile_file", "")).lstrip("./").endswith(ANSWER["reconcile_file"]),
    }
    return {"checks": checks, "score": sum(checks.values()) / len(checks)}
