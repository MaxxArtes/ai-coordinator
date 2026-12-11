"""Optional MCP server exposing task state and explicitly requested workers."""
from __future__ import annotations

import json
import os
import sys
from typing import Any, Literal, TypedDict

from . import __version__
from .api import Coordinator


def create_server():
    try:
        from mcp.server import MCPServer
    except ImportError as exc:
        raise RuntimeError(
            "O servidor MCP requer a dependencia opcional; instale ai-coordinator[mcp]"
        ) from exc

    instructions = (
        "Estado de tarefas local e compartilhado entre agentes. Leia o projeto e a "
        "tarefa pertinente antes de retomar. Delegar chama um modelo externo e pode "
        "consumir quota; respostas de workers sao propostas para revisao."
    )
    if _bridge_active() and os.environ.get("AI_COORDINATOR_BRIDGE_HINT") == "1":
        instructions += (
            " For this project, use workspace_search (find text), workspace_python_symbols (Python "
            "outline), workspace_read_lines (line ranges) and read_batch (up to 8 of them in one call) "
            "instead of Grep/Glob/Read; each call is authorized and receipted by the Coordinator."
        )
    server = MCPServer("ai-coordinator", version=__version__, instructions=instructions)

    @server.tool()
    def bootstrap_project(project_path: str) -> dict[str, Any]:
        """Return shared protocol and active task summaries for a project directory."""
        with Coordinator() as coordinator:
            return coordinator.bootstrap(project_path)

    @server.tool()
    def list_active_tasks(project_path: str) -> list[dict[str, Any]]:
        """List active coordinator tasks for a project directory."""
        with Coordinator() as coordinator:
            return coordinator.active_tasks(project_path)

    @server.tool()
    def create_task(
        project_path: str,
        goal: str,
        ai_memory_workstream_id: str | None = None,
    ) -> dict[str, Any]:
        """Create a task and optionally link its ai-memory workstream UUID."""
        with Coordinator() as coordinator:
            return coordinator.new_task(project_path, goal, ai_memory_workstream_id)

    @server.tool()
    def resume_task(task_id: str) -> dict[str, Any]:
        """Read one task checkpoint and its recent worker runs."""
        with Coordinator() as coordinator:
            return coordinator.resume(task_id)

    @server.tool()
    def save_checkpoint(
        task_id: str,
        revision: int,
        patch: dict[str, Any],
        status: str | None = None,
    ) -> dict[str, Any]:
        """Save a bounded checkpoint; revision must match the latest read."""
        if status is not None and status not in {"active", "complete", "blocked"}:
            raise ValueError("Status deve ser active, complete ou blocked")
        with Coordinator() as coordinator:
            return coordinator.checkpoint(task_id, revision, patch, status)

    @server.tool()
    def list_routes() -> dict[str, Any]:
        """List configured worker routes without calling external models."""
        with Coordinator() as coordinator:
            return coordinator.routes()

    @server.tool()
    def plan_worker(category: str, refresh: bool = False) -> dict[str, Any]:
        """Inspect one worker route. Refresh checks local client catalogs only."""
        with Coordinator() as coordinator:
            return coordinator.plan(category, refresh)

    _register_bridge_tools(server)

    @server.tool()
    def delegate_to_worker(
        task_id: str,
        category: str,
        input_text: str,
        max_attempts: int = 1,
        response_format: str | None = None,
        exclude_clients: list[str] | None = None,
    ) -> dict[str, Any]:
        """Call configured external model workers; this may consume quota or balance."""
        if max_attempts not in {1, 2}:
            raise ValueError("max_attempts deve ser 1 ou 2")
        if response_format is not None and response_format not in {"text", "json", "python", "code"}:
            raise ValueError("Formato deve ser text, json, python ou code")
        with Coordinator() as coordinator:
            return coordinator.delegate(
                task_id, category, input_text, max_attempts=max_attempts,
                response_format=response_format, exclude_clients=exclude_clients,
            )

    return server


class ReadStep(TypedDict):
    tool: Literal["workspace_read_lines", "workspace_python_symbols", "workspace_search", "workspace_list_dir"]
    parameters: dict[str, Any]


