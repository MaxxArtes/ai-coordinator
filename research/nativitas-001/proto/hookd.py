"""NATIVITAS 001 - persistent hook service prototype (Linux, research only).

One long-lived process answers PreToolUse decisions over a Unix socket, so each hook
call only pays for a tiny client instead of a full interpreter with imports, SQLite
open and Git calls. Controls stay synchronous: the answer is computed while the
client waits, from current Git state, with an atomic quota debit in SQLite.
"""
from __future__ import annotations

import json
import os
import socketserver
import sqlite3
import subprocess
import sys
import threading
import time

NATIVE_READS = {"Read", "Grep", "Glob"}
NAVIGATION = {"Grep", "Glob"}
SHELLS = {"Bash", "PowerShell"}
BRIDGE_TOOLS = {"workspace_read_lines", "workspace_python_symbols", "workspace_search", "read_batch", "bridge_status"}
DENY_REASON = ("Leituras deste projeto passam pelo AI Coordinator. Use as ferramentas MCP "
               "workspace_search, workspace_read_lines, workspace_python_symbols ou read_batch.")


def classify(tool: str) -> str:  # identical tables to scripts/integratio/claude_tool_observer.py
    if tool.startswith("mcp__") and tool.rsplit("__", 1)[-1] in BRIDGE_TOOLS:
        return "bridge"
    if tool in NATIVE_READS:
        return "native_read"
    if tool in SHELLS:
        return "shell"
    return "other"


def decide(tool: str, mode: str) -> str:
    denied = {"mediated": NATIVE_READS, "mediated_search": NAVIGATION}.get(mode, set())
    return "deny" if tool in denied else "observe"


class GitState:
    """Synchronous Git snapshot. strategy: sync (run git now) | index_cache | stat_cache."""

    def __init__(self, repo: str, strategy: str):
        self.repo, self.strategy = repo, strategy
        self.cache_key = None
        self.cache_val = None
        self.git_spawns = 0
        self.lock = threading.Lock()

    def _git(self, *args) -> str:
        self.git_spawns += 1
        return subprocess.run(["git", "-C", self.repo, *args], capture_output=True, text=True,
                              timeout=10, check=True).stdout

    def _fresh(self):
        head = self._git("rev-parse", "HEAD").strip()
        dirty = bool(self._git("status", "--porcelain", "--untracked-files=normal").strip())
        return head, dirty

    def _stat_key(self):
        sig = []
        for root, dirs, files in os.walk(self.repo):
            if ".git" in dirs:
                dirs.remove(".git")
            for name in files:
                st = os.stat(os.path.join(root, name))
                sig.append((root, name, st.st_mtime_ns, st.st_size))
        g = os.path.join(self.repo, ".git")
        for name in ("HEAD", "index"):
            p = os.path.join(g, name)
            if os.path.exists(p):
                st = os.stat(p); sig.append((name, st.st_mtime_ns, st.st_size))
        with open(os.path.join(g, "HEAD")) as f:
            ref = f.read().strip()
        if ref.startswith("ref: "):
            rp = os.path.join(g, ref[5:])
            sig.append(("ref", open(rp).read() if os.path.exists(rp) else ""))
        return hash(tuple(sorted(sig)))

    def snapshot(self):
        with self.lock:
            if self.strategy == "sync":
                return self._fresh()
            if self.strategy == "index_cache":
                g = os.path.join(self.repo, ".git")
                key = tuple(os.stat(os.path.join(g, n)).st_mtime_ns for n in ("HEAD", "index"))
            else:
                key = self._stat_key()
            if key != self.cache_key:
                self.cache_key, self.cache_val = key, self._fresh()
            return self.cache_val


class Quota:
    def __init__(self, path: str, limit: int):
        self.db = sqlite3.connect(path, timeout=10, isolation_level=None, check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("CREATE TABLE IF NOT EXISTS quota(k TEXT PRIMARY KEY, used INTEGER, lim INTEGER)")
        self.db.execute("INSERT OR IGNORE INTO quota VALUES('hook', 0, ?)", (limit,))
        self.lock = threading.Lock()

    def debit(self) -> bool:
        with self.lock:
            self.db.execute("BEGIN IMMEDIATE")
            cur = self.db.execute("UPDATE quota SET used=used+1 WHERE k='hook' AND used<lim RETURNING used")
            ok = cur.fetchone() is not None
            self.db.execute("COMMIT")
            return ok


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        srv = self.server
        try:
            first = self.rfile.readline().decode("utf-8")
            raw = not first.startswith("{")
            if raw:  # protocol for the C client: "<mode>\n" + payload until EOF; reply "OK\n<stdout>" or "ERR\n"
                req = {"mode": first.strip(), "payload": json.loads(self.rfile.read().decode("utf-8"))}
            else:
                req = json.loads(first)
            if req.get("stats"):
                rss = [l for l in open("/proc/self/status") if l.startswith("VmRSS")][0].split()[1]
                self.wfile.write((json.dumps({"served": srv.served, "git_spawns": srv.git.git_spawns if srv.git else 0,
                                              "rss_kb": int(rss), "threads": threading.active_count()}) + "\n").encode())
                return
            payload = req["payload"]
            tool = str(payload.get("tool_name", ""))
            mode = req.get("mode", "cooperative")
            decision = decide(tool, mode)
            git = srv.git.snapshot() if srv.git else None
            if decision == "observe" and srv.quota is not None and not srv.quota.debit():
                decision = "deny_quota"
            record = {"ts": time.time(), "mode": mode, "tool": tool, "category": classify(tool),
                      "decision": decision, "epoch": srv.epoch, "git": git}
            srv.log.write(json.dumps(record) + "\n"); srv.log.flush()
            out = {"decision": decision, "epoch": srv.epoch, "git": git}
            if decision.startswith("deny"):
                reason = DENY_REASON if decision == "deny" else "Cota de chamadas esgotada."
                out["hook"] = {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                                      "permissionDecision": "deny",
                                                      "permissionDecisionReason": reason}}
            srv.served += 1
            if raw:
                self.wfile.write(b"OK\n" + (json.dumps(out["hook"]).encode() + b"\n" if "hook" in out else b""))
            else:
                self.wfile.write((json.dumps(out) + "\n").encode())
        except Exception as e:  # tell the client to fail closed
            self.wfile.write(b"ERR\n" if locals().get("raw") else (json.dumps({"error": type(e).__name__}) + "\n").encode())


class Server(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--sock", required=True); ap.add_argument("--log", required=True)
    ap.add_argument("--repo"); ap.add_argument("--git", default="none", choices=["none", "sync", "index_cache", "stat_cache"])
    ap.add_argument("--quota-db"); ap.add_argument("--quota", type=int, default=0)
    ap.add_argument("--epoch-file")
    a = ap.parse_args()
    if os.path.exists(a.sock):
        os.unlink(a.sock)
    epoch = 1
    if a.epoch_file:
        epoch = (int(open(a.epoch_file).read()) + 1) if os.path.exists(a.epoch_file) else 1
        open(a.epoch_file, "w").write(str(epoch))
    old = os.umask(0o077)  # socket only for this user
    srv = Server(a.sock, Handler)
    os.umask(old)
    srv.epoch, srv.served = epoch, 0
    srv.log = open(a.log, "a", encoding="utf-8")
    srv.git = GitState(a.repo, a.git) if a.git != "none" else None
    srv.quota = Quota(a.quota_db, a.quota) if a.quota_db else None
    print("ready", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
