#!/usr/bin/env python3
"""Record one measured resource sample of a command. Windows only, DB-free.

Usage:
  python -I scripts/fingerprint_sample.py --out FILE.jsonl --activity-class X --tool Y
      [--stage Z] [--version V] [--child-output inherit|devnull] [--timeout-s N]
      -- COMMAND [ARG...]

The command starts suspended inside a PRIVATE Job Object whose only setting is
KILL_ON_JOB_CLOSE (no CPU, memory or process limits), is assigned to it and
resumed. After the root process exits, the Job accounting and the root process
lifetime are read BEFORE the Job handle is closed (closing it kills anything
the command left running). One JSON line is appended to FILE.jsonl.

Consultative telemetry only: the record never feeds admission, routing or
limits, and the script never opens a database.

Imports: the standard library plus src/ai_coordinator/process.py. That file is
loaded by path under a private module name instead of "import
ai_coordinator.process", because importing the package runs
ai_coordinator/__init__.py, which imports the api and storage modules (and
through them the coordination store). process.py needs only the standard
library at module level; its few package-relative imports live inside
ProcessSupervisor, which this script never calls, and would raise ImportError
here rather than load the package.

Privacy: the record keeps the basename of argv[0] and the argument count, never
the arguments (they can hold secrets), never environment variables and never
the working directory path. Nothing about the environment is printed.

Exit status: the command's exit code (a Windows code above 2**31-1 is passed
on as its signed 32-bit value); 124 when --timeout-s expired and the Job was
terminated (when the root's exit is still not seen 30 s after that, the record
keeps exit_code and duration_s as None, provenance "unknown"); 2 for a usage
error (including a --timeout-s that is not a finite number in
(0, 4294967] seconds, the range of a Windows wait); 69 on a non-Windows OS; 70
when process.py could not be loaded, the private Job could not be set up or
the command could not start (nothing is recorded); 74 when the record could
not be written. No error path prints the command's arguments.
"""
from __future__ import annotations

import argparse
import ctypes
import datetime as dt
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from typing import Any, Optional, Sequence

SCHEMA_VERSION = "fingerprint_sample/1"
REPO_ROOT = Path(__file__).resolve().parents[1]
PROCESS_SOURCE = REPO_ROOT / "src" / "ai_coordinator" / "process.py"
PRIVATE_PROCESS_MODULE = "_fingerprint_sample_process"

CREATE_SUSPENDED = 0x00000004
EXIT_TIMEOUT = 124
EXIT_USAGE = 2
EXIT_UNSUPPORTED_OS = 69
EXIT_SETUP_FAILED = 70
EXIT_WRITE_FAILED = 74
# Windows waits take a 32-bit millisecond count and 0xFFFFFFFF means INFINITE;
# subprocess passes int(timeout * 1000) through, so a larger value would wrap.
MAX_TIMEOUT_S = 4_294_967.0
FALLBACK_WAIT_S = 30.0  # wait for the root after TerminateJobObject / TerminateProcess

JOB_SOURCE = "QueryInformationJobObject"
UNITS = {
    "cpu_user_s": "s",
    "cpu_kernel_s": "s",
    "duration_s": "s",
    "child_lifetime_s": "s",
    "peak_job_memory_bytes": "bytes",
    "peak_process_memory_bytes": "bytes",
    "total_processes": "count",
    "active_processes_at_read": "count",
    "read_bytes": "bytes",
    "write_bytes": "bytes",
    "read_ops": "count",
    "write_ops": "count",
    "arg_count": "count of arguments after argv[0]",
    "ram_gib": "GiB (2**30 bytes), rounded to the nearest integer",
}
SOURCES = {
    "cpu_user_s": f"{JOB_SOURCE}(JobObjectBasicAndIoAccountingInformation): Job lifetime total",
    "cpu_kernel_s": f"{JOB_SOURCE}(JobObjectBasicAndIoAccountingInformation): Job lifetime total",
    "total_processes": f"{JOB_SOURCE}(JobObjectBasicAndIoAccountingInformation): processes ever in the Job",
    "active_processes_at_read": f"{JOB_SOURCE}(JobObjectBasicAndIoAccountingInformation): still running when read",
    "read_bytes": f"{JOB_SOURCE}(JobObjectBasicAndIoAccountingInformation): all read I/O (files, pipes, devices)",
    "write_bytes": f"{JOB_SOURCE}(JobObjectBasicAndIoAccountingInformation): all write I/O (files, pipes, devices)",
    "read_ops": f"{JOB_SOURCE}(JobObjectBasicAndIoAccountingInformation)",
    "write_ops": f"{JOB_SOURCE}(JobObjectBasicAndIoAccountingInformation)",
    "peak_job_memory_bytes": f"{JOB_SOURCE}(JobObjectExtendedLimitInformation): peak committed memory of the Job",
    "peak_process_memory_bytes": f"{JOB_SOURCE}(JobObjectExtendedLimitInformation): peak committed memory of one process",
    "duration_s": "time.perf_counter: resume of the root process -> its exit seen by wait()",
    "child_lifetime_s": "GetProcessTimes: root process creation -> exit, including the suspended start",
    "host_key": "winreg ProcessorNameString | os.cpu_count | GlobalMemoryStatusEx | sys.getwindowsversion",
    "git_sha": "git rev-parse HEAD in the working directory, run after the measurement",
    "observed_at": "local clock with UTC offset when the record was built (after the Job was read)",
}
JOB_FIELDS = (
    ("cpu_user_s", "cpu_user_s"),
    ("cpu_kernel_s", "cpu_kernel_s"),
    ("total_processes", "total_processes"),
    ("active_processes_at_read", "active_processes"),
    ("read_bytes", "read_bytes"),
    ("write_bytes", "write_bytes"),
    ("read_ops", "read_ops"),
    ("write_ops", "write_ops"),
    ("peak_job_memory_bytes", "peak_job_memory_bytes"),
    ("peak_process_memory_bytes", "peak_process_memory_bytes"),
)
_SHA_RE = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")


