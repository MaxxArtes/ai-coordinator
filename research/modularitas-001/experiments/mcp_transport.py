"""Test real SDK 1.x stdio against an explicitly separate read-only adapter."""
import argparse
import asyncio
from importlib.metadata import version
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from experiments.common import environment, run


def snapshot(root, task_id):
    db_path = root / "state" / "coordination.sqlite"
    with sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True) as db:
        row = db.execute("SELECT status,revision,snapshot FROM tasks WHERE id=?", (task_id,)).fetchone()
        count, = db.execute("SELECT count(*) FROM runs WHERE task_id=?", (task_id,)).fetchone()
        return row, count


def response(result):
    assert not result.isError
    if result.structuredContent is not None:
        return result.structuredContent
    text, = result.content
    return json.loads(text.text)


async def session(server, task_id):
    async with stdio_client(server) as (reader, writer):
        async with ClientSession(reader, writer) as core:
            init = await core.initialize()
            tools = sorted(tool.name for tool in (await core.list_tools()).tools)
            capability = response(await core.call_tool("capabilities", {}))
            found = response(await core.call_tool("task_get", {"task_id":task_id}))
            missing = response(await core.call_tool("task_get", {"task_id":"0"*32}))
            assert tools == ["capabilities","task_get"]
            assert capability["effects"] is False and capability["contract"] == 1
            assert found["task"]["id"] == task_id and missing == {"error":"TASK_UNAVAILABLE"}
            return dict(protocol=init.protocolVersion,tools=tools,revision=found["task"]["revision"])


async def exercise(source):
    results = []
    with TemporaryDirectory(prefix="modularitas-mcp-") as temporary:
        for rep in range(3):
            root = Path(temporary) / str(rep)
            root.mkdir()
            env = dict(environment(root),PYTHONPATH=str(source/"src"))
            service = Path(__file__).resolve().parent.parent / "prototypes" / "mcp_stdio_legacy_lab.py"
            init = ("from ai_coordinator.api import Coordinator; import sys; "
                    "c=Coordinator(); print(c.new_task(sys.argv[1], 'leitura via stdio')['id']); c.close()")
            task = run([sys.executable,"-c",init,root],env,root).stdout.strip()
            before = snapshot(root,task)
            server = StdioServerParameters(command=sys.executable,args=[str(service)],env=env,cwd=str(root))
            first = await asyncio.wait_for(session(server,task),timeout=10)
            second = await asyncio.wait_for(session(server,task),timeout=10)
            assert first == second and snapshot(root,task) == before
            results.append(dict(rep=rep,**first,connections=2,persisted_effects=0))
    return dict(sdk=version("mcp"),internal_transport=False,scenarios=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("alpha",type=Path)
    args = parser.parse_args()
    print(json.dumps(asyncio.run(exercise(args.alpha.resolve())),indent=2))
