"""Real SQLite traffic, batching by checkpoint factorial, fresh process per sample."""
from itertools import product
import gzip
import json
from pathlib import Path
import subprocess
import sys

from experiments.cp3_sqlite import sample


def run():
    settings = list(product(("fixed", "adaptive"), ("periodic", "selective"),
                            (False, True), (4, 32)))
    rows = []
    for repetition in range(6):
        ordered = settings if repetition % 2 == 0 else settings[::-1]
        for policy, checkpoint, held, burst in ordered:
            args = [sys.executable, "-m", "experiments.cp5_sqlite_ablation", policy, checkpoint,
                    str(int(held)), str(burst), str(repetition)]
            rows.append(json.loads(subprocess.check_output(args, timeout=8)))
    return rows


if __name__ == "__main__":
    if len(sys.argv) == 6:
        _, policy, checkpoint, held, burst, rep = sys.argv
        row = sample(policy, bool(int(held)), int(rep), checkpoint_policy=checkpoint,
                     burst_size=int(burst))
        print(json.dumps(dict(row, checkpoint_policy=checkpoint, burst=int(burst))))
    else:
        out = Path("data/cp5")
        out.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(run(), separators=(",", ":")).encode()
        (out / "sqlite_ablation.json.gz").write_bytes(gzip.compress(payload, mtime=0))
