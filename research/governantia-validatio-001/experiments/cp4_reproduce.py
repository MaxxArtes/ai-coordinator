"""Rebuild deterministic CP-003 results and verify the saved CP-004 audit."""
import gzip
import json
from pathlib import Path

from experiments import cp3_admission, cp3_distribution, cp3_human_holdout, cp3_supervision
from experiments import cp4_paired_audit


ROOT = Path("data/cp3")


def primary_results():
    return {
        "governance": cp3_admission.run(),
        "human": cp3_supervision.run(),
        "human_holdout": cp3_human_holdout.run(),
        "dist": cp3_distribution.run(),
    }


def verify():
    simulated = primary_results()
    for name, rows in simulated.items():
        expected = gzip.decompress((ROOT / f"{name}.json.gz").read_bytes())
        actual = json.dumps(rows, separators=(",", ":")).encode()
        if name == "dist":
            actual += b"\n"  # Original CLI emitted one trailing newline.
        if actual != expected:
            if rows != json.loads(expected):
                raise AssertionError(f"results changed: {name}")
            raise AssertionError(f"serialization changed: {name}")
    expected = json.loads((ROOT / "paired_audit.json").read_bytes())
    actual = json.loads(json.dumps(cp4_paired_audit.run()))
    if actual != expected:
        raise AssertionError("paired audit changed")
    print(f"{sum(map(len, simulated.values()))} simulated rounds reproduced byte for byte")


if __name__ == "__main__":
    verify()
