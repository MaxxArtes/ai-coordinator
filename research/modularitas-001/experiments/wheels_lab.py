"""M25 · Original PyPI wheels (downloaded with the user's authorization), provenance against an
independent PyPI read, pinned hash lock, completely offline installs (network namespace with no
interfaces), minimal Core install without MCP, embedded relocatable runtime and negative controls
(tampered, missing, incompatible, wrong pin, tampered-and-relocked, post-install tampering).

Usage: python3 -m experiments.wheels_lab <lab-dir> <alpha-source>
<lab-dir> holds dl311/, dl313/, dl314/ filled by `pip download --only-binary=:all:` (see HANDOFF)."""
import argparse
import base64
import csv
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile

BUNDLED = "/opt/google-cloud-sdk/platform/bundledpythonunix"
CORE = {"ai-coordinator", "cryptography", "cffi", "pycparser"}


def h(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def canon(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def wheel_name(fn):
    name, ver = fn.split("-")[:2]
    return canon(name), ver


def sh(cmd, env=None, cwd=None, timeout=300):
    t0 = time.perf_counter()
    r = subprocess.run([str(c) for c in cmd], env=env, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    return dict(rc=r.returncode, ms=round((time.perf_counter() - t0) * 1000),
                out=r.stdout[-20000:] + r.stderr[-1500:])


def offline(cmd, **kw):
    """Run inside a fresh user+network namespace: only a down loopback exists, so any network use fails."""
    return sh(["unshare", "-rn", *cmd], **kw)


def env_for(root):
    home = root / "home"
    home.mkdir(parents=True, exist_ok=True)
    return dict(PATH="/usr/bin:/bin", HOME=str(home), LANG="C.UTF-8", AI_COORDINATOR_HOME=str(root / "state"),
                PIP_CONFIG_FILE=os.devnull, PIP_DISABLE_PIP_VERSION_CHECK="1", PYTHONIOENCODING="utf-8",
                PIP_NO_CACHE_DIR="1")


def fetch_json(url, accept="application/json"):
    req = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": "modularitas-lab"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as err:
        return err.code, None


def provenance(lab):
    files = sorted({p.name: p for d in ("dl311", "dl313", "dl314") for p in (lab / d).glob("*.whl")}.items())
    releases, rows = {}, []
    for fn, path in files:
        name, ver = wheel_name(fn)
        if (name, ver) not in releases:
            releases[(name, ver)] = fetch_json(f"https://pypi.org/pypi/{name}/{ver}/json")[1]
        rel = releases[(name, ver)]
        entry = next((u for u in rel["urls"] if u["filename"] == fn), None) if rel else None
        status, prov = fetch_json(f"https://pypi.org/integrity/{name}/{ver}/{fn}/provenance",
                                  "application/vnd.pypi.integrity.v1+json")
        publisher = None
        if prov:
            bundles = prov.get("attestation_bundles") or []
            publisher = bundles[0].get("publisher") if bundles else None
        rows.append(dict(file=fn, name=name, version=ver, local_sha256=h(path),
                         pypi_sha256=entry and entry["digests"]["sha256"],
                         match=bool(entry) and entry["digests"]["sha256"] == h(path),
                         yanked=entry and entry.get("yanked"), uploaded=entry and entry.get("upload_time_iso_8601"),
                         attestation_http=status,
                         publisher=publisher and {k: publisher.get(k) for k in ("kind", "repository", "workflow")}))
    return rows, releases


def write_lock(rows, app_wheel, path, only=None):
    """One universal lock: every pinned version with the hashes of all the platform wheels PyPI lists."""
    by = {}
    for r in rows:
        by.setdefault((r["name"], r["version"]), set()).add(r["pypi_sha256"])
    lines = []
    for (name, ver), hashes in sorted(by.items()):
        if only and name not in only:
            continue
        lines.append(f"{name}=={ver} " + " ".join(f"--hash=sha256:{x}" for x in sorted(hashes)))
    lines.append(f"ai-coordinator @ {app_wheel.as_uri()} --hash=sha256:{h(app_wheel)}")
    path.write_text("\n".join(lines) + "\n")
    return path


def install(py, lock, links, target, extra=()):
    cmd = [py, "-m", "pip", "install", "--no-index", "--require-hashes", "--only-binary=:all:",
           "--find-links", links, "-r", lock, *extra]
    return offline(cmd + (["--target", target] if target else []))


def venv(py, where):
    sh([py, "-m", "venv", where])
    return where / "bin" / "python"


def dists(py):
    r = sh([py, "-I", "-c", "import importlib.metadata as m,json;print(json.dumps(sorted("
                      "d.metadata['Name'].lower() for d in m.distributions())))"])
    return json.loads(r["out"].strip().splitlines()[-1]) if r["rc"] == 0 else r["out"]


def record_check(site):
    """Independent check of every installed distribution against its own RECORD."""
    bad, outside, checked = [], [], 0
    for rec in Path(site).glob("*.dist-info/RECORD"):
        for row in csv.reader(rec.read_text().splitlines()):
            if len(row) < 3 or not row[1]:
                continue
            algo, digest = row[1].split("=", 1)
            f = Path(site) / row[0]
            if row[0].startswith("../"):
                outside.append(row[0])  # pip --target keeps console-script paths of its temp prefix
                continue
            checked += 1
            got = base64.urlsafe_b64encode(sha256(f.read_bytes()).digest()).rstrip(b"=").decode() if f.exists() else None
            if got != digest:
                bad.append(row[0])
    return dict(files=checked, mismatched=bad, outside_target=len(outside))


def last_json(text):
    i = text.find("{")
    return json.loads(text[i:]) if i >= 0 else None


def core_smoke(py, root, extra_env=None):
    env = dict(env_for(root), **(extra_env or {}))
    new = offline([py, "-W", "ignore", "-m", "ai_coordinator.cli", "new", "--project", root, "--goal", "offline"],
                  env=env, cwd=root)
    tid = last_json(new["out"])["id"] if new["rc"] == 0 else None
    res = offline([py, "-W", "ignore", "-m", "ai_coordinator.cli", "resume", "--task", tid], env=env, cwd=root) \
        if tid else dict(rc=-1, out="no task")
    api = offline([py, "-W", "ignore", "-c",
                   "import sys,json,ai_coordinator.api as a;print(json.dumps(sorted(m for m in sys.modules "
                   "if m.startswith(('mcp','cryptography','ai_coordinator.cli')))))"], env=env, cwd=root)
    return dict(new_rc=new["rc"], resume_rc=res["rc"], task=tid, api_rc=api["rc"],
                api_loaded=api["out"].strip().splitlines()[-1] if api["rc"] == 0 else api["out"][-300:])


MCP_CLIENT = r'''
import asyncio, json, sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
py, root, tid = sys.argv[1:4]
async def main():
    p = StdioServerParameters(command=py, args=["-W", "ignore", "-m", "ai_coordinator.mcp_server"],
                              env=json.loads(sys.argv[4]), cwd=root)
    async with stdio_client(p) as (r, w):
        async with ClientSession(r, w) as s:
            init = await s.initialize()
            tools = sorted(t.name for t in (await s.list_tools()).tools)
            got = await s.call_tool("resume_task", {"task_id": tid})
            print(json.dumps(dict(protocol=init.protocol_version, tools=len(tools), error=got.is_error)))
asyncio.run(main())
'''


def mcp_smoke(server_py, client_py, root, tid):
    env = env_for(root)
    script = root / "mcp_client.py"
    script.write_text(MCP_CLIENT)
    r = offline([client_py, "-I", script, server_py, root, tid, json.dumps(env)], env=env, cwd=root)
    return json.loads(r["out"].strip().splitlines()[-1]) if r["rc"] == 0 else dict(rc=r["rc"], out=r["out"][-400:])


def execute(lab, alpha):
    out = dict(started=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    rows, _ = provenance(lab)
    out["provenance"] = dict(files=len(rows), all_match=all(r["match"] for r in rows),
                             yanked=[r["file"] for r in rows if r["yanked"]],
                             attested=sorted({r["name"] for r in rows if r["attestation_http"] == 200}),
                             not_attested=sorted({r["name"] for r in rows if r["attestation_http"] != 200}),
                             publishers=sorted({json.dumps(r["publisher"]) for r in rows if r["publisher"]}))
    out["inventory"] = rows
    app = lab / "app"
    if not list(app.glob("*.whl")):
        app.mkdir(exist_ok=True)
        src = lab / "src"
        shutil.copytree(alpha, src, ignore=shutil.ignore_patterns(".git", "node_modules", "desktop", "__pycache__"))
        sh([f"{BUNDLED}/bin/python3", "-m", "pip", "wheel", "--no-deps", "--no-build-isolation", "--no-index",
            "-w", app, src], env=dict(env_for(lab), SOURCE_DATE_EPOCH="1700000000"))
    wheel = next(app.glob("*.whl"))
    links = lab / "links"
    links.mkdir(exist_ok=True)
    for d in ("dl311", "dl313", "dl314"):
        for p in (lab / d).glob("*.whl"):
            shutil.copy2(p, links / p.name)
    shutil.copy2(wheel, links / wheel.name)
    full = write_lock(rows, links / wheel.name, lab / "lock-full.txt")
    core = write_lock(rows, links / wheel.name, lab / "lock-core.txt", only=CORE)
    out["lock"] = dict(full_lines=len(full.read_text().splitlines()), core_lines=len(core.read_text().splitlines()),
                       full_sha256=h(full), core_sha256=h(core))
    runs = lab / "runs"
    shutil.rmtree(runs, ignore_errors=True)
    runs.mkdir()
    sc = {}
    # A · minimal Core (no MCP, agents or UI) on 3.13, 3.11 and 3.12
    for tag, py in (("core_py313", "/usr/bin/python3.13"), ("core_py311", "/usr/bin/python3.11"),
                    ("core_py312", "/usr/bin/python3.12")):
        vpy = venv(py, runs / tag)
        r = install(vpy, core, links, None)
        site = next((runs / tag / "lib").glob("python3.*/site-packages"))
        root = runs / f"{tag}-proj"
        root.mkdir()
        sc[tag] = dict(install_rc=r["rc"], install_ms=r["ms"], dists=dists(vpy), record=record_check(site),
                       mcp_importable=sh([vpy, "-c", "import mcp"])["rc"] == 0,
                       site_bytes=sum(f.stat().st_size for f in site.rglob("*") if f.is_file()),
                       smoke=core_smoke(vpy, root) if r["rc"] == 0 else r["out"][-400:])
    # B · full [mcp] on 3.13 with an offline MCP session served by the installed Core
    vpy = venv("/usr/bin/python3.13", runs / "full_py313")
    r = install(vpy, full, links, None, extra=())
    site = next((runs / "full_py313" / "lib").glob("python3.*/site-packages"))
    root = runs / "full-proj"
    root.mkdir()
    smoke = core_smoke(vpy, root)
    sc["full_py313"] = dict(install_rc=r["rc"], install_ms=r["ms"], dists=len(dists(vpy)), record=record_check(site),
                            site_bytes=sum(f.stat().st_size for f in site.rglob("*") if f.is_file()), smoke=smoke,
                            mcp=mcp_smoke(vpy, vpy, root, smoke["task"]) if smoke["task"] else None)
    # C · embedded relocatable runtime: bundled CPython 3.14 + app in --target, moved, run offline
    emb = runs / "embedded"
    shutil.copytree(BUNDLED, emb / "runtime", symlinks=True)
    r = install(emb / "runtime" / "bin" / "python3", full, links, emb / "app")
    moved = runs / "moved-elsewhere" / "AI Coordinator"
    moved.parent.mkdir()
    shutil.move(emb, moved)
    launcher = moved / "ai-coordinator"
    launcher.write_text('#!/bin/sh\nhere="$(cd "$(dirname "$0")" && pwd)"\n'
                        'PYTHONPATH="$here/app" exec "$here/runtime/bin/python3" -I -c '
                        '"import sys;sys.path.insert(0,sys.argv.pop(1));from ai_coordinator.cli import main;'
                        'sys.exit(main())" "$here/app" "$@"\n')
    launcher.chmod(0o755)
    root = runs / "embedded-proj"
    root.mkdir()
    env = env_for(root)
    new = offline([launcher, "new", "--project", root, "--goal", "embutido"], env=env, cwd=root)
    tid = last_json(new["out"])["id"] if new["rc"] == 0 else None
    shim = moved / "py"
    shim.write_text('#!/bin/sh\nhere="$(cd "$(dirname "$0")" && pwd)"\nPYTHONPATH="$here/app" exec '
                    '"$here/runtime/bin/python3" "$@"\n')
    shim.chmod(0o755)
    sc["embedded_py314"] = dict(install_rc=r["rc"], install_ms=r["ms"], record=record_check(moved / "app"),
                                bytes=sum(f.stat().st_size for f in moved.rglob("*") if f.is_file()),
                                path_has_space=" " in str(moved), new_rc=new["rc"],
                                executable=sh([shim, "-c", "import sys,ai_coordinator as a;print(sys.executable, a.__file__)"])["out"].strip(), mcp=mcp_smoke(shim, "/usr/bin/python3.13", root, tid) if tid else new["out"][-300:])
    out["scenarios"] = sc
    # Negative controls
    neg = {}
    def neg_dir(name):
        d = runs / f"neg-{name}"
        shutil.copytree(links, d)
        return d
    d = neg_dir("tampered")
    victim = next(d.glob("pydantic_core-*cp313*.whl"))
    data = bytearray(victim.read_bytes()); data[len(data) // 2] ^= 0xFF; victim.write_bytes(bytes(data))
    neg["tampered_wheel"] = install(venv("/usr/bin/python3.13", runs / "n1"), full, d, None)
    d = neg_dir("missing")
    next(d.glob("anyio-*.whl")).unlink()
    neg["missing_wheel"] = install(venv("/usr/bin/python3.13", runs / "n2"), full, d, None)
    d = runs / "neg-incompatible"
    d.mkdir()
    for p in (lab / "dl313").glob("*.whl"):
        shutil.copy2(p, d / p.name)
    shutil.copy2(wheel, d / wheel.name)
    neg["incompatible_abi"] = install(Path(f"{BUNDLED}/bin/python3"), full, d, runs / "n3")
    wrong = runs / "lock-wrong-pin.txt"
    wrong.write_text(re.sub(r"^starlette==\S+", "starlette==1.7.0", full.read_text(), flags=re.M))
    neg["wrong_pin"] = install(venv("/usr/bin/python3.13", runs / "n4"), wrong, links, None)
    nover = runs / "lock-unpinned.txt"
    nover.write_text(re.sub(r"^idna==(\S+) .*$", r"idna==\1", full.read_text(), flags=re.M))
    neg["unhashed_extra"] = install(venv("/usr/bin/python3.13", runs / "n5"), nover, links, None)
    # attacker controls wheel dir AND lock: install passes, independent PyPI digest catches it
    d = neg_dir("relocked")
    victim = next(d.glob("idna-*.whl"))
    with zipfile.ZipFile(victim, "a") as z:
        z.writestr("idna/_evil.py", "print('x')\n")
    relock = runs / "lock-relocked.txt"
    relock.write_text(re.sub(r"^idna==(\S+) .*$", lambda m: f"idna=={m.group(1)} --hash=sha256:{h(victim)}",
                             full.read_text(), flags=re.M))
    n6 = install(venv("/usr/bin/python3.13", runs / "n6"), relock, d, None)
    pypi = {r["file"]: r["pypi_sha256"] for r in rows}
    neg["tampered_and_relocked"] = dict(install_rc=n6["rc"],
                                        independent_check=dict(file=victim.name, local=h(victim),
                                                               pypi=pypi[victim.name], match=h(victim) == pypi[victim.name]))
    # post-install tampering of a dependency inside the minimal Core venv
    site = next((runs / "core_py313" / "lib").glob("python3.*/site-packages"))
    target = next(site.glob("cryptography/__about__.py"))
    target.write_text(target.read_text() + "\n# altered\n")
    neg["post_install_tamper"] = record_check(site)
    for k, v in neg.items():
        if isinstance(v, dict) and "out" in v:
            v["out"] = v["out"][-500:]
    out["negatives"] = neg
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("lab", type=Path)
    p.add_argument("alpha", type=Path)
    a = p.parse_args()
    print(json.dumps(execute(a.lab.resolve(), a.alpha.resolve()), indent=2, ensure_ascii=False))
