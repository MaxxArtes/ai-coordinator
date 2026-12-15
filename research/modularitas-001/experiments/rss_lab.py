"""Compare fresh process start, payload and per-process high-water RSS."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from experiments.common import environment


DRIVER = """
import resource, runpy, sys
if sys.argv[1] == 'reader':
    runpy.run_path(sys.argv[2], run_name='__main__')
else:
    from ai_coordinator.cli import main
    sys.argv = ['ai-coordinator', 'routes']
    assert main() == 0
print(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, file=sys.stderr)
"""


def measure(source):
    service = Path(__file__).resolve().parent.parent / "prototypes" / "reader_service.py"
    rows = []
    with TemporaryDirectory(prefix="modularitas-rss-") as tmp:
        for repetition in range(6):
            # Each path gets its own fresh store and OS process.
            modes = ("cli","reader") if repetition%2==0 else ("reader","cli")
            equivalent = {}
            for mode in modes:
                root = Path(tmp) / f"{repetition}-{mode}"
                root.mkdir()
                env = dict(environment(root),PYTHONPATH=str(source/"src"))
                request = '{"id":1,"operation":"route.list","version":1}\n'
                started = perf_counter_ns()
                result = subprocess.run([sys.executable,"-c",DRIVER,mode,service],env=env,cwd=root,
                                        input=request if mode=="reader" else "",capture_output=True,
                                        text=True,check=True,timeout=10)
                elapsed = (perf_counter_ns()-started)/1e6
                value = json.loads(result.stdout)
                equivalent[mode] = value["result"] if mode=="reader" else value
                rows.append(dict(rep=repetition,mode=mode,wall_ms=elapsed,
                                 peak_rss_kib=int(result.stderr.splitlines()[-1]),returncode=result.returncode))
            assert equivalent["cli"] == equivalent["reader"]
    return dict(comparison="first_use_then_exit",positions=rows,units="Linux ru_maxrss KiB")


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("alpha",type=Path)
    args = parser.parse_args()
    print(json.dumps(measure(args.alpha.resolve()),indent=2))
