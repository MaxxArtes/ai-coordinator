"""Validate deterministic results and independent physical measurement invariants."""
import gzip
import json
from pathlib import Path

from experiments import cp5_governance_holdout, cp5_supervision


ROOT = Path("data/cp5")


def stored(name):
    return gzip.decompress((ROOT / f"{name}.json.gz").read_bytes())


def main():
    governance = cp5_governance_holdout.run()
    supervision = cp5_supervision.run()
    for name, rows in (("governance_holdout", governance), ("supervision", supervision)):
        assert stored(name) == json.dumps(rows, separators=(",", ":")).encode(), name
    sqlite = json.loads(stored("sqlite_ablation"))
    assert len(sqlite) == 96
    assert all(row["records"] == 1024 and row["terminal"] == 16 for row in sqlite)
    results = json.loads((ROOT / "memory_receipts.json").read_bytes())
    assert len(results) == 32
    assert all(row["reused"] + row["recalculated"] == row["delivered"] == 160 for row in results)
    assert all(row["denied"] == 96 for row in results)
    assert json.loads(json.dumps(cp5_governance_holdout.summarize(governance))) == json.loads(
        (ROOT / "governance_holdout_effects.json").read_bytes())
    print(f"{len(governance) + len(supervision)} simulated rounds reproduced byte for byte")
    print(f"{len(sqlite) + len(results)} physical records checked for conservation")


if __name__ == "__main__":
    main()
