"""M18/M19 - static reuse (Desktop -> Web) and portability scan of a product tree.

Usage: python3 -m experiments.surface_lab <product-root>   (writes JSON to stdout)
Read-only: parses files, executes nothing from the product.
"""
import ast
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

POSIX_MODULES = {"fcntl", "pty", "termios", "tty", "resource", "pwd", "grp", "posix"}
WINDOWS_MODULES = {"msvcrt", "winreg", "_winapi", "winpty", "pywinpty"}
POSIX_CALLS = {"fork", "forkpty", "getuid", "geteuid", "getpgid", "setsid", "killpg", "setpgrp", "openpty", "sysconf"}
PLATFORM_GUARD = re.compile(r"sys\.platform|os\.name|platform\.system|IS_WINDOWS|_WINDOWS|win32", re.I)


def desktop_scan(root):
    src = root / "desktop" / "src"
    files = sorted(p for p in src.rglob("*") if p.suffix in (".ts", ".tsx") and "node_modules" not in p.parts)
    prod = [p for p in files if not re.search(r"\.test\.|__tests__|\.spec\.", p.name)]
    tauri_files, commands, events, node_imports = [], Counter(), Counter(), []
    for p in prod:
        text = p.read_text(errors="replace")
        rel = str(p.relative_to(root))
        if "@tauri-apps" in text:
            tauri_files.append({"file": rel, "imports": sorted(set(re.findall(r"@tauri-apps/[\w\-/]+", text)))})
        for m in re.finditer(r"(?:invoke|callTauri|call)\s*(?:<[^>]*>)?\(\s*[\"']([a-z][a-z0-9_]+)[\"']", text):
            commands[m.group(1)] += 1
        for m in re.finditer(r"listen\s*(?:<[^>]*>)?\(\s*[\"'`]([\w:\-.]+)", text):
            events[m.group(1)] += 1
        for m in re.finditer(r"from\s+[\"'](node:[\w/]+|fs|path|child_process|os)[\"']", text):
            node_imports.append({"file": rel, "module": m.group(1)})
    lines = {str(p.relative_to(root)): sum(1 for _ in p.open(errors="replace")) for p in prod}
    tauri_set = {t["file"] for t in tauri_files}
    portable = [f for f in lines if f not in tauri_set]
    return {
        "production_files": len(prod),
        "test_files": len(files) - len(prod),
        "production_lines": sum(lines.values()),
        "files_importing_tauri": tauri_files,
        "portable_files": len(portable),
        "portable_lines": sum(lines[f] for f in portable),
        "portable_line_share": round(sum(lines[f] for f in portable) / max(1, sum(lines.values())), 3),
        "host_commands": dict(sorted(commands.items())),
        "host_events": dict(sorted(events.items())),
        "node_only_imports": node_imports,
    }


def python_files(root):
    for base in (root / "src", root / "desktop"):
        for p in sorted(base.rglob("*.py")):
            if "node_modules" in p.parts or "__pycache__" in p.parts or "tests" in p.parts:
                continue
            yield p


def guarded(lines, lineno, window=12):
    lo = max(0, lineno - window)
    return bool(PLATFORM_GUARD.search("\n".join(lines[lo:lineno + 2])))


