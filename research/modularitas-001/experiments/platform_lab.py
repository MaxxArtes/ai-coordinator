"""M28 · Does the pinned dependency set exist, with PyPI-verified hashes, for every target platform?
Wheels for Linux cp312, Windows amd64 cp313, macOS arm64 cp313 and macOS x86_64 cp313 were
downloaded (authorized); then the Python 3.12 gap of M25 is closed offline with a cp312-extended
lock. Windows and macOS wheels are verified only: nothing can be executed for them here."""
import json
from pathlib import Path
import re
import shutil
import sys

from experiments.wheels_lab import (canon, core_smoke, dists, fetch_json, h, install, record_check, venv,
                                    wheel_name, write_lock)

TARGETS = {"linux_cp312": "dl312", "windows_amd64_cp313": "win313", "macos_arm64_cp313": "macarm313",
           "macos_x86_64_cp313": "macx86313"}


def check(lab, folder):
    rows = []
    for p in sorted((lab / folder).glob("*.whl")):
        name, ver = wheel_name(p.name)
        rel = fetch_json(f"https://pypi.org/pypi/{name}/{ver}/json")[1]
        entry = next((u for u in rel["urls"] if u["filename"] == p.name), None)
        rows.append(dict(file=p.name, name=name, version=ver, local_sha256=h(p),
                         pypi_sha256=entry and entry["digests"]["sha256"],
                         match=bool(entry) and entry["digests"]["sha256"] == h(p)))
    return rows


def execute(lab):
    out = dict(targets={})
    base = json.loads((Path(__file__).resolve().parents[1] / "data/wheels.json").read_text())["inventory"]
    pins = {r["name"]: r["version"] for r in base}
    all_rows = list(base)
    for target, folder in TARGETS.items():
        rows = check(lab, folder)
        all_rows += rows
        native = sorted(r["file"] for r in rows if not r["file"].endswith("none-any.whl"))
        out["targets"][target] = dict(files=len(rows), all_match=all(r["match"] for r in rows), native=native,
                                      pins_differ={r["name"]: r["version"] for r in rows
                                                   if pins.get(r["name"]) not in (None, r["version"])})
    crypto = fetch_json("https://pypi.org/pypi/cryptography/50.0.1/json")[1]
    out["cryptography_50_0_1_macos_wheels"] = sorted(u["filename"] for u in crypto["urls"] if "macos" in u["filename"])
    # close the 3.12 gap of M25 with a lock that also carries the cp312 hashes
    links = lab / "links312"
    shutil.rmtree(links, ignore_errors=True)
    links.mkdir()
    for d in ("dl311", "dl313", "dl314", "dl312"):
        for p in (lab / d).glob("*.whl"):
            shutil.copy2(p, links / p.name)
    app = next((lab / "app").glob("*.whl"))
    shutil.copy2(app, links / app.name)
    linux = [r for r in all_rows if r["file"] in {p.name for p in links.iterdir()}]
    lock = write_lock(linux, links / app.name, lab / "lock-core-312.txt", only={"ai-coordinator", "cryptography", "cffi", "pycparser"})
    runs = lab / "runs312"
    shutil.rmtree(runs, ignore_errors=True)
    runs.mkdir()
    vpy = venv("/usr/bin/python3.12", runs / "core_py312")
    r = install(vpy, lock, links, None)
    site = next((runs / "core_py312" / "lib").glob("python3.*/site-packages"))
    root = runs / "proj"
    root.mkdir()
    out["core_py312_with_cp312_lock"] = dict(install_rc=r["rc"], dists=dists(vpy), record=record_check(site),
                                             smoke=core_smoke(vpy, root) if r["rc"] == 0 else r["out"][-300:])
    return out


if __name__ == "__main__":
    print(json.dumps(execute(Path(sys.argv[1]).resolve()), indent=2, ensure_ascii=False))
