"""M27 · Which MCP tools of the installed alpha.2 can run without any agent quota: every
non-delegating tool is called inside a network namespace with no interfaces, served by the
offline-installed Core (M25). delegate_to_worker is classified but deliberately NOT called (it
may start configured model CLIs). The 5 bridge tools are classified from source only, since the
bridge belongs to another campaign and stays off."""
import asyncio
import ast
import json
import os
from pathlib import Path
import subprocess
import sys

CLIENT = r'''
import asyncio, json, sys, time
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
py, root, env = sys.argv[1], sys.argv[2], json.loads(sys.argv[3])
async def main():
    p = StdioServerParameters(command=py, args=["-W", "ignore", "-m", "ai_coordinator.mcp_server"], env=env, cwd=root)
    out = {}
    async with stdio_client(p) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            out["tools"] = sorted(t.name for t in (await s.list_tools()).tools)
            async def call(name, args):
                t0 = time.perf_counter()
                res = await s.call_tool(name, args)
                out[name] = dict(error=res.is_error, ms=round((time.perf_counter() - t0) * 1000, 1))
                return res
            await call("bootstrap_project", {"project_path": root})
            made = await call("create_task", {"project_path": root, "goal": "sem cota"})
            tid = (made.structured_content or {}).get("id") or json.loads(made.content[0].text)["id"]
            await call("list_active_tasks", {"project_path": root})
            got = await call("resume_task", {"task_id": tid})
            rev = (got.structured_content or {}).get("task", {}).get("revision") or json.loads(got.content[0].text)["task"]["revision"]
            await call("save_checkpoint", {"task_id": tid, "revision": rev, "patch": {"summary": "offline"}})
            await call("list_routes", {})
            await call("plan_worker", {"category": "code", "refresh": True})
    print(json.dumps(out))
asyncio.run(main())
'''


def classify(src):
    tree = ast.parse((src / "src/ai_coordinator/mcp_server.py").read_text())
    rows = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and any(
                isinstance(d, ast.Call) and getattr(d.func, "attr", "") == "tool" for d in node.decorator_list):
            doc = ast.get_docstring(node) or ""
            calls = {getattr(n.func, "attr", getattr(n.func, "id", "")) for n in ast.walk(node) if isinstance(n, ast.Call)}
            rows[node.name] = dict(quota="may_consume" if "delegate" in calls or "quota" in doc.lower() else "none",
                                   path="bridge ToolBroker" if "invoke" in calls or "runtime" in calls else "Core direct")
    return rows


def execute(venv_py, src, scratch):
    root = scratch / "proj"
    root.mkdir(parents=True)
    (root / "home").mkdir()
    env = dict(PATH="/usr/bin:/bin", HOME=str(root / "home"), AI_COORDINATOR_HOME=str(root / "state"), LANG="C.UTF-8")
    script = scratch / "client.py"
    script.write_text(CLIENT)
    r = subprocess.run(["unshare", "-rn", "/usr/bin/python3.13", "-I", str(script), str(venv_py), str(root),
                        json.dumps(env)], capture_output=True, text=True, timeout=120, env=env)
    return dict(network="none (unshare -rn)", rc=r.returncode,
                calls=json.loads(r.stdout.strip().splitlines()[-1]) if r.returncode == 0 else r.stderr[-600:],
                classification=classify(src))


if __name__ == "__main__":
    venv_py, src, scratch = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    print(json.dumps(execute(venv_py, src.resolve(), scratch.resolve()), indent=2, ensure_ascii=False))