def portability_scan(root):
    findings = defaultdict(list)
    per_file = Counter()
    for p in python_files(root):
        text = p.read_text(errors="replace")
        lines = text.splitlines()
        rel = str(p.relative_to(root))
        try:
            tree = ast.parse(text)
        except SyntaxError:
            findings["unparsable"].append(rel)
            continue
        for node in ast.walk(tree):
            kind = None
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                names = [a.name.split(".")[0] for a in node.names] if isinstance(node, ast.Import) else [(node.module or "").split(".")[0]]
                for n in names:
                    if n in POSIX_MODULES:
                        kind = f"posix_module:{n}"
                    elif n in WINDOWS_MODULES:
                        kind = f"windows_module:{n}"
            elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
                if node.value.id == "os" and node.attr in POSIX_CALLS:
                    kind = f"posix_call:os.{node.attr}"
                elif node.value.id == "signal" and node.attr in {"SIGKILL", "SIGHUP", "SIGQUIT", "SIGUSR1", "SIGCHLD", "SIGTSTP", "SIGCONT"}:
                    kind = f"posix_signal:{node.attr}"
                elif node.value.id == "os" and node.attr in {"symlink", "chmod", "chown", "link"}:
                    kind = f"fs_semantics:os.{node.attr}"
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                v = node.value
                if v.startswith("/tmp") or v.startswith("/usr/") or v.startswith("/bin/") or v == "/dev/null":
                    kind = "hardcoded_posix_path"
                elif v in ("python3", "bash", "sh", "/bin/sh"):
                    kind = f"posix_executable_literal:{v}"
            elif isinstance(node, ast.keyword) and node.arg == "shell" and isinstance(node.value, ast.Constant) and node.value.value is True:
                kind = "subprocess_shell_true"
            if kind:
                ln = getattr(node, "lineno", 0)
                findings[kind].append({"file": rel, "line": ln, "guarded": guarded(lines, ln)})
                per_file[rel] += 1
    summary = {k: {"count": len(v), "unguarded": sum(1 for x in v if not x["guarded"])} for k, v in sorted(findings.items())}
    return {"summary": summary, "files_with_findings": dict(per_file.most_common()), "findings": findings}




IMPORT_PROBE = r"""
import importlib, json, pkgutil, sys
BLOCK = set(sys.argv[2].split(",")) if sys.argv[2] else set()
class Block:
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in BLOCK:
            raise ImportError("blocked for portability probe: " + name)
sys.meta_path.insert(0, Block())
if len(sys.argv) > 3 and sys.argv[3] == "nt":
    import os, types
    for pre in ("shutil", "tempfile", "subprocess", "pathlib", "ctypes", "ctypes.util", "threading", "sqlite3",
                "signal", "socket", "selectors", "asyncio", "uuid", "platform", "logging", "hashlib", "http.client",
                "urllib.request", "email.utils", "getpass", "glob", "fnmatch", "zipfile", "tarfile", "multiprocessing",
                "concurrent.futures", "base64", "secrets", "dataclasses", "enum", "typing", "json", "re", "contextlib"):
        importlib.import_module(pre)
    for stub in ("msvcrt", "winreg", "_winapi"):
        sys.modules[stub] = types.ModuleType(stub)
    os.name = "nt"
sys.path.insert(0, sys.argv[1])
import ai_coordinator
res = {}
for m in sorted(x.name for x in pkgutil.walk_packages(ai_coordinator.__path__, "ai_coordinator.")):
    try:
        importlib.import_module(m); res[m] = "ok"
    except BaseException as e:
        res[m] = type(e).__name__ + ": " + str(e)[:120]
print(json.dumps(res))
"""


def import_probe(root, python="python3.13"):
    import subprocess
    out = {}
    posix = "fcntl,pwd,grp,resource,termios,pty,tty"
    for label, block, osname in (("baseline", "", "posix"),
                                 ("posix_modules_blocked_only", posix, "posix"),
                                 ("simulated_nt_import_surface", posix, "nt"),
                                 ("simulated_nt_without_cryptography", posix + ",cryptography", "nt")):
        r = subprocess.run([python, "-I", "-c", IMPORT_PROBE, str(root / "src"), block, osname],
                           capture_output=True, text=True, timeout=120)
        try:
            res = json.loads(r.stdout.strip().splitlines()[-1])
        except Exception:
            out[label] = {"exit": r.returncode, "stderr": r.stderr[-400:]}
            continue
        failed = {k: v for k, v in res.items() if v != "ok"}
        out[label] = {"modules": len(res), "failed": failed}
    return out


if __name__ == "__main__":
    root = Path(sys.argv[1]).resolve()
    out = {"product": root.name, "desktop": desktop_scan(root), "portability": portability_scan(root)}
    core = [f for f in out["portability"]["files_with_findings"] if f.startswith("src/")]
    out["portability"]["core_files_with_findings"] = core
    out["portability"]["import_probe_python313"] = import_probe(root)
    json.dump(out, sys.stdout, indent=1, ensure_ascii=False)
