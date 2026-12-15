"""M13 · Real internal alpha.2 MCP server (ai_coordinator.mcp_server) over stdio with the
MCP SDK 2.x present on the host. Query vs effect separation, errors, reconnection and
concurrent sessions. Temporary state only; bridge and workers never activated."""
import argparse
import asyncio
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
import sqlite3
import sys
import time
from tempfile import TemporaryDirectory

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from experiments.common import environment, run


def state(root):
    db = root / "state" / "coordination.sqlite"
    with sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True) as con:
        tasks = con.execute("SELECT id,status,revision,snapshot FROM tasks ORDER BY id").fetchall()
        runs = con.execute("SELECT count(*) FROM runs").fetchone()[0]
    return dict(tasks=tasks, runs=runs,
                digest=sha256(json.dumps([tasks, runs], ensure_ascii=False).encode()).hexdigest())


def payload(result):
    if result.is_error:
        return {"__error__": " ".join(getattr(c, "text", "") for c in result.content)[:300]}
    if result.structured_content is not None:
        data = result.structured_content
        return data.get("result", data) if isinstance(data, dict) and set(data) == {"result"} else data
    return json.loads(result.content[0].text)


def server(src, root):
    env = dict(environment(root), PYTHONPATH=str(src / "src"))
    return StdioServerParameters(command=sys.executable, args=["-W", "ignore", "-m", "ai_coordinator.mcp_server"],
                                 env=env, cwd=str(root))


async def session(src, root, task_id, create=False):
    async with stdio_client(server(src, root)) as (reader, writer):
        async with ClientSession(reader, writer) as core:
            t0 = time.perf_counter()
            init = await core.initialize()
            init_ms = (time.perf_counter() - t0) * 1000
            tools = sorted(t.name for t in (await core.list_tools()).tools)
            before = state(root)
            got = payload(await core.call_tool("resume_task", {"task_id": task_id}))
            after_query = state(root)
            missing = payload(await core.call_tool("resume_task", {"task_id": "0" * 16}))
            active = payload(await core.call_tool("list_active_tasks", {"project_path": str(root)}))
            created = None
            if create:
                created = payload(await core.call_tool("create_task", {"project_path": str(root),
                                                                       "goal": "criada via MCP 2.x"}))
            after = state(root)
            return dict(protocol=getattr(init, "protocol_version", None) or getattr(init, "protocolVersion", None),
                        server=getattr(init.server_info if hasattr(init, "server_info") else init.serverInfo,
                                       "version", None),
                        init_ms=round(init_ms, 1), tools=tools,
                        query_effect_free=before["digest"] == after_query["digest"],
                        resumed_revision=got.get("task", {}).get("revision") if isinstance(got, dict) else None,
                        resumed_status=got.get("task", {}).get("status") if isinstance(got, dict) else None,
                        missing_is_error="__error__" in missing if isinstance(missing, dict) else False,
                        active_count=len(active) if isinstance(active, list) else None,
                        created=bool(created and "id" in created),
                        tasks_delta=len(after["tasks"]) - len(before["tasks"]))


async def concurrent(src, root, task_id, n):
    t0 = time.perf_counter()
    results = await asyncio.gather(*(session(src, root, task_id, create=True) for _ in range(n)),
                                   return_exceptions=True)
    return dict(n=n, wall_ms=round((time.perf_counter() - t0) * 1000, 1),
                errors=[repr(r)[:200] for r in results if isinstance(r, BaseException)],
                ok=sum(not isinstance(r, BaseException) for r in results))


def execute(src):
    out = dict(sdk=version("mcp"), python=sys.version.split()[0], scenarios=[], concurrency=[])
    with TemporaryDirectory(prefix="modularitas-mcp2-") as scratch:
        for i in range(3):
            root = Path(scratch) / f"p{i}"
            root.mkdir()
            env = dict(environment(root), PYTHONPATH=str(src / "src"))
            task = json.loads(run([sys.executable, "-W", "ignore", "-m", "ai_coordinator.cli", "new",
                                   "--project", root, "--goal", f"mcp interno {i}"], env, root).stdout)
            first = asyncio.run(session(src, root, task["id"]))
            second = asyncio.run(session(src, root, task["id"], create=True))
            cli = json.loads(run([sys.executable, "-W", "ignore", "-m", "ai_coordinator.cli", "resume",
                                  "--task", task["id"]], env, root).stdout)
            out["scenarios"].append(dict(project=i, sessions=[first, second],
                                         cli_resume_status=cli["task"]["status"],
                                         cli_resume_runs=len(cli.get("runs", []))))
        root = Path(scratch) / "conc"
        root.mkdir()
        env = dict(environment(root), PYTHONPATH=str(src / "src"))
        task = json.loads(run([sys.executable, "-W", "ignore", "-m", "ai_coordinator.cli", "new",
                               "--project", root, "--goal", "concorrência"], env, root).stdout)
        for n in (2, 4, 8):
            result = asyncio.run(concurrent(src, root, task["id"], n))
            result["tasks_total"] = len(state(root)["tasks"])
            out["concurrency"].append(result)
        with sqlite3.connect((root / "state" / "coordination.sqlite").as_uri() + "?mode=ro", uri=True) as con:
            out["concurrency_integrity"] = con.execute("PRAGMA integrity_check").fetchone()[0]
            out["concurrency_unique_ids"] = con.execute(
                "SELECT count(*)=count(DISTINCT id) FROM tasks").fetchone()[0] == 1
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    print(json.dumps(execute(parser.parse_args().source.resolve()), indent=2, ensure_ascii=False))
