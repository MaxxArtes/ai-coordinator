"""M17 · Same task read through CLI, Python API, internal MCP 2.x server and the Node SDK
prototype; field-level comparison and strict TypeScript checks of every payload against the
laboratory contract types, with negative controls."""
import argparse
import asyncio
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from experiments.common import environment, run

LAB = Path(__file__).resolve().parent.parent
PY313 = "/usr/bin/python3.13"


def shape(value):
    if isinstance(value, dict):
        return {k: shape(v) for k, v in sorted(value.items())}
    if isinstance(value, list):
        return [shape(value[0])] if value else []
    return type(value).__name__


def via_mcp(src, root, task_id):
    code = r"""
import asyncio, json, sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
async def go():
    p = StdioServerParameters(command=sys.executable, args=['-W','ignore','-m','ai_coordinator.mcp_server'],
                              env=dict(__import__('os').environ), cwd=sys.argv[2])
    async with stdio_client(p) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            res = await s.call_tool('resume_task', {'task_id': sys.argv[1]})
            data = res.structured_content
            print(json.dumps(data.get('result', data) if isinstance(data, dict) and set(data) == {'result'} else data,
                             ensure_ascii=False))
asyncio.run(go())
"""
    env = dict(environment(root), PYTHONPATH=str(src / "src"))
    return json.loads(run([PY313, "-c", code, task_id, root], env, root).stdout)


def via_node(src, root, task_id):
    script = root / "get.mjs"
    script.write_text(
        f"import {{reader}} from {json.dumps((LAB / 'prototypes' / 'reader_client.mjs').as_uri())};\n"
        f"const c = reader({json.dumps(sys.executable)}, {json.dumps(str(LAB / 'prototypes' / 'reader_service.py'))}, process.env);\n"
        f"const r = await c.request('task.get', {{task_id: {json.dumps(task_id)}}});\n"
        "console.log(JSON.stringify(r.result)); c.close();\n")
    env = dict(environment(root), PYTHONPATH=str(src / "src"))
    return json.loads(run(["node", script], env, root).stdout)


def tsc(root, name, body):
    folder = root / "ts"
    folder.mkdir(exist_ok=True)
    for f in ("contract.d.ts", "contract.generated.d.ts", "reader_client.d.mts", "reader_client.mjs",
              "reader_client.v2.d.mts"):
        if (LAB / "prototypes" / f).exists():
            shutil.copyfile(LAB / "prototypes" / f, folder / f)
    shutil.copyfile(LAB / "prototypes" / "reader_client.mjs", folder / "reader_client.v2.mjs")
    (folder / f"{name}.mts").write_text(body)
    r = subprocess.run(["tsc", "--strict", "--noEmit", "--module", "nodenext", "--moduleResolution", "nodenext",
                        "--target", "es2022", "--lib", "es2022,dom", "--skipLibCheck", str(folder / f"{name}.mts")],
                       capture_output=True, text=True, cwd=folder, timeout=120)
    (folder / f"{name}.mts").unlink()
    return dict(exit=r.returncode, first_error=next((l for l in r.stdout.splitlines() if "error TS" in l), "")[-160:])


def ts_type(value):
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, str):
        return "string"
    if value is None:
        return "string | null"
    if isinstance(value, list):
        return "unknown[]"
    return "{" + " ".join(f"{json.dumps(k)}: {ts_type(v)};" for k, v in sorted(value.items())) + "}"


def generate(sample, target):
    """Codegen from a Core response sample (laboratory stand-in for schema-driven generation)."""
    task = " ".join(f"{json.dumps(k)}: {ts_type(v)};" for k, v in sorted(sample["task"].items()))
    target.write_text("// GENERATED from a Core 0.7.0a2 task.get sample by contract_lab.py; do not edit.\n"
                      f"export interface Task {{ {task} }}\n"
                      "export interface TaskGetResult { task: Task; recent_runs: unknown[]; }\n")


