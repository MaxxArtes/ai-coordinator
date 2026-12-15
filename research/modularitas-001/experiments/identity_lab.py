"""M16 · Verifiable build identity across channels (wheel, sdist, installed by two
interpreters) and contract digest across versions, with tampering controls."""
import argparse
import ast
from base64 import urlsafe_b64encode
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from experiments.distribution_lab import base_env, build, sh, source_copy
from prototypes.build_identity import installed_identity, verdict, wheel_identity


def install(py, wheel, target, env):
    sh([py, "-m", "pip", "install", "--no-index", "--no-deps", "--target", target, wheel], env, target.parent)
    return target


def contract(src):
    cli = (src / "src" / "ai_coordinator" / "cli.py").read_text(encoding="utf-8")
    commands = sorted(set(re.findall(r'add_parser\("([a-z0-9_-]+)"', cli)))
    tools = []
    tree = ast.parse((src / "src" / "ai_coordinator" / "mcp_server.py").read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and any(
                isinstance(d, ast.Call) and getattr(d.func, "attr", "") == "tool" for d in node.decorator_list):
            tools.append((node.name, sorted(a.arg for a in node.args.args)))
    api = ast.parse((src / "src" / "ai_coordinator" / "api.py").read_text(encoding="utf-8"))
    methods = sorted(f"{c.name}.{f.name}" for c in api.body if isinstance(c, ast.ClassDef)
                     for f in c.body if isinstance(f, ast.FunctionDef) and not f.name.startswith("_"))
    surface = dict(cli=commands, mcp=sorted(tools), api=methods)
    return dict(digest=sha256(json.dumps(surface, sort_keys=True).encode()).hexdigest(),
                counts={k: len(v) for k, v in surface.items()}, surface=surface)


def execute(alpha, stable, runtime):
    out = {}
    with TemporaryDirectory(prefix="modularitas-identity-") as scratch:
        scratch = Path(scratch)
        rt = scratch / "runtime"
        shutil.copytree(runtime, rt, symlinks=True)
        py = rt / "bin" / "python3"
        env = base_env(scratch)
        wheels = {}
        for label, mutate in (("clean", False), ("benign", True)):
            src = scratch / f"src-{label}"
            source_copy(alpha, src, mutate)
            wheel, sdist = build(py, src, scratch / f"dist-{label}", env)
            again = scratch / f"from-sdist-{label}"
            sh([py, "-m", "pip", "wheel", "--no-deps", "--no-build-isolation", "--no-index", "-w", again, sdist], env, scratch)
            wheels[label] = (wheel, next(again.glob("*.whl")))
        published = wheel_identity(wheels["clean"][0])
        out["published"] = published
        cases = {}
        cases["wheel_clean"] = verdict(published, wheel_identity(wheels["clean"][0]))
        cases["wheel_from_sdist"] = verdict(published, wheel_identity(wheels["clean"][1]))
        cases["wheel_benign_same_version"] = verdict(published, wheel_identity(wheels["benign"][0]))
        inst314 = install(py, wheels["clean"][0], scratch / "inst-314", env)
        inst313 = install(sys.executable, wheels["clean"][0], scratch / "inst-313", env)
        instb = install(py, wheels["benign"][0], scratch / "inst-benign", env)
        cases["installed_py314"] = verdict(published, installed_identity(inst314, "ai-coordinator"))
        cases["installed_py313"] = verdict(published, installed_identity(inst313, "ai-coordinator"))
        cases["installed_benign"] = verdict(published, installed_identity(instb, "ai-coordinator"))
        # Byte-compiled caches present must not change identity.
        sh([py, "-m", "compileall", "-q", inst314], env, scratch)
        cases["installed_after_compileall"] = verdict(published, installed_identity(inst314, "ai-coordinator"))
        # Local tamper: file changed, RECORD untouched.
        tam = scratch / "inst-tamper"
        shutil.copytree(inst314, tam)
        target = tam / "ai_coordinator" / "routes.example.json"
        target.write_text(target.read_text(encoding="utf-8").replace("}", " }", 1), encoding="utf-8")
        cases["installed_file_modified"] = verdict(published, installed_identity(tam, "ai-coordinator"))
        # Consistent tamper: file changed and RECORD rewritten to match.
        rec = next(tam.glob("ai_coordinator-*.dist-info")) / "RECORD"
        data = target.read_bytes()
        digest = "sha256=" + urlsafe_b64encode(sha256(data).digest()).decode().rstrip("=")
        lines = [(f"ai_coordinator/routes.example.json,{digest},{len(data)}"
                  if l.startswith("ai_coordinator/routes.example.json,") else l)
                 for l in rec.read_text(encoding="utf-8").splitlines()]
        rec.write_text("\n".join(lines) + "\n", encoding="utf-8")
        local_only = installed_identity(tam, "ai-coordinator")
        cases["record_rewritten_local_check"] = "OK" if local_only["record_ok"] else "FAIL"
        cases["record_rewritten_vs_published"] = verdict(published, local_only)
        versions = {}
        for label, site in (("clean", inst314), ("benign", instb)):
            r = sh([py, "-I", "-c", "import sys;sys.path.insert(0,sys.argv[1]);import ai_coordinator;"
                    "print(ai_coordinator.__version__)", site], env, scratch)
            versions[label] = r.stdout.strip()
        out["runtime_version_strings"] = versions
        out["cases"] = cases
    out["contract"] = {"0.6.1": contract(stable), "0.7.0a2": contract(alpha)}
    a, s = out["contract"]["0.7.0a2"]["surface"], out["contract"]["0.6.1"]["surface"]
    out["contract_delta"] = {k: dict(added=sorted(set(map(str, a[k])) - set(map(str, s[k]))),
                                     removed=sorted(set(map(str, s[k])) - set(map(str, a[k])))) for k in a}
    for v in out["contract"].values():
        v.pop("surface")
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("alpha", type=Path)
    parser.add_argument("stable", type=Path)
    parser.add_argument("runtime", type=Path)
    a = parser.parse_args()
    print(json.dumps(execute(a.alpha.resolve(), a.stable.resolve(), a.runtime.resolve()), indent=2, ensure_ascii=False))
