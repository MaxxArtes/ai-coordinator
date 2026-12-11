"""MCP adapter for efficiency-002 (mcp>=2). Every call goes through the ToolBroker.

Env:
  COORD_FORMAT=compact|json   result encoding (compact = line-oriented text)
  COORD_TOOL_ALWAYS_LOAD=1     set _meta["anthropic/alwaysLoad"]=true on each tool
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from mcp.server import MCPServer

from eff002.core import Gateway

FMT = os.environ.get("COORD_FORMAT", "compact")
META = {"anthropic/alwaysLoad": True} if os.environ.get("COORD_TOOL_ALWAYS_LOAD") == "1" else None


def enc(obj):
    return json.dumps(obj, ensure_ascii=False) if FMT == "json" else obj


def build(gw: Gateway) -> MCPServer:
    srv = MCPServer("coord", instructions=(
        "Coordinator workspace tools. Every call is authorized and receipted by the "
        "ToolBroker. Prefer `outline` before `read`; batch reads with `read`."))

    @srv.tool(meta=META)
    def search(pattern: str, glob: str = "**/*.py") -> str:
        """Regex search in the workspace. Returns `path:line: text` per hit (max 50)."""
        r = gw.execute("workspace_search", {"pattern": pattern, "glob": glob})["result"]
        if FMT == "json":
            return enc(r)
        lines = [f"{p}:{n}: {t}" for p, n, t in r["hits"]]
        return "\n".join(lines) + (f"\n[truncated; {r['files_scanned']} files]" if r["truncated"] else "") or "no hits"

    @srv.tool(meta=META)
    def outline(paths: list[str]) -> str:
        """Declarations (classes/functions/signatures, with line numbers) of up to 8 Python files, no bodies."""
        out = []
        for p in paths[:8]:
            r = gw.execute("workspace_python_symbols", {"path": p})["result"]
            if FMT == "json":
                out.append(r)
                continue
            out.append(f"# {p}")
            for s in r["symbols"]:
                sig = f"({', '.join(s['parameters'])})" if "parameters" in s else ""
                out.append(f"{s['start_line']}-{s['end_line']} {s['kind']} {s['name']}{sig}")
        return enc(out) if FMT == "json" else "\n".join(out)

    @srv.tool(meta=META)
    def read(ranges: list[dict]) -> str:
        """Read 1-8 line ranges in ONE call: [{"path": "a.py", "start_line": 1, "end_line": 80}]. Each range <=200 lines."""
        steps = [{"tool": "workspace_read_lines", "parameters": {
            "path": r["path"], "start_line": int(r.get("start_line", 1)),
            "end_line": int(r.get("end_line", int(r.get("start_line", 1)) + 199))}} for r in ranges]
        res = gw.execute("read_batch", {"steps": steps})
        if FMT == "json":
            return enc(res)
        out = []
        for step in res["completed"]:
            r = step["result"]
            out.append(f"# {r['path']}:{r['start_line']}")
            out.extend(f"{r['start_line'] + i}\t{l}" for i, l in enumerate(r["lines"]))
        if res["status"] != "success":
            out.append(f"[failed at step {res['failed_index']}: {res['error']}]")
        return "\n".join(out)

    return srv


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workspace", type=Path, required=True)
    ap.add_argument("--state", type=Path, required=True)
    a = ap.parse_args()
    gw = Gateway(a.state, a.workspace)
    try:
        build(gw).run()
    finally:
        gw.close()


if __name__ == "__main__":
    main()