class RecorderError(Exception):
    """The private Job could not be set up or the command could not start."""


def _is_windows() -> bool:
    return os.name == "nt"


def _now_iso() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="milliseconds")


# ---------------------------------------------------------------------------
# Loading process.py without the package
# ---------------------------------------------------------------------------

def load_process_module(path: Path = PROCESS_SOURCE) -> Any:
    """Load src/ai_coordinator/process.py by path, without ai_coordinator/__init__.py.

    Any failure (missing file, syntax error, a package import that cannot
    resolve here) becomes RecorderError, so the CLI exits with the setup code
    70 instead of a traceback that looks like a measured exit 1.
    """
    loaded = sys.modules.get(PRIVATE_PROCESS_MODULE)
    if loaded is not None:
        return loaded
    try:
        spec = importlib.util.spec_from_file_location(PRIVATE_PROCESS_MODULE, path)
        if spec is None or spec.loader is None:
            raise RecorderError(f"cannot load {path.name}")
        module = importlib.util.module_from_spec(spec)
        # dataclasses resolves a class's module through sys.modules while executing it.
        sys.modules[PRIVATE_PROCESS_MODULE] = module
        previous = sys.dont_write_bytecode
        sys.dont_write_bytecode = True  # leave no __pycache__ in the source tree
        try:
            spec.loader.exec_module(module)
        except BaseException:
            sys.modules.pop(PRIVATE_PROCESS_MODULE, None)
            raise
        finally:
            sys.dont_write_bytecode = previous
    except RecorderError:
        raise
    except Exception as exc:
        raise RecorderError(f"cannot load {path.name} ({type(exc).__name__})") from None
    return module


# ---------------------------------------------------------------------------
# Host identity (no hostname, no user name)
# ---------------------------------------------------------------------------

def _cpu_model() -> Optional[str]:
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
            value, _ = winreg.QueryValueEx(key, "ProcessorNameString")
    except OSError:
        return None
    text = " ".join(str(value).split())
    return text or None


