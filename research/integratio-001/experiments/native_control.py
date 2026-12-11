"""Separate bounded native-read control for Quick 002."""
from itertools import islice
import json
from pathlib import Path
from statistics import median
import tempfile
from time import perf_counter_ns

from experiments.quick002 import WINDOW, fixture


def run():
    source = fixture()
    expected = source.splitlines()[WINDOW[0]-1:WINDOW[1]]
    samples = {"native_full": [], "native_bounded": []}
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "fixture.txt"
        path.write_text(source, encoding="utf-8")
        for repeat in range(60):
            order = list(samples)
            if repeat % 2:
                order.reverse()
            for strategy in order:
                start = perf_counter_ns()
                if strategy == "native_bounded":
                    with path.open(encoding="utf-8") as handle:
                        payload = [line.rstrip("\n") for line in
                                   islice(handle, WINDOW[0]-1, WINDOW[1])]
                    observed = payload
                else:
                    payload = path.read_text(encoding="utf-8")
                    observed = payload.splitlines()[WINDOW[0]-1:WINDOW[1]]
                elapsed = perf_counter_ns() - start
                assert observed == expected
                samples[strategy].append({
                    "bytes": len(json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()),
                    "elapsed_ns": elapsed})
    return {"count_per_arm": 60, "samples": samples,
            "summary": {k: {"median_ns": median(r["elapsed_ns"] for r in v),
                            "payload_bytes": median(r["bytes"] for r in v)}
                        for k, v in samples.items()}}


if __name__ == "__main__":
    print(json.dumps(run(), separators=(",", ":")))
