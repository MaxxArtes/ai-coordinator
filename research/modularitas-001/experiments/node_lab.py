"""Run safe Node client against Python Core in a disposable environment."""
import argparse
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

from experiments.common import environment, run


def check(source):
    with TemporaryDirectory(prefix="modularitas-node-") as tmp:
        root = Path(tmp)
        env = dict(environment(root), PYTHONPATH=str(source / "src"))
        package = Path(__file__).resolve().parent.parent
        project = root / "referência"
        project.mkdir()
        code = (
            "from ai_coordinator.api import Coordinator; import sys; "
            "c=Coordinator(); print(c.new_task(sys.argv[1], 'retomada modular')['id']); c.close()"
        )
        task = run([sys.executable,"-c",code,project],env,root).stdout.strip()
        result = run([shutil.which("node"),package/"experiments/benchmark.mjs",sys.executable,
                      package/"prototypes/reader_service.py",task],env,root)
        payload = json.loads(result.stdout)
        assert payload["route_equal"] and payload["reconnected"]
        return payload


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("alpha",type=Path)
    args = parser.parse_args()
    print(json.dumps(check(args.alpha.resolve()),indent=2))
