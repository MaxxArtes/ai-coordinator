"""Experimental MCP stdio adapter for synthetic read-only workspaces."""
import argparse
from pathlib import Path

from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel, ConfigDict, Field

from prototypes.gateway import Gateway


class LineRange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str = Field(min_length=1, max_length=512)
    start_line: int = Field(ge=1)
    end_line: int = Field(ge=1)


def build(gateway):
    server = FastMCP("coordinator-integratio-lab")

    @server.tool()
    def session_capabilities() -> dict:
        """Describe this local fixture session."""
        return gateway.capabilities()

    @server.tool()
    def workspace_read_lines(request: LineRange) -> dict:
        """Read a bounded line range via the actual ToolBroker."""
        return gateway.execute("workspace_read_lines", request.model_dump())

    @server.tool()
    def workspace_python_symbols(path: str) -> dict:
        """Return declarations from an authorized Python source file."""
        return gateway.execute("workspace_python_symbols", {"path": path})

    @server.tool()
    def read_batch(requests: list[LineRange]) -> dict:
        """Read up to eight explicit ranges, authorizing each step."""
        return gateway.execute("read_batch", {"steps": [
            {"tool": "workspace_read_lines", "parameters": r.model_dump()} for r in requests]})

    return server


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--state", type=Path, required=True)
    args = parser.parse_args()
    gateway = Gateway(args.state, args.workspace)
    try:
        build(gateway).run(transport="stdio")
    finally:
        gateway.close()


if __name__ == "__main__":
    main()
