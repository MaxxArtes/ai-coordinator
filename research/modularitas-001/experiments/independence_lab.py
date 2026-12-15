"""M12 · Independence between Core, CLI, API, MCP and agents: static import graph plus real
runs with optional modules blocked, across the Python interpreters present on the host."""
import argparse
import ast
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

from experiments.common import environment, run

PYTHONS = ("python3.11", "python3.12", "python3.13")
BLOCKER = r"""
import sys, importlib.abc
BLOCK = set(filter(None, '{blocked}'.split(',')))
class Block(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path=None, target=None):
        if name.split('.')[0] in BLOCK:
            raise ModuleNotFoundError(f"lab-blocked {{name}}", name=name)
sys.meta_path.insert(0, Block())
"""
PROBE = r"""
import json, sys, os
from ai_coordinator import api
before = set(sys.modules)
t = api.new_task(project=os.getcwd(), goal="independência ação") if hasattr(api, "new_task") else None
loaded = sorted(m for m in sys.modules if m.split('.')[0] in ('mcp','cryptography','ai_coordinator'))
print(json.dumps(dict(task=bool(t), api_functions=sorted(n for n in dir(api) if not n.startswith('_'))[:60],
                      loaded=loaded)))
"""


def graph(src):
    pkg = src / "src" / "ai_coordinator"
    mods = {p.stem: p for p in pkg.glob("*.py")}
    mods.update({d.name: d / "__init__.py" for d in pkg.iterdir() if (d / "__init__.py").exists()})
    edges, external = {}, {}
    for name, path in mods.items():
        deps, ext = set(), set()
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom):
                if node.level:
                    deps.update([node.module.split(".")[0]] if node.module else [a.name for a in node.names])
                elif node.module and node.module.startswith("ai_coordinator."):
                    deps.add(node.module.split(".")[1])
                elif node.module:
                    ext.add(node.module.split(".")[0])
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.startswith("ai_coordinator."):
                        deps.add(alias.name.split(".")[1])
                    else:
                        ext.add(alias.name.split(".")[0])
        edges[name], external[name] = sorted(deps & set(mods) - {name}), sorted(ext)

    def closure(start):
        seen, stack = set(), [start]
        while stack:
            for dep in edges.get(stack.pop(), []):
                if dep not in seen:
                    seen.add(dep)
                    stack.append(dep)
        return sorted(seen)
    importers = lambda ext: sorted(m for m, e in external.items() if ext in e)
    return dict(modules=len(mods), closures={m: closure(m) for m in ("storage", "api", "cli", "mcp_server")},
                api_imports_cli="cli" in edges["api"], storage_imports_interfaces=sorted(
                    set(closure("storage")) & {"cli", "api", "mcp_server", "bridge"}),
                mcp_importers=importers("mcp"), cryptography_importers=importers("cryptography"),
                cryptography_in_api_closure=any(m in closure("api") for m in importers("cryptography")))


def runtime(src, python, blocked, root):
    env = dict(environment(root), PYTHONPATH=str(src / "src"))
    pre = BLOCKER.format(blocked=",".join(blocked))
    api_res = run([python, "-W", "ignore", "-c", pre + PROBE], env, root, ok=False)
    cli_new = run([python, "-W", "ignore", "-c", pre + "import sys;from ai_coordinator.cli import main;"
                   "sys.argv=['ai-coordinator','new','--project','.','--goal','cli sem mcp'];sys.exit(main())"],
                  env, root, ok=False)
    mcp_entry = run([python, "-W", "ignore", "-c", pre + "import sys;from ai_coordinator.mcp_server import main;"
                     "sys.exit(main())"], env, root, ok=False)
    err = mcp_entry.stderr.strip().splitlines()
    return dict(python=python, blocked=blocked, api_exit=api_res.returncode,
                api=json.loads(api_res.stdout) if api_res.returncode == 0 else api_res.stderr[-300:],
                cli_new_exit=cli_new.returncode, mcp_entry_exit=mcp_entry.returncode,
                mcp_entry_traceback="Traceback" in mcp_entry.stderr,
                mcp_entry_last_line=err[-1][:200] if err else "")


def execute(src):
    out = dict(graph=graph(src), runs=[])
    with TemporaryDirectory(prefix="modularitas-independence-") as scratch:
        for python in PYTHONS:
            if not shutil.which(python):
                out["runs"].append(dict(python=python, available=False))
                continue
            for blocked in ((), ("mcp",), ("mcp", "cryptography")):
                root = Path(scratch) / f"{python}-{len(blocked)}"
                root.mkdir()
                out["runs"].append(runtime(src, python, list(blocked), root))
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    print(json.dumps(execute(parser.parse_args().source.resolve()), indent=2, ensure_ascii=False))