def _ram_total_bytes() -> Optional[int]:
    class MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong),
            ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong),
            ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong),
            ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong),
            ("ullAvailVirtual", ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    try:
        status = MEMORYSTATUSEX()
        status.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.GlobalMemoryStatusEx.argtypes = [ctypes.POINTER(MEMORYSTATUSEX)]
        k32.GlobalMemoryStatusEx.restype = ctypes.c_int
        if not k32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return None
        return int(status.ullTotalPhys) or None
    except (OSError, AttributeError):
        return None


def _os_build() -> Optional[str]:
    try:
        version = sys.getwindowsversion()
    except AttributeError:
        return None
    major, minor, build = getattr(version, "platform_version", None) or (version.major, version.minor, version.build)
    return f"{major}.{minor}.{build}"


def host_identity() -> dict[str, Any]:
    """Host components and host_key; host_key is None when any component is unknown."""
    cpu = _cpu_model()
    cores = os.cpu_count()
    ram_bytes = _ram_total_bytes()
    ram_gib = round(ram_bytes / 2**30) if ram_bytes else None
    build = _os_build()
    known = cpu is not None and cores is not None and ram_gib is not None and build is not None
    return {
        "host_key": f"{cpu}|{cores}c|{ram_gib}GiB|win-{build}" if known else None,
        "cpu_model": cpu,
        "logical_cores": cores,
        "ram_gib": ram_gib,
        "os_build": build,
    }


def git_head_sha(cwd: str) -> Optional[str]:
    """HEAD commit of the repository at cwd, or None (no git, not a repository, error)."""
    try:
        done = subprocess.run(
            ["git", "-C", cwd, "rev-parse", "HEAD"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    sha = done.stdout.strip() if done.returncode == 0 else ""
    return sha if _SHA_RE.match(sha) else None


# ---------------------------------------------------------------------------
# Measured run in a private Job
# ---------------------------------------------------------------------------

def _wait_quietly(popen: subprocess.Popen, timeout_s: float) -> Optional[int]:
    """popen.wait(timeout_s), or None when the process has not exited by then.

    TimeoutExpired is swallowed here because its text is
    "Command '<the full argv>' timed out ...": letting it escape would print
    the command's arguments in a traceback.
    """
    try:
        return popen.wait(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        return None


def run_in_private_job(
    proc_mod: Any,
    command: Sequence[str],
    *,
    timeout_s: Optional[float],
    child_output: str,
) -> dict[str, Any]:
    """Run command in a private kill-on-close Job; read accounting before closing it."""
    controller = proc_mod.WindowsProcessController
    job = controller.create_job_object(kill_on_close=True, resource_limits=None)
    if not job:
        raise RecorderError("could not create the private Job Object")
    try:
        stream = subprocess.DEVNULL if child_output == "devnull" else None
        try:
            popen = subprocess.Popen(
                list(command),
                stdin=subprocess.DEVNULL,
                stdout=stream,
                stderr=stream,
                creationflags=CREATE_SUSPENDED,
            )
        except OSError as exc:
            # The exception text can carry the command; only its class and code are reported.
            raise RecorderError(
                f"could not start the command ({type(exc).__name__}, winerror={getattr(exc, 'winerror', None)})"
            ) from None
        handle = int(popen._handle)
        if not controller.assign_to_job(job, popen.pid, proc_handle=handle):
            # Not in the Job, so closing the Job would not reach it: kill the suspended root.
            proc_mod.kernel32.TerminateProcess(handle, 1)
            if _wait_quietly(popen, FALLBACK_WAIT_S) is None:
                raise RecorderError(
                    "could not assign the command to the private Job Object, and the suspended "
                    f"command had not exited {FALLBACK_WAIT_S:g} s after TerminateProcess"
                )
            raise RecorderError("could not assign the command to the private Job Object")
        resumed_at = time.perf_counter()
        if not controller.resume_process(handle):
            controller.terminate_job(job, 1)
            if _wait_quietly(popen, FALLBACK_WAIT_S) is None:
                raise RecorderError(
                    "could not resume the command after assigning it to the Job, and it had not "
                    f"exited {FALLBACK_WAIT_S:g} s after TerminateJobObject (closing the Job kills it)"
                )
            raise RecorderError("could not resume the command after assigning it to the Job")
        timed_out = False
        exit_code = _wait_quietly(popen, timeout_s)
        if exit_code is None:
            timed_out = True
            controller.terminate_job(job, 1)
            # None again = the root's exit was not seen: exit code and duration stay unknown.
            exit_code = _wait_quietly(popen, FALLBACK_WAIT_S)
        exited_at = time.perf_counter()
        accounting = proc_mod.query_job_accounting(job)
        lifetime = proc_mod.query_process_lifetime(handle)
    finally:
        controller.close_handle(job)  # KILL_ON_JOB_CLOSE: nothing the command left running survives
    measured: dict[str, Any] = {name: None for name, _ in JOB_FIELDS}
    if accounting:
        for name, source_name in JOB_FIELDS:
            measured[name] = accounting.get(source_name)
    measured["duration_s"] = round(exited_at - resumed_at, 6) if exit_code is not None else None
    measured["child_lifetime_s"] = lifetime.get("lifetime_s") if lifetime else None
    return {"exit_code": exit_code, "timed_out": timed_out, "measured": measured}


def build_record(
    *,
    activity_class: str,
    tool: str,
    stage: Optional[str],
    version: Optional[str],
    command: Sequence[str],
    run: dict[str, Any],
    host: dict[str, Any],
    git_sha: Optional[str],
    started_at: str,
    child_output: str,
) -> dict[str, Any]:
    measured = run["measured"]
    if version:
        version_value, version_source = version, "argument"
    elif git_sha:
        version_value, version_source = git_sha, "git_sha_of_cwd"
    else:
        version_value, version_source = None, "unknown"
    perf_clock = time.get_clock_info("perf_counter")
    record: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "activity_class": activity_class,
        "tool": tool,
        "stage": stage,
        "host_key": host["host_key"],
        "host": {k: v for k, v in host.items() if k != "host_key"},
        "version": version_value,
        "version_source": version_source,
        "git_sha": git_sha,
        "command": {"argv0": os.path.basename(command[0]), "arg_count": len(command) - 1},
        "exit_code": run["exit_code"],
        "timed_out": run["timed_out"],
    }
    record.update(measured)
    record["provenance"] = {name: ("measured" if value is not None else "unknown") for name, value in measured.items()}
    record["provenance"]["exit_code"] = "measured" if run["exit_code"] is not None else "unknown"
    record["units"] = dict(UNITS)
    record["sources"] = dict(SOURCES)
    record["started_at"] = started_at
    record["observed_at"] = _now_iso()
    record["recorder"] = {
        "script": "scripts/fingerprint_sample.py",
        "python": sys.version.split()[0],
        "job": "private Job Object, KILL_ON_JOB_CLOSE only, no limits",
        "stdin": "devnull",
        "child_output": child_output,
        "perf_counter": {"implementation": perf_clock.implementation, "resolution_s": perf_clock.resolution},
    }
    return record


def append_record(path: Path, record: dict[str, Any]) -> None:
    line = json.dumps(record, sort_keys=True, ensure_ascii=False, allow_nan=False)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8", newline="\n") as handle:
        handle.write(line + "\n")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fingerprint_sample.py",
        description="Record one measured resource sample of a command (Windows, DB-free).",
        epilog="Everything after -- is the command to measure.",
    )
    parser.add_argument("--out", required=True, type=Path, help="JSONL file to append the record to")
    parser.add_argument("--activity-class", required=True)
    parser.add_argument("--tool", required=True)
    parser.add_argument("--stage", default=None)
    parser.add_argument("--version", default=None, help="tool version; defaults to the git SHA of the cwd")
    parser.add_argument("--child-output", choices=("inherit", "devnull"), default="inherit")
    parser.add_argument("--timeout-s", type=float, default=600.0)
    return parser


def _exit_status(code: Optional[int]) -> int:
    if code is None:
        return EXIT_SETUP_FAILED
    if code > 0x7FFFFFFF:  # Windows exit codes are unsigned 32-bit values
        return code - 0x100000000
    return code


def main(argv: Optional[Sequence[str]] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = _parser()
    if "--" not in argv:
        parser.print_usage(sys.stderr)
        print("fingerprint_sample: put the command after --", file=sys.stderr)
        return EXIT_USAGE
    split = argv.index("--")
    command = argv[split + 1:]
    try:
        args = parser.parse_args(argv[:split])
    except SystemExit as exc:
        return EXIT_USAGE if exc.code else 0
    if not command:
        print("fingerprint_sample: no command after --", file=sys.stderr)
        return EXIT_USAGE
    # argparse's float() accepts "inf", "nan" and "1e400"; check before anything starts.
    if args.timeout_s is not None and not (math.isfinite(args.timeout_s) and 0 < args.timeout_s <= MAX_TIMEOUT_S):
        print(
            f"fingerprint_sample: --timeout-s must be a finite number of seconds in (0, {MAX_TIMEOUT_S:.0f}]",
            file=sys.stderr,
        )
        return EXIT_USAGE
    if not _is_windows():
        print(
            "fingerprint_sample: Windows only (it measures through Job Objects); nothing was run or recorded.",
            file=sys.stderr,
        )
        return EXIT_UNSUPPORTED_OS

    try:
        proc_mod = load_process_module()
        host = host_identity()
        started_at = _now_iso()
        run = run_in_private_job(proc_mod, command, timeout_s=args.timeout_s, child_output=args.child_output)
    except RecorderError as exc:
        print(f"fingerprint_sample: {exc}; nothing was recorded.", file=sys.stderr)
        return EXIT_SETUP_FAILED
    git_sha = git_head_sha(os.getcwd())
    record = build_record(
        activity_class=args.activity_class,
        tool=args.tool,
        stage=args.stage,
        version=args.version,
        command=command,
        run=run,
        host=host,
        git_sha=git_sha,
        started_at=started_at,
        child_output=args.child_output,
    )
    try:
        append_record(args.out, record)
    except (OSError, ValueError) as exc:
        print(f"fingerprint_sample: could not write the record ({type(exc).__name__}).", file=sys.stderr)
        return EXIT_WRITE_FAILED
    cpu_user, cpu_kernel = record["cpu_user_s"], record["cpu_kernel_s"]
    cpu_s = round(cpu_user + cpu_kernel, 7) if cpu_user is not None and cpu_kernel is not None else None
    print(
        f"fingerprint_sample: {args.activity_class}/{args.tool} exit={record['exit_code']} "
        f"timed_out={record['timed_out']} duration_s={record['duration_s']} cpu_s={cpu_s} "
        f"peak_job_memory_bytes={record['peak_job_memory_bytes']} total_processes={record['total_processes']}",
        file=sys.stderr,
    )
    if run["timed_out"]:
        return EXIT_TIMEOUT
    return _exit_status(run["exit_code"])


if __name__ == "__main__":
    sys.exit(main())
