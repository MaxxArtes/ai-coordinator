"""Mediator daemon: owns the Gateway; hooks talk to it over a private Unix socket.

Protocol: one JSON object per connection, one JSON reply.
  {"op":"pre","tool":"Read","input":{...},"hook_id":...} -> {"decision":"allow"|"deny","reason","correlation"}
  {"op":"post","correlation":...,"tool":...,"sha256":...,"bytes":N} -> {"ok":true}
  {"op":"stats"} -> receipt summary
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import socketserver
import stat

from eff002.core import Gateway, Unavailable, digest
from ai_coordinator.tool_broker import ToolBrokerError


def native_params(tool, tin):
    if tool == "Read":
        return {"kind": "Read", "path": tin.get("file_path")}
    if tool in ("Grep", "Glob"):
        return {"kind": tool, "path": tin.get("path"), "pattern": str(tin.get("pattern", ""))[:200]}
    if tool == "Bash":
        return {"kind": "Bash", "command": str(tin.get("command", ""))[:2000]}
    if tool in ("Edit", "Write"):
        return {"kind": tool, "path": tin.get("file_path")}
    return None


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        gw: Gateway = self.server.gateway
        try:
            msg = json.loads(self.rfile.readline(1 << 20))
            reply = self.dispatch(gw, msg)
        except Exception as exc:  # never leak a half-open decision
            reply = {"decision": "deny", "reason": f"mediator_error:{type(exc).__name__}"}
        self.wfile.write((json.dumps(reply) + "\n").encode())

    def dispatch(self, gw, msg):
        op = msg.get("op")
        if op == "pre":
            params = native_params(msg.get("tool"), msg.get("input") or {})
            if params is None:
                gw.log("unmediated", tool=msg.get("tool"))
                return {"decision": "pass", "reason": "not an eligible native tool"}
            try:
                res = gw.execute("native_access", params)
            except (Unavailable, ToolBrokerError, ValueError, OSError) as err:
                gw.log("pre_deny", tool=msg.get("tool"), reason=str(err)[:200])
                return {"decision": "deny", "reason": f"Coordinator policy: {err}"}
            gw.log("pre_allow", tool=msg.get("tool"), correlation=res["correlation_id"],
                   input_sha256=digest(msg.get("input")))
            return {"decision": "allow", "correlation": res["correlation_id"]}
        if op == "post":
            gw.log("post", tool=msg.get("tool"), correlation=msg.get("correlation"),
                   output_sha256=msg.get("sha256"), bytes=msg.get("bytes"),
                   input_sha256=msg.get("input_sha256"))
            return {"ok": True}
        if op == "stats":
            return {"receipts": gw.receipts()}
        return {"decision": "deny", "reason": "unknown op"}


class Server(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workspace", type=Path, required=True)
    ap.add_argument("--state", type=Path, required=True)
    ap.add_argument("--socket", type=Path, required=True)
    a = ap.parse_args()
    gw = Gateway(a.state, a.workspace)
    if a.socket.exists():
        a.socket.unlink()
    old = os.umask(0o177)
    srv = Server(str(a.socket), Handler)
    os.umask(old)
    os.chmod(a.socket, stat.S_IRUSR | stat.S_IWUSR)
    srv.gateway = gw
    (a.state / "daemon.ready").write_text(json.dumps({"pid": os.getpid(), "task": gw.task_id}))
    try:
        srv.serve_forever()
    finally:
        gw.close()


if __name__ == "__main__":
    main()
