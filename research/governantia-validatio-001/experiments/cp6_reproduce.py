"""Reproduce the asynchronous coordination campaign and check release gates."""
import gzip
import json
from pathlib import Path

from experiments.cp6_distribution import JOBS, run


def main():
    original = gzip.decompress(Path("data/cp6/distribution.json.gz").read_bytes())
    new = run()
    assert len(new) == 1728
    assert all(result["complete"] == JOBS for result in new)
    assert original == json.dumps(new, separators=(",", ":")).encode()
    package = json.loads(Path("data/cp6/package.json").read_bytes())
    assert package["wheel_equal"] and len(set(package["wheel_sha256"])) == 1
    assert package["dependency_resolver_exit"] != 0 and not package["partial_install"]
    print(f"{len(new)} simulated rounds reproduced byte for byte; package evidence internally consistent")


if __name__ == "__main__":
    main()
