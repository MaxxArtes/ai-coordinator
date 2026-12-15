"""Alpha.2 local Core, CLI and MCP callback consistency tests; no workers."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
from threading import Barrier
from types import ModuleType
from unittest.mock import patch

from experiments.common import environment, run


class CaptureServer:
    """Records decorators for in-process callback invocation."""
    def __init__(self, name, **_):
        self.name = name
        self.tools = {}

    def tool(self, **_):
        def register(callback):
            self.tools[callback.__name__] = callback
            return callback
        return register


def callbacks():
    from ai_coordinator.mcp_server import create_server
    container = ModuleType("mcp")
    server = ModuleType("mcp.server")
    server.MCPServer = CaptureServer
    with patch.dict(sys.modules, {"mcp":container, "mcp.server":server}):
        return create_server().tools


def effect_summary(home, task_id):
    database = home / "coordination.sqlite"
    with sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True) as db:
        state = db.execute("SELECT revision,status,snapshot FROM tasks WHERE id=?",(task_id,)).fetchone()
        runs = db.execute("SELECT status FROM runs WHERE task_id=? ORDER BY id",(task_id,)).fetchall()
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
    return dict(revision=state[0], status=state[1], snapshot=json.loads(state[2]), runs=runs)


def operator(root, argv):
    """Create a reservation in a child that exits without starting a worker."""
    from ai_coordinator.api import Coordinator
    with Coordinator(root) as coordinator:
        run_id, _, _ = coordinator.store.reserve(argv, "code", "benign fixture", max_calls=1)
        print(json.dumps({"run_id":run_id}))


def exercise(alpha):
    sys.path.insert(0,str(alpha / "src"))
    from ai_coordinator.api import Coordinator
    from ai_coordinator import __version__
    results = []
    with TemporaryDirectory(prefix="modularitas-consistency-") as tmp:
        root = Path(tmp)
        env = dict(environment(root), PYTHONPATH=str(alpha / "src"))
        cli = [sys.executable, "-m", "ai_coordinator.cli"]
        project = root / "projeto espaço revisão"
        project.mkdir()
        cwd = Path.cwd()
        # PATH inventories are controlled. Fake tools write a marker only if started.
        agents = root / "agent-bin"
        agents.mkdir()
        marker = root / "agent-launched"
        shell = "#!/bin/sh\nprintf bad > " + repr(str(marker)) + "\n"

        def classify_cli(args):
            result = run([*cli,*args], env, root, ok=False)
            return result.returncode, json.loads(result.stdout) if result.stdout.strip() and not result.returncode else None

        names = ("codex", "claude", "opencode", "agy")
        for count in (0,1,4):
            for agent in names[:count]:
                entry = agents / agent
                entry.write_text(shell)
                entry.chmod(0o700)
            env["PATH"] = str(agents)
            with patch.dict("os.environ",env,clear=True):
                mcp = callbacks()
                with Coordinator() as core:
                    created = core.new_task(project,f"relatório API {count}")
                    code, from_cli = classify_cli(["new","--project",project,"--goal",f"relatório CLI {count}"])
                    assert code == 0
                    from_mcp = mcp["create_task"](str(project),f"relatório callback {count}")
                    ids = [item["id"] for item in (created,from_cli,from_mcp)]
                    listed = {item["id"] for item in core.active_tasks(project)}
                    assert set(ids) <= listed and len(set(ids)) == 3
                    task = created
                    snapshot = effect_summary(Path(env["AI_COORDINATOR_HOME"]),task["id"])
                    api_value = core.resume(task["id"])
                    assert api_value == mcp["resume_task"](task["id"])
                    assert effect_summary(Path(env["AI_COORDINATOR_HOME"]),task["id"]) == snapshot
                    patch_file = root / "patch.json"
                    patch_file.write_text(json.dumps({"summary":"revx"}))
                    revision = task["revision"]
                    status, updated = classify_cli(["checkpoint","--task",task["id"],"--revision",revision,
                                                     "--file",patch_file])
                    assert status == 0 and updated["revision"] == revision+1
                    assert mcp["resume_task"](task["id"])["task"] == updated
                    for update in (core.checkpoint,mcp["save_checkpoint"]):
                        try:
                            update(task["id"],revision,{"summary":"obsoleto"})
                        except ValueError:
                            pass
                        else:
                            raise AssertionError("Stale update accepted")
                    cli_stale, _ = classify_cli(["checkpoint","--task",task["id"],"--revision",revision,"--file",patch_file])
                    assert cli_stale != 0
                    final = effect_summary(Path(env["AI_COORDINATOR_HOME"]),task["id"])
                    assert final["revision"] == updated["revision"] and final["snapshot"]["summary"] == "revx"
                    assert not final["runs"]
                    results.append(dict(scenario=f"admin_inventory_{count}",operations=3,
                                        mcp_semantics="in_process_callback_double",cli_stale_exit=cli_stale,
                                        agents_started=marker.exists(),task_version_increment=1))

        env["PYTHONPATH"] = str(alpha / "src") + ":" + str(cwd)
        with patch.dict("os.environ",env,clear=True):
            with Coordinator() as core:
                task = core.new_task(project,"teste de conciliação isolada")
                task_id = task["id"]
            prepared = run([sys.executable,"-m","experiments.consistency","--prepare",
                            env["AI_COORDINATOR_HOME"],task_id],env,root)
            run_id = json.loads(prepared.stdout)["run_id"]
            with Coordinator() as core:
                after_api = core.resume(task_id)["recent_runs"][0]
            mcp = callbacks()
            assert mcp["resume_task"](task_id)["recent_runs"][0] == after_api
            assert after_api["status"] == "reserved"
            code, cli_result = classify_cli(["resume","--task",task_id])
            after_cli = cli_result["recent_runs"][0]
            assert code == 0 and after_cli["status"] == "interrupted" and after_cli["id"] == run_id
            assert mcp["resume_task"](task_id)["recent_runs"][0] == after_cli
            results.append(dict(scenario="resume_effects",before_api=after_api["status"],
                                after_cli=after_cli["status"],cli_only_keys=sorted(set(cli_result)-{"task","recent_runs"}),
                                execution_started=False))

            for repetition in range(12):
                with Coordinator() as core:
                    task = core.new_task(project, f"concorrência sintética {repetition}")
                gate = Barrier(3)
                patch_file = root / "race.json"
                patch_file.write_text(json.dumps({"summary":"CLI"}))

                def cli_write():
                    gate.wait(timeout=10)
                    code, _ = classify_cli(["checkpoint","--task",task["id"],"--revision",
                                            task["revision"],"--file",patch_file])
                    return code == 0
                def api_write(callback):
                    gate.wait(timeout=10)
                    try:
                        callback(task["id"],task["revision"],{"summary":"Python"})
                    except ValueError as exc:
                        if "Revisao mudou" not in str(exc):
                            raise
                        return False
                    return True
                def core_write(*args):
                    with Coordinator() as core:
                        return core.checkpoint(*args)
                with ThreadPoolExecutor(max_workers=3) as pool:
                    futures = (pool.submit(cli_write),pool.submit(api_write,core_write),
                               pool.submit(api_write,mcp["save_checkpoint"]))
                    wins = [future.result(timeout=15) for future in futures]
                state = effect_summary(Path(env["AI_COORDINATOR_HOME"]),task["id"])
                assert sum(wins) == 1 and state["revision"] == task["revision"]+1 and not state["runs"]
                results.append(dict(scenario="checkpoint_contention",rep=repetition,
                                    winner=("cli","api","mcp_callback")[wins.index(True)],
                                    writes=sum(wins),revision_increment=state["revision"]-task["revision"]))
        assert not marker.exists()
        runtime_sdk = run([sys.executable, "-m", "ai_coordinator.mcp_server"], env, root, ok=False)
        assert runtime_sdk.returncode == 2
    return dict(version=__version__, python=sys.version.split()[0], real_mcp_exit=runtime_sdk.returncode,
                mcp_callback_double=True, cases=results)


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--prepare":
        operator(sys.argv[2],sys.argv[3])
    else:
        parser = argparse.ArgumentParser()
        parser.add_argument("alpha",type=Path)
        args = parser.parse_args()
        print(json.dumps(exercise(args.alpha.resolve()),indent=2))