def _bridge_active() -> bool:
    from . import bridge

    return bridge.enabled() and bool(os.environ.get(bridge.SESSION_ENV))


def _register_bridge_tools(server: Any) -> None:
    """Expose the experimental bridge only when its feature flag and session are set."""
    from . import bridge

    if not _bridge_active():
        return
    # Selective eager loading: only bridge tools skip Claude Code tool search.
    meta = {"anthropic/alwaysLoad": True} if os.environ.get(bridge.ALWAYS_LOAD_ENV) == "1" else None
    state: dict[str, Any] = {}

    def runtime() -> Any:
        if "runtime" not in state:
            coordinator = Coordinator()
            state["coordinator"] = coordinator
            state["runtime"] = bridge.runtime_from_env(coordinator.store)
        return state["runtime"]

    def invoke(tool: str, params: dict[str, Any], operation_key: str | None) -> dict[str, Any]:
        try:
            return runtime().call(tool, params, operation_key)
        except bridge.BridgeError as error:
            raise RuntimeError(json.dumps(error.to_dict(), ensure_ascii=False)) from None

    @server.tool(meta=meta)
    def bridge_status() -> dict[str, Any]:
        """Describe the Coordinator bridge session: task, revision, tools, budget, executor and epoch."""
        try:
            current = runtime()
            if current.epoch is None:
                current.attach()
            return current.capabilities()
        except bridge.BridgeError as error:
            raise RuntimeError(json.dumps(error.to_dict(), ensure_ascii=False)) from None

    @server.tool(meta=meta)
    def workspace_read_lines(
        path: str, start_line: int, end_line: int, operation_key: str | None = None,
    ) -> dict[str, Any]:
        """Read an inclusive line range (max 200 lines, 64 KiB) of a project file through the
        Coordinator ToolBroker. Returns the lines plus an authorization and completion receipt."""
        return invoke("workspace_read_lines",
                      {"path": path, "start_line": start_line, "end_line": end_line}, operation_key)

    @server.tool(meta=meta)
    def workspace_search(
        pattern: str, path: str = ".", glob: str | None = None, regex: bool = False,
        ignore_case: bool = False, max_matches: int | None = None, operation_key: str | None = None,
    ) -> dict[str, Any]:
        """Find text in project files (literal unless regex=true; glob filters file names, e.g. *.py).
        Returns path, line number and the clipped line for each match, through the ToolBroker."""
        params: dict[str, Any] = {"pattern": pattern, "path": path}
        if glob is not None:
            params["glob"] = glob
        if regex:
            params["regex"] = True
        if ignore_case:
            params["ignore_case"] = True
        if max_matches is not None:
            params["max_matches"] = max_matches
        return invoke("workspace_search", params, operation_key)

    @server.tool(meta=meta)
    def workspace_python_symbols(
        path: str, max_symbols: int | None = None, operation_key: str | None = None,
    ) -> dict[str, Any]:
        """List class/function declarations (name, kind, lines) of a project Python file without
        bodies, through the Coordinator ToolBroker, with a receipt."""
        params: dict[str, Any] = {"path": path}
        if max_symbols is not None:
            params["max_symbols"] = max_symbols
        return invoke("workspace_python_symbols", params, operation_key)

    @server.tool(meta=meta)
    def read_batch(
        steps: list[ReadStep],
        max_total_bytes: int | None = None,
        deadline_seconds: float | None = None,
        operation_key: str | None = None,
    ) -> dict[str, Any]:
        """Run 1-8 read steps in one call. Each step is authorized and receipted individually;
        the batch stops on the first refusal, deadline or aggregate byte budget and never
        retries completed steps."""
        params: dict[str, Any] = {"steps": [dict(step) for step in steps]}
        if max_total_bytes is not None:
            params["max_total_bytes"] = max_total_bytes
        if deadline_seconds is not None:
            params["deadline_seconds"] = deadline_seconds
        return invoke("read_batch", params, operation_key)


def main() -> None:
    try:
        create_server().run()
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(2) from exc


if __name__ == "__main__":
    main()
