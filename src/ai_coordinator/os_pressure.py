"""Consultative operating-system pressure probe (observability level L2).

CPU and RAM alone do not predict whether the OS can still create processes.
On 2026-12-01 a local homologation run hit Win32 error 1816
(ERROR_NOT_ENOUGH_QUOTA) in CreateProcessW and Git Bash fork failures while
host CPU/RAM were healthy. This probe records the OS-level dimensions that can
exhaust first: commit charge, handles, threads, processes and console hosts.

Every reading names its source; a dimension the platform cannot measure is
``None`` with source ``unavailable`` and is reported as unknown, never as zero.
Assessment is advisory only: counts without an OS-published limit are only
assessed against thresholds the caller configures explicitly.

The ``handles`` dimension is a different quantity per platform, named by
``handles_kind``:
  windows_handles  Windows: open handles to kernel objects of every type
                   (files, events, keys, sections, threads, ...), system-wide,
                   from GetPerformanceInfo.HandleCount.
  linux_open_file_descriptions
                   Linux: open file descriptions (kernel struct file objects)
                   in use, system-wide, from /proc/sys/fs/file-nr (allocated -
                   unused). Not file descriptors: descriptors sharing one
                   description (dup, fork) count once, and a description can
                   outlive every descriptor (mmap, SCM_RIGHTS in flight). Do not
                   compare it with per-process fd counts or RLIMIT_NOFILE.
The two are not comparable, so a handles_warn threshold is platform-specific.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import os
from pathlib import Path
import sys
import time
from typing import Dict, Optional

COUNT_FIELDS = ("handles", "threads", "processes", "console_hosts")
_CONSOLE_HOST_IMAGES = frozenset({"conhost.exe", "openconsole.exe"})
# OsPressureSnapshot.handles_kind values (see the module docstring).
HANDLES_KIND_WINDOWS = "windows_handles"
HANDLES_KIND_LINUX_FILE_DESCRIPTIONS = "linux_open_file_descriptions"
HANDLES_SOURCE_LINUX = "proc_sys_fs_file_nr(open_file_descriptions)"


@dataclass(frozen=True)
class OsPressureSnapshot:
    platform: str
    observed_at_ms: int
    probe_duration_ms: float
    commit_used_bytes: Optional[int] = None
    commit_limit_bytes: Optional[int] = None
    commit_limit_enforced: Optional[bool] = None
    handles: Optional[int] = None
    threads: Optional[int] = None
    processes: Optional[int] = None
    console_hosts: Optional[int] = None
    sources: Dict[str, str] = field(default_factory=dict)
    # Which quantity "handles" counts: HANDLES_KIND_WINDOWS or
    # HANDLES_KIND_LINUX_FILE_DESCRIPTIONS; None when handles is unknown.
    handles_kind: Optional[str] = None

    @property
    def commit_used_pct(self) -> Optional[float]:
        if not self.commit_used_bytes or not self.commit_limit_bytes:
            return None
        return round(100.0 * self.commit_used_bytes / self.commit_limit_bytes, 2)

    def coverage(self) -> Dict[str, bool]:
        names = ("commit_used_bytes", "commit_limit_bytes") + COUNT_FIELDS
        return {name: getattr(self, name) is not None for name in names}

    def to_dict(self) -> dict:
        data = asdict(self)
        data["commit_used_pct"] = self.commit_used_pct
        data["coverage"] = self.coverage()
        return data


@dataclass(frozen=True)
class PressureThresholds:
    """Advisory thresholds. ``None`` means "observe only, do not assess".

    handles_warn is platform-specific: on Windows it is compared with kernel
    object handles, on Linux with open file descriptions (handles_kind). A value
    tuned on one platform means nothing on the other; set it per platform.
    """

    commit_warn_pct: float = 85.0
    commit_critical_pct: float = 95.0
    handles_warn: Optional[int] = None
    threads_warn: Optional[int] = None
    processes_warn: Optional[int] = None
    console_hosts_warn: Optional[int] = None

    def __post_init__(self):
        if not 0 < self.commit_warn_pct <= self.commit_critical_pct <= 100:
            raise ValueError("commit thresholds must satisfy 0 < warn <= critical <= 100")
        for name in COUNT_FIELDS:
            value = getattr(self, f"{name}_warn")
            if value is not None and (not isinstance(value, int) or value <= 0):
                raise ValueError(f"{name}_warn must be a positive integer or None")


def _probe_windows(values: dict, sources: dict) -> None:
    import ctypes
    from ctypes import wintypes

    class PerformanceInformation(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD)] + [
            (name, ctypes.c_size_t) for name in (
                "CommitTotal", "CommitLimit", "CommitPeak", "PhysicalTotal", "PhysicalAvailable",
                "SystemCache", "KernelTotal", "KernelPaged", "KernelNonpaged", "PageSize",
            )
        ] + [("HandleCount", wintypes.DWORD), ("ProcessCount", wintypes.DWORD), ("ThreadCount", wintypes.DWORD)]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    query = kernel32.K32GetPerformanceInfo
    query.argtypes = (ctypes.POINTER(PerformanceInformation), wintypes.DWORD)
    query.restype = wintypes.BOOL
    info = PerformanceInformation()
    info.cb = ctypes.sizeof(info)
    if query(ctypes.byref(info), info.cb):
        values.update(
            commit_used_bytes=int(info.CommitTotal) * int(info.PageSize),
            commit_limit_bytes=int(info.CommitLimit) * int(info.PageSize),
            commit_limit_enforced=True,
            handles=int(info.HandleCount),
            handles_kind=HANDLES_KIND_WINDOWS,
            threads=int(info.ThreadCount),
            processes=int(info.ProcessCount),
        )
        for name in ("commit_used_bytes", "commit_limit_bytes", "handles", "threads", "processes"):
            sources[name] = "GetPerformanceInfo"
    else:
        sources["performance_info_error"] = f"GetPerformanceInfo winerror={ctypes.get_last_error()}"

    class ProcessEntry32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", wintypes.LONG), ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * 260),
        ]

    snapshot_fn = kernel32.CreateToolhelp32Snapshot
    snapshot_fn.argtypes = (wintypes.DWORD, wintypes.DWORD)
    snapshot_fn.restype = wintypes.HANDLE
    first, nxt = kernel32.Process32FirstW, kernel32.Process32NextW
    for fn in (first, nxt):
        fn.argtypes = (wintypes.HANDLE, ctypes.POINTER(ProcessEntry32W))
        fn.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    invalid = wintypes.HANDLE(-1).value
    handle = snapshot_fn(0x00000002, 0)  # TH32CS_SNAPPROCESS
    if not handle or handle == invalid:
        sources["console_hosts_error"] = f"CreateToolhelp32Snapshot winerror={ctypes.get_last_error()}"
        return
    try:
        entry = ProcessEntry32W()
        entry.dwSize = ctypes.sizeof(entry)
        count = 0
        ok = first(handle, ctypes.byref(entry))
        while ok:
            if entry.szExeFile.lower() in _CONSOLE_HOST_IMAGES:
                count += 1
            ok = nxt(handle, ctypes.byref(entry))
        values["console_hosts"] = count
        sources["console_hosts"] = "Toolhelp32(conhost.exe+OpenConsole.exe)"
    finally:
        kernel32.CloseHandle(handle)


def _probe_linux(values: dict, sources: dict) -> None:
    try:
        meminfo = {}
        for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            key, _, rest = line.partition(":")
            parts = rest.split()
            if parts and parts[0].isdigit():
                meminfo[key] = int(parts[0]) * 1024
        if "Committed_AS" in meminfo and "CommitLimit" in meminfo:
            values["commit_used_bytes"] = meminfo["Committed_AS"]
            values["commit_limit_bytes"] = meminfo["CommitLimit"]
            sources["commit_used_bytes"] = sources["commit_limit_bytes"] = "proc_meminfo"
            try:
                mode = Path("/proc/sys/vm/overcommit_memory").read_text(encoding="utf-8").strip()
                # CommitLimit is only enforced in strict overcommit mode (2).
                values["commit_limit_enforced"] = mode == "2"
            except OSError:
                values["commit_limit_enforced"] = None
    except OSError as exc:
        sources["commit_error"] = f"proc_meminfo {type(exc).__name__}"
    try:
        # Fourth field is "runnable/total" kernel scheduling entities (threads).
        values["threads"] = int(Path("/proc/loadavg").read_text(encoding="utf-8").split()[3].split("/")[1])
        sources["threads"] = "proc_loadavg"
    except (OSError, IndexError, ValueError) as exc:
        sources["threads_error"] = f"proc_loadavg {type(exc).__name__}"
    try:
        values["processes"] = sum(1 for entry in os.scandir("/proc") if entry.name.isdigit())
        sources["processes"] = "proc_scandir"
    except OSError as exc:
        sources["processes_error"] = f"proc_scandir {type(exc).__name__}"
    try:
        # Open file descriptions system-wide, not Windows handles (see the module docstring).
        allocated, unused, _maximum = (int(x) for x in Path("/proc/sys/fs/file-nr").read_text().split()[:3])
        values["handles"] = allocated - unused
        values["handles_kind"] = HANDLES_KIND_LINUX_FILE_DESCRIPTIONS
        sources["handles"] = HANDLES_SOURCE_LINUX
    except (OSError, ValueError) as exc:
        sources["handles_error"] = f"{HANDLES_SOURCE_LINUX} {type(exc).__name__}"


def probe_os_pressure() -> OsPressureSnapshot:
    """One cheap host-wide read; never raises for an unsupported dimension."""
    start = time.perf_counter()
    values: dict = {}
    sources: Dict[str, str] = {}
    if os.name == "nt":
        platform = "windows"
        try:
            _probe_windows(values, sources)
        except Exception as exc:  # labelled, never silent
            sources["windows_probe_error"] = f"{type(exc).__name__}: {exc}"[:200]
    elif sys.platform.startswith("linux"):
        platform = "linux"
        _probe_linux(values, sources)
    else:
        platform = sys.platform
    for name in ("commit_used_bytes", "commit_limit_bytes") + COUNT_FIELDS:
        sources.setdefault(name, "unavailable")
    return OsPressureSnapshot(
        platform=platform,
        observed_at_ms=int(time.time() * 1000),
        probe_duration_ms=round((time.perf_counter() - start) * 1000.0, 3),
        sources=sources,
        **values,
    )


def assess_os_pressure(snapshot: OsPressureSnapshot, thresholds: PressureThresholds = PressureThresholds()) -> dict:
    """Advisory classification for the Admission Controller; never enforces."""
    signals, unknown, observed_only = [], [], []
    level = "normal"
    pct = snapshot.commit_used_pct
    if pct is None:
        unknown.append("commit")
    elif snapshot.commit_limit_enforced is not True:
        observed_only.append("commit")
    elif pct >= thresholds.commit_critical_pct:
        signals.append({"dimension": "commit", "level": "critical", "value_pct": pct})
        level = "critical"
    elif pct >= thresholds.commit_warn_pct:
        signals.append({"dimension": "commit", "level": "warn", "value_pct": pct})
        level = "warn"
    for name in COUNT_FIELDS:
        value = getattr(snapshot, name)
        limit = getattr(thresholds, f"{name}_warn")
        if value is None:
            unknown.append(name)
        elif limit is None:
            observed_only.append(name)
        elif value >= limit:
            signal = {"dimension": name, "level": "warn", "value": value, "threshold": limit}
            if name == "handles":
                signal["kind"] = snapshot.handles_kind  # Windows handles and Linux file descriptions differ
            signals.append(signal)
            if level == "normal":
                level = "warn"
    return {
        "advisory_only": True,
        "level": level,
        "signals": signals,
        "unknown": unknown,
        "observed_only": observed_only,
        "platform": snapshot.platform,
        "observed_at_ms": snapshot.observed_at_ms,
        "handles_kind": snapshot.handles_kind,
    }
