"""Offline SDK 1.29 transport harness for a disposable Core fixture."""
from ai_coordinator.api import Coordinator
from mcp.server.fastmcp import FastMCP


server = FastMCP("modularitas-read-lab")


@server.tool()
def task_get(task_id: str) -> dict:
    """Read one existing task without reconciliation."""
    with Coordinator() as core:
        try:
            return {"task":core.resume(task_id)["task"]}
        except ValueError:
            return {"error":"TASK_UNAVAILABLE"}


@server.tool()
def capabilities() -> dict:
    """Describe only the capabilities implemented by the experiment."""
    return {"contract":1,"surface":"lab-sdk-v1","effects":False,"operations":["task_get"]}


if __name__ == "__main__":
    server.run(transport="stdio")