def execute(src):
    out = {}
    with TemporaryDirectory(prefix="modularitas-contract-") as scratch:
        root = Path(scratch) / "projeto"
        root.mkdir()
        env = dict(environment(root), PYTHONPATH=str(src / "src"))
        cli = [sys.executable, "-W", "ignore", "-m", "ai_coordinator.cli"]
        task = json.loads(run([*cli, "new", "--project", root, "--goal", "contrato canônico ç"], env, root).stdout)
        (root / "cp.json").write_text(json.dumps({"summary": "estado", "next_step": "ler"}))
        run([*cli, "checkpoint", "--task", task["id"], "--revision", task["revision"], "--file", root / "cp.json"], env, root)
        views = {
            "cli_resume": json.loads(run([*cli, "resume", "--task", task["id"]], env, root).stdout),
            "api_resume": json.loads(run([sys.executable, "-W", "ignore", "-c",
                                          "import json,sys;from ai_coordinator.api import Coordinator\n"
                                          "with Coordinator() as c: print(json.dumps(c.resume(sys.argv[1]),ensure_ascii=False))",
                                          task["id"]], env, root).stdout),
            "mcp2_resume_task": via_mcp(src, root, task["id"]),
            "node_task_get": via_node(src, root, task["id"]),
        }
        ref = views["api_resume"]
        out["top_level_keys"] = {k: sorted(v) for k, v in views.items()}
        out["task_keys_equal"] = {k: sorted(v["task"]) == sorted(ref["task"]) for k, v in views.items()}
        out["shape_equal_to_api"] = {k: shape(v) == shape(ref) for k, v in views.items()}
        out["core_fields_equal"] = {k: all(v["task"][f] == ref["task"][f] for f in
                                           ("id", "goal", "revision", "status", "snapshot"))
                                    for k, v in views.items()}
        out["extra_top_level_vs_api"] = {k: sorted(set(v) - set(ref)) for k, v in views.items()}
        out["missing_top_level_vs_api"] = {k: sorted(set(ref) - set(v)) for k, v in views.items()}
        hand = {"id", "project", "goal", "status", "revision", "snapshot", "created", "updated"}
        out["task_fields_missing_in_handwritten_types"] = sorted(set(ref["task"]) - hand)
        generate(ref, LAB / "prototypes" / "contract.generated.d.ts")
        checks = {}
        for name, payload in views.items():
            body = ("import type {TaskGetResult} from './contract.js';\n"
                    f"const value = {json.dumps(payload, ensure_ascii=False)} satisfies TaskGetResult;\n"
                    "export const revision: number = value.task.revision;\n")
            checks[name] = tsc(Path(scratch), name.replace("-", "_"), body)
        generated = {}
        for name, payload in views.items():
            generated[name] = tsc(Path(scratch), "g_" + name, "import type {TaskGetResult} from './contract.generated.js';\n"
                                  f"export const v = {json.dumps(payload, ensure_ascii=False)} satisfies TaskGetResult;\n")
        broken = json.loads(json.dumps(ref))
        del broken["task"]["revision"]
        generated["negative_missing_revision"] = tsc(Path(scratch), "neg1",
            "import type {TaskGetResult} from './contract.generated.js';\n"
            f"export const v = {json.dumps(broken, ensure_ascii=False)} satisfies TaskGetResult;\n")
        checks["sdk_consumer_query"] = tsc(Path(scratch), "consumer",
            "import {reader} from './reader_client.mjs';\n"
            "const c = reader('python3', 'svc.py', {});\n"
            "const r = await c.request('task.get', {task_id: 'x'});\n"
            "if ('result' in r && 'task' in r.result) { const n: number = r.result.task.revision; console.log(n); }\n"
            "c.close();\n")
        checks["negative_sdk_effect_operation"] = tsc(Path(scratch), "neg2",
            "import {reader} from './reader_client.mjs';\n"
            "const c = reader('python3', 'svc.py', {});\n"
            "await c.request('task.create');\n")
        generated["sdk_v2_consumer_query"] = tsc(Path(scratch), "consumer2",
            "import {reader} from './reader_client.v2.mjs';\n"
            "const c = reader('python3', 'svc.py', {});\n"
            "const r = await c.request('task.get', {task_id: 'x'});\n"
            "if ('result' in r) { const n: number = r.result.task.revision; console.log(n); }\n"
            "c.close();\n")
        generated["negative_sdk_v2_effect_operation"] = tsc(Path(scratch), "neg3",
            "import {reader} from './reader_client.v2.mjs';\n"
            "const c = reader('python3', 'svc.py', {});\n"
            "await c.request('task.create' as never as 'task.get', {} as never);\nawait c.request('task.cancel');\n")
        out["typescript_handwritten_v1"] = checks
        out["typescript_generated"] = generated
        out["tsc_version"] = subprocess.run(["tsc", "--version"], capture_output=True, text=True).stdout.strip()
        out["node_version"] = subprocess.run(["node", "--version"], capture_output=True, text=True).stdout.strip()
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    print(json.dumps(execute(parser.parse_args().source.resolve()), indent=2, ensure_ascii=False))
