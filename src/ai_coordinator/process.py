"""Process lifecycle, identity verification, and safe termination.

Ensures no PID reuse kills strangers, provides Win32 Job Objects with
KILL_ON_JOB_CLOSE for fail-closed workers, Linux pidfd/process group
support, and stable OS creation-time validation.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import datetime as dt
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
from typing import Any, List, Optional, Tuple, Union

# ---------------------------------------------------------------------------
# Windows ctypes declarations (guarded for cross-platform import)
# ---------------------------------------------------------------------------
if os.name == "nt":
    import ctypes
    import ctypes.wintypes as wintypes

    kernel32 = ctypes.windll.kernel32
    ntdll = ctypes.windll.ntdll

    # Access Rights
    PROCESS_TERMINATE = 0x0001
    PROCESS_SET_QUOTA = 0x0100
    PROCESS_QUERY_INFORMATION = 0x0400
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    SYNCHRONIZE = 0x00100000

    # Process Creation Flags
    CREATE_SUSPENDED = 0x00000004

    # Job Object Constants
    JobObjectExtendedLimitInformation = 9
    JobObjectCpuRateControlInformation = 15
    JOB_OBJECT_LIMIT_WORKINGSET = 0x00000001
    JOB_OBJECT_LIMIT_PROCESS_TIME = 0x00000002
    JOB_OBJECT_LIMIT_JOB_TIME = 0x00000004
    JOB_OBJECT_LIMIT_ACTIVE_PROCESS = 0x00000008
    JOB_OBJECT_LIMIT_PRIORITY_CLASS = 0x00000020
    JOB_OBJECT_LIMIT_PROCESS_MEMORY = 0x00000100
    JOB_OBJECT_LIMIT_JOB_MEMORY = 0x00000200
    JOB_OBJECT_LIMIT_DIE_ON_UNHANDLED_EXCEPTION = 0x00000400
    JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000

    JOB_OBJECT_CPU_RATE_CONTROL_ENABLE = 0x00000001
    JOB_OBJECT_CPU_RATE_CONTROL_HARD_CAP = 0x00000004

    NORMAL_PRIORITY_CLASS = 0x00000020
    IDLE_PRIORITY_CLASS = 0x00000040
    BELOW_NORMAL_PRIORITY_CLASS = 0x00004000

    # Wait Constants
    WAIT_OBJECT_0 = 0x00000000
    WAIT_TIMEOUT = 0x00000102
    WAIT_FAILED = 0xFFFFFFFF
    INFINITE = 0xFFFFFFFF

    # Toolhelp32 Constants
    TH32CS_SNAPPROCESS = 0x00000002

    class FILETIME(ctypes.Structure):
        _fields_ = [
            ("dwLowDateTime", wintypes.DWORD),
            ("dwHighDateTime", wintypes.DWORD),
        ]

    class IO_COUNTERS(ctypes.Structure):
        _fields_ = [
            ("ReadOperationCount", ctypes.c_uint64),
            ("WriteOperationCount", ctypes.c_uint64),
            ("OtherOperationCount", ctypes.c_uint64),
            ("ReadTransferCount", ctypes.c_uint64),
            ("WriteTransferCount", ctypes.c_uint64),
            ("OtherTransferCount", ctypes.c_uint64),
        ]

    class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_int64),
            ("PerJobUserTimeLimit", ctypes.c_int64),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", JOBOBJECT_BASIC_LIMIT_INFORMATION),
            ("IoInfo", IO_COUNTERS),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            # Documented names: peak committed memory observed, not limits.
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    class JOBOBJECT_CPU_RATE_CONTROL_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("ControlFlags", wintypes.DWORD),
            ("CpuRate", wintypes.DWORD),
        ]

    class PROCESSENTRY32(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_size_t),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", wintypes.LONG),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", ctypes.c_char * 260),
        ]

    # Function signatures to avoid 64-bit pointer truncation
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE

    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL

    kernel32.GetProcessTimes.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(FILETIME),
        ctypes.POINTER(FILETIME),
        ctypes.POINTER(FILETIME),
        ctypes.POINTER(FILETIME),
    ]
    kernel32.GetProcessTimes.restype = wintypes.BOOL

    kernel32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    kernel32.TerminateProcess.restype = wintypes.BOOL

    kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel32.WaitForSingleObject.restype = wintypes.DWORD

    kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel32.GetExitCodeProcess.restype = wintypes.BOOL

    kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel32.CreateJobObjectW.restype = wintypes.HANDLE

    kernel32.SetInformationJobObject.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
    ]
    kernel32.SetInformationJobObject.restype = wintypes.BOOL

    kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    kernel32.AssignProcessToJobObject.restype = wintypes.BOOL

    kernel32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
    kernel32.TerminateJobObject.restype = wintypes.BOOL

    kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE

    kernel32.Process32First.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32)]
    kernel32.Process32First.restype = wintypes.BOOL

    kernel32.Process32Next.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32)]
    kernel32.Process32Next.restype = wintypes.BOOL

    ntdll.NtResumeProcess.argtypes = [wintypes.HANDLE]
    ntdll.NtResumeProcess.restype = wintypes.DWORD

    # Job diagnostics (process-limit notifications and self-queries). A private
    # kernel32 instance keeps these prototypes from colliding with the shared
    # ctypes.windll.kernel32 singleton other modules (and tests) configure or patch.
    JobObjectBasicAccountingInformation = 1
    JobObjectBasicLimitInformation = 2
    JobObjectAssociateCompletionPortInformation = 7
    JobObjectBasicAndIoAccountingInformation = 8

    class JOBOBJECT_BASIC_ACCOUNTING_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("TotalUserTime", ctypes.c_int64),
            ("TotalKernelTime", ctypes.c_int64),
            ("ThisPeriodTotalUserTime", ctypes.c_int64),
            ("ThisPeriodTotalKernelTime", ctypes.c_int64),
            ("TotalPageFaultCount", wintypes.DWORD),
            ("TotalProcesses", wintypes.DWORD),
            ("ActiveProcesses", wintypes.DWORD),
            ("TotalTerminatedProcesses", wintypes.DWORD),
        ]

    class JOBOBJECT_BASIC_AND_IO_ACCOUNTING_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("BasicInfo", JOBOBJECT_BASIC_ACCOUNTING_INFORMATION),
            ("IoInfo", IO_COUNTERS),
        ]

    class JOBOBJECT_ASSOCIATE_COMPLETION_PORT(ctypes.Structure):
        _fields_ = [
            ("CompletionKey", ctypes.c_void_p),
            ("CompletionPort", wintypes.HANDLE),
        ]

    _jobdiag_k32 = ctypes.WinDLL("kernel32", use_last_error=True)

    _jobdiag_k32.QueryInformationJobObject.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
    ]
    _jobdiag_k32.QueryInformationJobObject.restype = wintypes.BOOL

    _jobdiag_k32.SetInformationJobObject.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
    ]
    _jobdiag_k32.SetInformationJobObject.restype = wintypes.BOOL

    _jobdiag_k32.CreateIoCompletionPort.argtypes = [
        wintypes.HANDLE,
        wintypes.HANDLE,
        ctypes.c_size_t,  # ULONG_PTR CompletionKey
        wintypes.DWORD,
    ]
    _jobdiag_k32.CreateIoCompletionPort.restype = wintypes.HANDLE

    _jobdiag_k32.GetQueuedCompletionStatus.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(wintypes.DWORD),     # message identifier for job ports
        ctypes.POINTER(ctypes.c_size_t),    # PULONG_PTR completion key
        ctypes.POINTER(ctypes.c_void_p),    # LPOVERLAPPED* (process id for some messages)
        wintypes.DWORD,
    ]
    _jobdiag_k32.GetQueuedCompletionStatus.restype = wintypes.BOOL

    _jobdiag_k32.CloseHandle.argtypes = [wintypes.HANDLE]
    _jobdiag_k32.CloseHandle.restype = wintypes.BOOL

    # GetCurrentProcess returns the pseudo-handle -1: restype HANDLE keeps it
    # pointer-sized on x64 instead of a truncated c_int.
    _jobdiag_k32.GetCurrentProcess.argtypes = []
    _jobdiag_k32.GetCurrentProcess.restype = wintypes.HANDLE

    _jobdiag_k32.IsProcessInJob.argtypes = [
        wintypes.HANDLE,                 # ProcessHandle
        wintypes.HANDLE,                 # JobHandle (NULL = any Job)
        ctypes.POINTER(wintypes.BOOL),   # Result
    ]
    _jobdiag_k32.IsProcessInJob.restype = wintypes.BOOL

    # Root-process lifetime for the governed exec "finished" line (query_process_lifetime).
    _jobdiag_k32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    _jobdiag_k32.WaitForSingleObject.restype = wintypes.DWORD

    _jobdiag_k32.GetProcessTimes.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(FILETIME),   # CreationTime
        ctypes.POINTER(FILETIME),   # ExitTime
        ctypes.POINTER(FILETIME),   # KernelTime
        ctypes.POINTER(FILETIME),   # UserTime
    ]
    _jobdiag_k32.GetProcessTimes.restype = wintypes.BOOL

# Win32 ERROR_NOT_ENOUGH_QUOTA: what CreateProcess reports when the new process
# would push a Job past its ActiveProcessLimit (other quota exhaustion can share it).
ERROR_NOT_ENOUGH_QUOTA = 1816
JOB_OBJECT_MSG_ACTIVE_PROCESS_LIMIT = 3

# Measured fields of query_job_accounting, in order. Defined on every platform so
# callers can emit the same (all-None) keys where no Job exists.
JOB_ACCOUNTING_FIELDS: Tuple[str, ...] = (
    "cpu_user_s", "cpu_kernel_s",
    "total_processes", "active_processes", "terminated_processes",
    "read_bytes", "write_bytes", "read_ops", "write_ops",
    "peak_process_memory_bytes", "peak_job_memory_bytes",
)


# ---------------------------------------------------------------------------
# Data Models & Environment Policies
# ---------------------------------------------------------------------------

SENSITIVE_COORDINATOR_VARS = frozenset({
    "ai_coordinator_supervisor_key",
    "ai_coordinator_supervisor_secret",
    "ai_coordinator_auth_token",
    "ai_memory_api_token",
    "ai_memory_auth_token",
    "human_workspace_supervisor_key",
    "human_workspace_secret",
})

SAFE_BASE_WORKER_ENV_NAMES = frozenset({
    "path", "home", "user", "logname", "shell", "tmp", "temp", "tmpdir",
    "lang", "lc_all", "term", "colorterm", "xdg_config_home", "xdg_data_home",
    "xdg_cache_home", "xdg_runtime_dir", "userprofile", "homedrive", "homepath",
    "appdata", "localappdata", "programdata", "systemroot", "windir", "comspec",
    "pathext", "os", "processor_architecture", "number_of_processors",
})


def _build_default_sanitized_env() -> dict[str, str]:
    """Construct a clean baseline host environment with only standard OS variables."""
    return {
        k: v for k, v in os.environ.items()
        if k.lower() in SAFE_BASE_WORKER_ENV_NAMES
    }


@dataclass(frozen=True)
class ResourceLimits:
    """Resource constraints enforced on a supervised worker process and its descendants."""
    max_memory_bytes: Optional[int] = None
    max_cpu_time_seconds: Optional[float] = None
    max_processes: Optional[int] = None
    cpu_rate_percent: Optional[float] = None
    priority_class: Optional[str] = None  # "normal", "below_normal", "idle"

    def to_dict(self) -> dict[str, Any]:
        return {
            "max_memory_bytes": self.max_memory_bytes,
            "max_cpu_time_seconds": self.max_cpu_time_seconds,
            "max_processes": self.max_processes,
            "cpu_rate_percent": self.cpu_rate_percent,
            "priority_class": self.priority_class,
        }

@dataclass(frozen=True)
class ProcessIdentity:
    """Stable operating system identity of a process."""
    pid: int
    create_time_ns: int
    system: str = "windows" if os.name == "nt" else "posix"
    start_iso: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "pid": self.pid,
            "create_time_ns": self.create_time_ns,
            "system": self.system,
            "start_iso": self.start_iso,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ProcessIdentity:
        return cls(
            pid=int(data["pid"]),
            create_time_ns=int(data["create_time_ns"]),
            system=str(data.get("system", "windows" if os.name == "nt" else "posix")),
            start_iso=str(data.get("start_iso", "")),
        )

    def is_alive(self) -> bool:
        """Check if this exact process instance is still running."""
        return safe_process_alive(self.pid, expected_create_time_ns=self.create_time_ns)


@dataclass
class TerminationResult:
    """Detailed result of a process termination attempt."""
    success: bool
    exit_code: Optional[int]
    reason: str  # "normal", "terminated", "timeout", "identity_mismatch", "not_found", "permission_denied"
    duration_seconds: float
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# ---------------------------------------------------------------------------
# Process Identity and Time Normalization
# ---------------------------------------------------------------------------

def match_process_creation_time(
    actual_time_ns: int,
    expected_time: Optional[int],
    platform: str = "nt" if os.name == "nt" else "posix",
    raw_source_val: Optional[int] = None,
) -> bool:
    """Safely match process creation time across v0.4.0 legacy and v0.5.x formats with exact fail-closed semantics.

    Strict zero-tolerance matching (diff == 0) ensures that rapid PID recycling
    cannot trick the supervisor into adopting or terminating an unrelated process.

    Supported formats:
    1. Exact nanosecond match (actual_time_ns == expected_time).
    2. Raw kernel source value exact match (raw Windows FILETIME or Linux jiffies).
    3. Windows v0.4.0 legacy FILETIME (100ns intervals since 1601-01-01, ~1.16e17 to 2.0e17):
       Matched strictly on Windows: raw_source_val == expected_time OR
       (expected_time - 116444736000000000) * 100 == actual_time_ns.
    4. Linux v0.4.0 legacy clock ticks / jiffies (< 10^11):
       Matched strictly on POSIX/Linux: raw_source_val == expected_time OR
       expected_time * (1_000_000_000 // clk_tck) == actual_time_ns.
    5. All other values, cross-platform mismatches, negative values, and non-exact differences
       are rejected fail-closed.
    """
    if expected_time is None:
        return True
    if expected_time <= 0 or actual_time_ns <= 0:
        return False

    # 1. Exact nanosecond match (v0.5.x standard)
    if actual_time_ns == expected_time:
        return True

    # 2. Raw kernel source value exact match
    if raw_source_val is not None and raw_source_val == expected_time:
        return True

    # 3. Windows legacy FILETIME (100ns intervals since 1601-01-01)
    # Valid only if platform is Windows ("nt")
    if 116444736000000000 <= expected_time <= 200000000000000000:
        if platform != "nt":
            return False
        converted_unix_ns = (expected_time - 116444736000000000) * 100
        return actual_time_ns == converted_unix_ns

    # 4. Linux legacy jiffies / clock ticks (< 10^11)
    # Valid only if platform is POSIX / Linux
    if expected_time < 100_000_000_000:
        if platform == "nt":
            return False
        clk_tck = 100
        try:
            clk_tck = os.sysconf("SC_CLK_TCK")
        except Exception:
            pass
        expected_boot_ns = expected_time * (1_000_000_000 // clk_tck)
        return actual_time_ns == expected_boot_ns

    # Fail-closed for all unknown, out-of-range, ambiguous, or mismatched values
    return False


_PS_LSTART_FORMAT = "%a %b %d %H:%M:%S %Y"


def _ps_lstart_ns(pid: int) -> Optional[int]:
    """Process start time from ``ps -o lstart=`` (macOS/BSD), in Unix ns.

    Apple's ps calls setlocale(LC_ALL, "") and prints lstart with
    strftime("%c"), so a pt_BR (or any non-English) session gets localized day
    and month names that the C-locale format above cannot parse. ps therefore
    runs with LC_ALL=C; in English locales %c prints the same text, so stored
    lease identities keep the exact same value. Returns None when ps prints
    nothing (no such process); parsing errors propagate to the caller.
    """
    env = dict(os.environ)
    env["LC_ALL"] = "C"
    out = subprocess.check_output(
        ["ps", "-p", str(pid), "-o", "lstart="],
        text=True,
        stderr=subprocess.DEVNULL,
        env=env,
    ).strip()
    if not out:
        return None
    parsed_dt = dt.datetime.strptime(out, _PS_LSTART_FORMAT)
    return int(parsed_dt.timestamp() * 1_000_000_000)


# ---------------------------------------------------------------------------
# Windows Process Controller
# ---------------------------------------------------------------------------

class WindowsProcessController:
    """Handles Win32 process queries, handle lifetimes, and Job Objects."""

    @staticmethod
    def get_creation_time(pid: int) -> Optional[int]:
        """Query kernel creation time in Unix nanoseconds for a Windows process."""
        if pid <= 0 or os.name != "nt":
            return None
        h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not h:
            return None
        try:
            ct = FILETIME()
            et = FILETIME()
            kt = FILETIME()
            ut = FILETIME()
            if kernel32.GetProcessTimes(h, ctypes.byref(ct), ctypes.byref(et), ctypes.byref(kt), ctypes.byref(ut)):
                filetime_100ns = (ct.dwHighDateTime << 32) + ct.dwLowDateTime
                # 116444736000000000 is 100ns intervals between 1601-01-01 and 1970-01-01
                unix_100ns = filetime_100ns - 116444736000000000
                return unix_100ns * 100
            return None
        finally:
            kernel32.CloseHandle(h)

    @classmethod
    def is_running(cls, pid: int, expected_create_time_ns: Optional[int] = None) -> bool:
        """Check if a Windows process is currently running and matches creation time in Unix nanoseconds."""
        if pid <= 0 or os.name != "nt":
            return False
        h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION | SYNCHRONIZE, False, pid)
        if not h:
            return False
        try:
            if expected_create_time_ns is not None:
                ct = FILETIME()
                et = FILETIME()
                kt = FILETIME()
                ut = FILETIME()
                if kernel32.GetProcessTimes(h, ctypes.byref(ct), ctypes.byref(et), ctypes.byref(kt), ctypes.byref(ut)):
                    filetime_100ns = (ct.dwHighDateTime << 32) + ct.dwLowDateTime
                    actual_ns = (filetime_100ns - 116444736000000000) * 100
                    if not match_process_creation_time(actual_ns, expected_create_time_ns, platform="nt", raw_source_val=filetime_100ns):
                        return False
                else:
                    return False
            return kernel32.WaitForSingleObject(h, 0) != WAIT_OBJECT_0
        finally:
            kernel32.CloseHandle(h)

    @staticmethod
    def create_job_object(
        kill_on_close: bool = True,
        resource_limits: Optional[ResourceLimits] = None,
    ) -> Optional[int]:
        """Create a Win32 Job Object with optional KILL_ON_JOB_CLOSE and resource limits."""
        if os.name != "nt":
            return None
        h_job = kernel32.CreateJobObjectW(None, None)
        if not h_job:
            return None

        info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
        limit_flags = 0

        if kill_on_close:
            limit_flags |= JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE

        if resource_limits:
            if resource_limits.max_memory_bytes and resource_limits.max_memory_bytes > 0:
                limit_flags |= JOB_OBJECT_LIMIT_JOB_MEMORY
                info.JobMemoryLimit = resource_limits.max_memory_bytes
            if resource_limits.max_processes and resource_limits.max_processes > 0:
                limit_flags |= JOB_OBJECT_LIMIT_ACTIVE_PROCESS
                info.BasicLimitInformation.ActiveProcessLimit = resource_limits.max_processes
            if resource_limits.max_cpu_time_seconds and resource_limits.max_cpu_time_seconds > 0:
                limit_flags |= JOB_OBJECT_LIMIT_JOB_TIME
                info.BasicLimitInformation.PerJobUserTimeLimit = int(resource_limits.max_cpu_time_seconds * 10_000_000)
            if resource_limits.priority_class:
                prio_map = {
                    "normal": NORMAL_PRIORITY_CLASS,
                    "below_normal": BELOW_NORMAL_PRIORITY_CLASS,
                    "idle": IDLE_PRIORITY_CLASS,
                }
                if resource_limits.priority_class in prio_map:
                    limit_flags |= JOB_OBJECT_LIMIT_PRIORITY_CLASS
                    info.BasicLimitInformation.PriorityClass = prio_map[resource_limits.priority_class]

        info.BasicLimitInformation.LimitFlags = limit_flags
        ok = kernel32.SetInformationJobObject(
            h_job,
            JobObjectExtendedLimitInformation,
            ctypes.byref(info),
            ctypes.sizeof(info),
        )
        if not ok:
            kernel32.CloseHandle(h_job)
            return None
        if resource_limits and resource_limits.cpu_rate_percent is not None:
            if not WindowsProcessController.set_job_cpu_rate(int(h_job), resource_limits.cpu_rate_percent):
                kernel32.CloseHandle(h_job)
                return None
        return int(h_job)

    @staticmethod
    def set_job_cpu_rate(job_handle: int, cpu_rate_percent: float) -> bool:
        """Apply a Win32 Job Object hard CPU rate cap (1%..100%) to the entire job tree."""
        if os.name != "nt" or not job_handle:
            return False
        clamped = max(1.0, min(100.0, float(cpu_rate_percent)))
        cpu_info = JOBOBJECT_CPU_RATE_CONTROL_INFORMATION(
            ControlFlags=JOB_OBJECT_CPU_RATE_CONTROL_ENABLE | JOB_OBJECT_CPU_RATE_CONTROL_HARD_CAP,
            CpuRate=max(1, min(10000, int(round(clamped * 100)))),
        )
        return bool(
            kernel32.SetInformationJobObject(
                job_handle,
                JobObjectCpuRateControlInformation,
                ctypes.byref(cpu_info),
                ctypes.sizeof(cpu_info),
            )
        )

    @staticmethod
    def assign_to_job(job_handle: int, pid: int, proc_handle: Optional[int] = None) -> bool:
        """Assign a process to a Job Object. Accepts optional existing process handle."""
        if os.name != "nt" or not job_handle or pid <= 0:
            return False
        if proc_handle:
            return bool(kernel32.AssignProcessToJobObject(job_handle, proc_handle))
        h_proc = kernel32.OpenProcess(PROCESS_SET_QUOTA | PROCESS_TERMINATE, False, pid)
        if not h_proc:
            return False
        try:
            return bool(kernel32.AssignProcessToJobObject(job_handle, h_proc))
        finally:
            kernel32.CloseHandle(h_proc)

    @staticmethod
    def resume_process(proc_handle: Optional[int]) -> bool:
        """Resume a process created with CREATE_SUSPENDED in Windows NT."""
        if os.name != "nt" or not proc_handle:
            return False
        res = ntdll.NtResumeProcess(proc_handle)
        return res == 0

    @staticmethod
    def terminate_job(job_handle: int, exit_code: int = 1) -> bool:
        """Terminate all processes in a Job Object atomically."""
        if os.name != "nt" or not job_handle:
            return False
        return bool(kernel32.TerminateJobObject(job_handle, exit_code))

    @staticmethod
    def close_handle(handle: Optional[int]) -> bool:
        """Safely close a Windows handle."""
        if os.name != "nt" or not handle:
            return False
        return bool(kernel32.CloseHandle(handle))

    @staticmethod
    def find_child_pids(parent_pid: int) -> list[int]:
        """Enumerate direct child PIDs via Toolhelp32 snapshot."""
        if os.name != "nt" or parent_pid <= 0:
            return []
        h_snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        if not h_snap or h_snap == WAIT_FAILED:
            return []
        children: list[int] = []
        try:
            pe = PROCESSENTRY32()
            pe.dwSize = ctypes.sizeof(PROCESSENTRY32)
            if kernel32.Process32First(h_snap, ctypes.byref(pe)):
                while True:
                    if pe.th32ParentProcessID == parent_pid and pe.th32ProcessID != parent_pid:
                        children.append(pe.th32ProcessID)
                    if not kernel32.Process32Next(h_snap, ctypes.byref(pe)):
                        break
        finally:
            kernel32.CloseHandle(h_snap)
        return children

    @classmethod
    def terminate_by_handle(
        cls,
        pid: int,
        expected_create_time_ns: Optional[int] = None,
        exit_code: int = 1,
        timeout_seconds: float = 5.0,
    ) -> TerminationResult:
        """Verify identity via stable handle, terminate, and await confirmation."""
        start_time = time.monotonic()
        if pid <= 0:
            return TerminationResult(False, None, "not_found", 0.0, "Invalid PID")

        # Open process handle with terminate, query, and synchronize rights
        h_proc = kernel32.OpenProcess(PROCESS_TERMINATE | PROCESS_QUERY_LIMITED_INFORMATION | SYNCHRONIZE, False, pid)
        if not h_proc:
            # Check if process does not exist or permission denied
            err = kernel32.GetLastError()
            if err == 5:  # ERROR_ACCESS_DENIED
                return TerminationResult(False, None, "permission_denied", time.monotonic() - start_time, "Access denied")
            return TerminationResult(True, None, "not_found", time.monotonic() - start_time, "Process does not exist")

        try:
            # 1. Identity Verification
            ct = FILETIME()
            et = FILETIME()
            kt = FILETIME()
            ut = FILETIME()
            if kernel32.GetProcessTimes(h_proc, ctypes.byref(ct), ctypes.byref(et), ctypes.byref(kt), ctypes.byref(ut)):
                filetime_100ns = (ct.dwHighDateTime << 32) + ct.dwLowDateTime
                current_create_time = (filetime_100ns - 116444736000000000) * 100
                if expected_create_time_ns is not None and not match_process_creation_time(current_create_time, expected_create_time_ns, platform="nt", raw_source_val=filetime_100ns):
                    return TerminationResult(
                        success=False,
                        exit_code=None,
                        reason="identity_mismatch",
                        duration_seconds=time.monotonic() - start_time,
                        detail=f"PID {pid} was recycled (expected={expected_create_time_ns}, actual={current_create_time})",
                    )
            elif expected_create_time_ns is not None:
                return TerminationResult(
                    success=False,
                    exit_code=None,
                    reason="identity_mismatch",
                    duration_seconds=time.monotonic() - start_time,
                    detail="Cannot verify creation time on target process",
                )

            # 2. Check if already completely exited
            exit_code_val = wintypes.DWORD()
            if kernel32.GetExitCodeProcess(h_proc, ctypes.byref(exit_code_val)):
                if exit_code_val.value != 259 and kernel32.WaitForSingleObject(h_proc, 0) == WAIT_OBJECT_0:
                    return TerminationResult(
                        success=True,
                        exit_code=exit_code_val.value,
                        reason="normal",
                        duration_seconds=time.monotonic() - start_time,
                        detail="Process had already exited",
                    )

            # 3. Terminate via handle
            timeout_ms = max(50, int(timeout_seconds * 1000))
            ok = kernel32.TerminateProcess(h_proc, exit_code)
            if not ok:
                err = kernel32.GetLastError()
                # If ERROR_ACCESS_DENIED (5) check if it is already terminating (e.g. via Job Object)
                wait_ms = timeout_ms if err == 5 else 50
                if kernel32.WaitForSingleObject(h_proc, wait_ms) == WAIT_OBJECT_0:
                    final_code = wintypes.DWORD()
                    kernel32.GetExitCodeProcess(h_proc, ctypes.byref(final_code))
                    return TerminationResult(
                        success=True,
                        exit_code=final_code.value,
                        reason="terminated",
                        duration_seconds=time.monotonic() - start_time,
                        detail="Process terminated during action",
                    )
                return TerminationResult(
                    success=False,
                    exit_code=None,
                    reason="permission_denied" if err == 5 else "terminated",
                    duration_seconds=time.monotonic() - start_time,
                    detail=f"TerminateProcess failed with error code {err}",
                )

            # 4. Await confirmed exit
            wait_res = kernel32.WaitForSingleObject(h_proc, timeout_ms)
            duration = time.monotonic() - start_time

            if wait_res == WAIT_OBJECT_0:
                final_code = wintypes.DWORD()
                kernel32.GetExitCodeProcess(h_proc, ctypes.byref(final_code))
                return TerminationResult(
                    success=True,
                    exit_code=final_code.value,
                    reason="terminated",
                    duration_seconds=duration,
                    detail="Process confirmed terminated",
                )
            elif wait_res == WAIT_TIMEOUT:
                return TerminationResult(
                    success=False,
                    exit_code=None,
                    reason="timeout",
                    duration_seconds=duration,
                    detail=f"Process did not exit within {timeout_seconds}s timeout",
                )
            else:
                return TerminationResult(
                    success=False,
                    exit_code=None,
                    reason="unknown",
                    duration_seconds=duration,
                    detail=f"WaitForSingleObject returned {wait_res}",
                )
        finally:
            kernel32.CloseHandle(h_proc)


# ---------------------------------------------------------------------------
# Job process-limit diagnostics (observe only; never relax containment)
# ---------------------------------------------------------------------------

class JobProcessLimitError(OSError):
    """A process could not be created because a Job hit its ActiveProcessLimit.

    str(error) always starts with "job_process_limit" so operators and scripts
    can tell this apart from other spawn failures.
    """

    def __init__(self, message: str, *, job_info: Optional[dict[str, Any]] = None):
        super().__init__(message)
        self.job_info = job_info


def current_process_in_job() -> Optional[bool]:
    """Whether this process belongs to any Job Object. Never raises.

    Returns True/False from IsProcessInJob(GetCurrentProcess(), NULL), or None
    when that cannot be determined (POSIX, API failure).
    """
    if os.name != "nt":
        return None
    try:
        result = wintypes.BOOL(0)
        if not _jobdiag_k32.IsProcessInJob(_jobdiag_k32.GetCurrentProcess(), None, ctypes.byref(result)):
            return None
        return bool(result.value)
    except Exception:
        return None


def query_job_process_info(job_handle: Optional[int] = None) -> Optional[dict[str, Any]]:
    """Read the ActiveProcessLimit and ActiveProcesses of a Job. Never raises.

    job_handle=None queries the caller's own immediate Job (a NULL handle in
    QueryInformationJobObject). Returns None when nothing could be read (POSIX,
    not in a Job, access denied) and a partial dict when only one query worked.
    active_process_limit is None when the Job has no active-process limit.
    """
    if os.name != "nt":
        return None
    try:
        handle = job_handle or None
        info: dict[str, Any] = {}
        returned = wintypes.DWORD(0)
        limits = JOBOBJECT_BASIC_LIMIT_INFORMATION()
        if _jobdiag_k32.QueryInformationJobObject(
            handle, JobObjectBasicLimitInformation, ctypes.byref(limits), ctypes.sizeof(limits), ctypes.byref(returned)
        ):
            flags = int(limits.LimitFlags)
            info["limit_flags"] = flags
            info["active_process_limit"] = (
                int(limits.ActiveProcessLimit) if flags & JOB_OBJECT_LIMIT_ACTIVE_PROCESS else None
            )
        accounting = JOBOBJECT_BASIC_ACCOUNTING_INFORMATION()
        if _jobdiag_k32.QueryInformationJobObject(
            handle, JobObjectBasicAccountingInformation, ctypes.byref(accounting), ctypes.sizeof(accounting),
            ctypes.byref(returned),
        ):
            info["active_processes"] = int(accounting.ActiveProcesses)
            info["total_processes"] = int(accounting.TotalProcesses)
        return info or None
    except Exception:
        return None


def query_job_cpu_rate(job_handle: Optional[int]) -> Optional[float]:
    """The hard CPU rate cap a Job has now, in percent; 100.0 when rate control is off. Never raises.

    None on POSIX, for a missing (None/0) handle, when the query fails, and
    when the Job uses a rate control this module never sets (weight or
    min/max rate), so a caller that must not loosen the cap can leave the Job
    exactly as it is.
    """
    if os.name != "nt" or not job_handle:
        return None
    try:
        info = JOBOBJECT_CPU_RATE_CONTROL_INFORMATION()
        returned = wintypes.DWORD(0)
        if not _jobdiag_k32.QueryInformationJobObject(
            job_handle, JobObjectCpuRateControlInformation, ctypes.byref(info), ctypes.sizeof(info),
            ctypes.byref(returned),
        ):
            return None
        flags = int(info.ControlFlags)
        if not flags & JOB_OBJECT_CPU_RATE_CONTROL_ENABLE:
            return 100.0
        if not flags & JOB_OBJECT_CPU_RATE_CONTROL_HARD_CAP:
            return None
        return round(int(info.CpuRate) / 100.0, 2)
    except Exception:
        return None


def query_job_accounting(job_handle: Optional[int]) -> Optional[dict[str, Any]]:
    """Read the CPU, process, I/O and peak-memory accounting of a Job. Never raises.

    Two QueryInformationJobObject reads: class 8 (basic + I/O accounting) and
    class 9 (extended limit information, for the peak memory fields). Every
    value is a total over the Job's lifetime, exited processes included:

      cpu_user_s / cpu_kernel_s   CPU time in seconds (100 ns ticks / 1e7)
      total_processes             processes ever associated with the Job
      active_processes            processes associated at observed_at_ms
      terminated_processes        processes terminated for a limit violation
      read_bytes / write_bytes    bytes transferred by read/write I/O
      read_ops / write_ops        read/write I/O operation counts
      peak_process_memory_bytes   peak committed memory of any one process
      peak_job_memory_bytes       peak committed memory of the whole Job

    A field whose query failed is None, never 0. Returns None on POSIX, for a
    missing (None/0) handle and when neither query works (bad handle, access
    denied). job_handle=None does not mean "the caller's own Job" here.
    """
    if os.name != "nt" or not job_handle:
        return None
    try:
        data: dict[str, Any] = dict.fromkeys(JOB_ACCOUNTING_FIELDS)
        read_any = False
        returned = wintypes.DWORD(0)
        accounting = JOBOBJECT_BASIC_AND_IO_ACCOUNTING_INFORMATION()
        if _jobdiag_k32.QueryInformationJobObject(
            job_handle, JobObjectBasicAndIoAccountingInformation, ctypes.byref(accounting),
            ctypes.sizeof(accounting), ctypes.byref(returned),
        ):
            basic, io = accounting.BasicInfo, accounting.IoInfo
            data.update(
                cpu_user_s=int(basic.TotalUserTime) / 1e7,
                cpu_kernel_s=int(basic.TotalKernelTime) / 1e7,
                total_processes=int(basic.TotalProcesses),
                active_processes=int(basic.ActiveProcesses),
                terminated_processes=int(basic.TotalTerminatedProcesses),
                read_bytes=int(io.ReadTransferCount),
                write_bytes=int(io.WriteTransferCount),
                read_ops=int(io.ReadOperationCount),
                write_ops=int(io.WriteOperationCount),
            )
            read_any = True
        limits = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
        if _jobdiag_k32.QueryInformationJobObject(
            job_handle, JobObjectExtendedLimitInformation, ctypes.byref(limits),
            ctypes.sizeof(limits), ctypes.byref(returned),
        ):
            data["peak_process_memory_bytes"] = int(limits.PeakProcessMemoryUsed)
            data["peak_job_memory_bytes"] = int(limits.PeakJobMemoryUsed)
            read_any = True
        if not read_any:
            return None
        data["scope"] = "job_lifetime_totals"
        data["source"] = "QueryInformationJobObject"
        data["observed_at_ms"] = int(time.time() * 1000)
        return data
    except Exception:
        return None


PROCESS_LIFETIME_SOURCE = "GetProcessTimes"
# CREATE_SUSPENDED sets CreationTime when the process object is created, so the
# lifetime includes the suspended start (Job assignment, lease attach) as well.
PROCESS_LIFETIME_SCOPE = "root_process_create_to_exit_including_suspended_start"


def query_process_lifetime(proc_handle: Optional[int]) -> Optional[dict[str, Any]]:
    """Kernel creation-to-exit time of one exited process, in seconds. Never raises.

    Reads CreationTime and ExitTime with GetProcessTimes on an open process
    handle (e.g. Popen._handle). Both are system-clock FILETIMEs, so the value
    has the system clock's update granularity (about one timer tick). It covers
    this one process only, not descendants that outlive it.

    Returns {"lifetime_s", "source", "scope", "observed_at_ms"}, or None on
    POSIX, for a missing handle, while the process is still running (ExitTime is
    undefined until it exits) and when the query fails.
    """
    if os.name != "nt" or not proc_handle:
        return None
    try:
        if _jobdiag_k32.WaitForSingleObject(proc_handle, 0) != WAIT_OBJECT_0:
            return None
        created, exited, kernel_time, user_time = FILETIME(), FILETIME(), FILETIME(), FILETIME()
        if not _jobdiag_k32.GetProcessTimes(
            proc_handle, ctypes.byref(created), ctypes.byref(exited), ctypes.byref(kernel_time),
            ctypes.byref(user_time),
        ):
            return None
        start = (int(created.dwHighDateTime) << 32) + int(created.dwLowDateTime)
        end = (int(exited.dwHighDateTime) << 32) + int(exited.dwLowDateTime)
        if not start or not end or end < start:
            return None
        return {
            "lifetime_s": round((end - start) / 1e7, 3),
            "source": PROCESS_LIFETIME_SOURCE,
            "scope": PROCESS_LIFETIME_SCOPE,
            "observed_at_ms": int(time.time() * 1000),
        }
    except Exception:
        return None


class JobProcessLimitMonitor:
    """Non-blocking reader of a Job's JOB_OBJECT_MSG_ACTIVE_PROCESS_LIMIT notifications.

    A private I/O completion port is associated with the Job and drained with a
    zero timeout. The monitor only observes: when the port cannot be created or
    associated, `degraded` says why and the Job keeps every limit it already has.
    Windows documents job notifications as best effort, so a missing message is
    not proof that the limit was never hit.
    """

    _KEY = 0x4A4F42  # arbitrary completion key; the port is dedicated to one Job

    def __init__(self, job_handle: Optional[int]):
        self.hits = 0
        self.degraded: Optional[str] = None
        self._port: Optional[int] = None
        if os.name != "nt":
            self.degraded = "unsupported_platform"
            return
        if not job_handle:
            self.degraded = "no_job"
            return
        port = None
        try:
            port = _jobdiag_k32.CreateIoCompletionPort(wintypes.HANDLE(-1), None, 0, 1)
            if not port:
                self.degraded = f"create_port_failed:{ctypes.get_last_error()}"
                return
            assoc = JOBOBJECT_ASSOCIATE_COMPLETION_PORT(CompletionKey=self._KEY, CompletionPort=port)
            if not _jobdiag_k32.SetInformationJobObject(
                job_handle, JobObjectAssociateCompletionPortInformation, ctypes.byref(assoc), ctypes.sizeof(assoc)
            ):
                self.degraded = f"associate_port_failed:{ctypes.get_last_error()}"
                _jobdiag_k32.CloseHandle(port)
                return
            self._port = int(port)
        except Exception as exc:
            self.degraded = f"{type(exc).__name__}: {exc}"[:200]
            if port and self._port is None:
                try:
                    _jobdiag_k32.CloseHandle(port)
                except Exception:
                    pass

    @property
    def active(self) -> bool:
        return self._port is not None

    def poll(self, max_messages: int = 4096) -> int:
        """Drain every queued notification without blocking; return the new limit hits."""
        if self._port is None:
            return 0
        new = 0
        try:
            message = wintypes.DWORD(0)
            key = ctypes.c_size_t(0)
            overlapped = ctypes.c_void_p(None)
            for _ in range(max_messages):
                if not _jobdiag_k32.GetQueuedCompletionStatus(
                    self._port, ctypes.byref(message), ctypes.byref(key), ctypes.byref(overlapped), 0
                ):
                    break  # WAIT_TIMEOUT (queue empty) or port failure: nothing more this round
                if key.value == self._KEY and message.value == JOB_OBJECT_MSG_ACTIVE_PROCESS_LIMIT:
                    new += 1
        except Exception:
            pass
        self.hits += new
        return new

    def close(self) -> None:
        port, self._port = self._port, None
        if port is not None:
            try:
                _jobdiag_k32.CloseHandle(port)
            except Exception:
                pass


# ---------------------------------------------------------------------------
# POSIX Process Controller
# ---------------------------------------------------------------------------

class PosixProcessController:
    """Handles Linux/Unix process verification, pidfd, and process groups."""

    @classmethod
    def is_running(cls, pid: int, expected_create_time_ns: Optional[int] = None) -> bool:
        """Check if a POSIX process is currently running and matches creation time."""
        if pid <= 0 or os.name == "nt":
            return False
        try:
            os.kill(pid, 0)
        except (ProcessLookupError, ValueError):
            return False
        except PermissionError:
            # Process exists but owned by someone else
            if expected_create_time_ns is not None:
                cur_time = cls.get_creation_time(pid)
                if cur_time is None:
                    return False
                raw_jiffies = None
                stat_file = Path(f"/proc/{pid}/stat")
                if stat_file.exists():
                    try:
                        content = stat_file.read_text(encoding="ascii", errors="replace")
                        rparen = content.rfind(")")
                        if rparen != -1:
                            fields = content[rparen + 1:].split()
                            if len(fields) >= 20:
                                raw_jiffies = int(fields[19])
                    except Exception:
                        pass
                return match_process_creation_time(cur_time, expected_create_time_ns, platform="posix", raw_source_val=raw_jiffies)
            return True

        # Non-destructive zombie/defunct check on Linux (/proc) and macOS/BSD (ps)
        stat_file = Path(f"/proc/{pid}/stat")
        if stat_file.exists():
            try:
                content = stat_file.read_text(encoding="ascii", errors="replace")
                rparen = content.rfind(")")
                if rparen != -1:
                    state = content[rparen + 1:].split()[0]
                    if state in ("Z", "X", "x"):  # Zombie or dead
                        return False
            except Exception:
                pass
        else:
            # Fallback for macOS and non-Linux POSIX using non-destructive `ps`
            try:
                out = subprocess.check_output(
                    ["ps", "-p", str(pid), "-o", "state="],
                    text=True,
                    stderr=subprocess.DEVNULL,
                ).strip()
                if out and out.startswith("Z"):
                    return False
            except Exception:
                pass

        if expected_create_time_ns is not None:
            cur_time = cls.get_creation_time(pid)
            if cur_time is None:
                return False
            raw_jiffies = None
            stat_file = Path(f"/proc/{pid}/stat")
            if stat_file.exists():
                try:
                    content = stat_file.read_text(encoding="ascii", errors="replace")
                    rparen = content.rfind(")")
                    if rparen != -1:
                        fields = content[rparen + 1:].split()
                        if len(fields) >= 20:
                            raw_jiffies = int(fields[19])
                except Exception:
                    pass
            if not match_process_creation_time(cur_time, expected_create_time_ns, platform="posix", raw_source_val=raw_jiffies):
                return False
        return True

    @staticmethod
    def get_creation_time(pid: int) -> Optional[int]:
        """Read starttime from /proc/{pid}/stat on Linux, or ps on macOS/Unix."""
        if pid <= 0 or os.name == "nt":
            return None
        stat_file = Path(f"/proc/{pid}/stat")
        if stat_file.exists():
            try:
                content = stat_file.read_text(encoding="ascii", errors="replace")
                rparen = content.rfind(")")
                if rparen != -1:
                    fields = content[rparen + 1:].split()
                    if len(fields) >= 20:
                        jiffies = int(fields[19])  # starttime in jiffies
                        clk_tck = 100
                        try:
                            clk_tck = os.sysconf("SC_CLK_TCK")
                        except Exception:
                            pass
                        return jiffies * (1_000_000_000 // clk_tck)
            except Exception:
                pass
        # Fallback for macOS and non-Linux POSIX using `ps`
        try:
            value = _ps_lstart_ns(pid)
            if value:
                return value
        except Exception:
            pass
        try:
            return Path(f"/proc/{pid}").stat().st_ctime_ns
        except Exception:
            return None

    @staticmethod
    def open_pidfd(pid: int) -> Optional[int]:
        """Open a stable pidfd file descriptor if supported by the kernel and Python."""
        if hasattr(os, "pidfd_open") and pid > 0:
            try:
                return os.pidfd_open(pid, 0)
            except Exception:
                return None
        return None

    @classmethod
    def terminate_process(
        cls,
        pid: int,
        expected_create_time_ns: Optional[int] = None,
        timeout_seconds: float = 5.0,
    ) -> TerminationResult:
        """Verify identity, send SIGTERM then SIGKILL, and await confirmation."""
        start = time.monotonic()
        if pid <= 0:
            return TerminationResult(False, None, "not_found", 0.0, "Invalid PID")

        # Identity check
        if expected_create_time_ns is not None:
            cur_time = cls.get_creation_time(pid)
            if cur_time is None:
                # Conservative principle: identity cannot be verified, fail-closed
                return TerminationResult(
                    success=False,
                    exit_code=None,
                    reason="identity_unknown",
                    duration_seconds=time.monotonic() - start,
                    detail=f"PID {pid} creation time cannot be verified; refusing destructive termination",
                )
            raw_jiffies = None
            stat_file = Path(f"/proc/{pid}/stat")
            if stat_file.exists():
                try:
                    content = stat_file.read_text(encoding="ascii", errors="replace")
                    rparen = content.rfind(")")
                    if rparen != -1:
                        fields = content[rparen + 1:].split()
                        if len(fields) >= 20:
                            raw_jiffies = int(fields[19])
                except Exception:
                    pass
            if not match_process_creation_time(cur_time, expected_create_time_ns, platform="posix", raw_source_val=raw_jiffies):
                return TerminationResult(
                    success=False,
                    exit_code=None,
                    reason="identity_mismatch",
                    duration_seconds=time.monotonic() - start,
                    detail=f"PID {pid} was recycled",
                )

        # Check if already exited or reapable child
        try:
            wpid, status = os.waitpid(pid, os.WNOHANG)
            if wpid == pid:
                exit_code = os.waitstatus_to_exitcode(status) if hasattr(os, "waitstatus_to_exitcode") else (status >> 8)
                return TerminationResult(True, exit_code, "normal", time.monotonic() - start, "Process already exited")
        except (ChildProcessError, OSError):
            pass

        # Check alive
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return TerminationResult(True, None, "not_found", time.monotonic() - start, "Process does not exist")
        except PermissionError:
            return TerminationResult(False, None, "permission_denied", time.monotonic() - start, "Permission denied")

        # Use pidfd if available and keep it open across the entire termination cycle
        pidfd = cls.open_pidfd(pid)
        try:
            if pidfd is not None and hasattr(signal, "pidfd_send_signal"):
                try:
                    signal.pidfd_send_signal(pidfd, signal.SIGTERM)
                except Exception:
                    os.kill(pid, signal.SIGTERM)
            else:
                os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            if pidfd is not None:
                os.close(pidfd)
            return TerminationResult(True, None, "normal", time.monotonic() - start, "Exited before signal")

        try:
            # Poll with timeout, reaping child zombies
            deadline = time.monotonic() + timeout_seconds
            while time.monotonic() < deadline:
                try:
                    wpid, status = os.waitpid(pid, os.WNOHANG)
                    if wpid == pid:
                        exit_code = os.waitstatus_to_exitcode(status) if hasattr(os, "waitstatus_to_exitcode") else (status >> 8)
                        detail = "Terminated gracefully with SIGTERM"
                        if hasattr(os, "WIFSIGNALED") and os.WIFSIGNALED(status):
                            if hasattr(os, "WTERMSIG") and os.WTERMSIG(status) == signal.SIGKILL:
                                detail = "Terminated forcefully with SIGKILL"
                        return TerminationResult(True, exit_code, "terminated", time.monotonic() - start, detail)
                except (ChildProcessError, OSError):
                    pass

                try:
                    os.kill(pid, 0)
                    stat_file = Path(f"/proc/{pid}/stat")
                    if stat_file.exists():
                        try:
                            content = stat_file.read_text(encoding="ascii", errors="replace")
                            rparen = content.rfind(")")
                            if rparen != -1 and content[rparen + 1:].split()[0] == "Z":
                                return TerminationResult(True, None, "terminated", time.monotonic() - start, "Terminated gracefully with SIGTERM (zombie)")
                        except Exception:
                            pass
                    time.sleep(0.05)
                except ProcessLookupError:
                    return TerminationResult(True, None, "terminated", time.monotonic() - start, "Terminated gracefully with SIGTERM")

            # Force SIGKILL if still running, re-checking identity to prevent TOCTOU races
            if expected_create_time_ns is not None and pidfd is None:
                cur_time = cls.get_creation_time(pid)
                if cur_time is None:
                    return TerminationResult(
                        success=False,
                        exit_code=None,
                        reason="identity_unknown",
                        duration_seconds=time.monotonic() - start,
                        detail=f"PID {pid} identity cannot be re-verified before SIGKILL; aborting destructive escalation",
                    )
                raw_jiffies = None
                stat_file = Path(f"/proc/{pid}/stat")
                if stat_file.exists():
                    try:
                        content = stat_file.read_text(encoding="ascii", errors="replace")
                        rparen = content.rfind(")")
                        if rparen != -1:
                            fields = content[rparen + 1:].split()
                            if len(fields) >= 20:
                                raw_jiffies = int(fields[19])
                    except Exception:
                        pass
                if not match_process_creation_time(cur_time, expected_create_time_ns, platform="posix", raw_source_val=raw_jiffies):
                    return TerminationResult(
                        success=False,
                        exit_code=None,
                        reason="identity_mismatch",
                        duration_seconds=time.monotonic() - start,
                        detail=f"PID {pid} was recycled before SIGKILL escalation",
                    )

            try:
                if pidfd is not None and hasattr(signal, "pidfd_send_signal"):
                    try:
                        signal.pidfd_send_signal(pidfd, signal.SIGKILL)
                    except Exception:
                        os.kill(pid, signal.SIGKILL)
                else:
                    os.kill(pid, signal.SIGKILL)

                time.sleep(0.1)
                try:
                    wpid, status = os.waitpid(pid, os.WNOHANG)
                    if wpid == pid:
                        exit_code = os.waitstatus_to_exitcode(status) if hasattr(os, "waitstatus_to_exitcode") else (status >> 8)
                        return TerminationResult(True, exit_code, "terminated", time.monotonic() - start, "Terminated forcefully with SIGKILL")
                except (ChildProcessError, OSError):
                    pass
                try:
                    os.kill(pid, 0)
                    stat_file = Path(f"/proc/{pid}/stat")
                    if stat_file.exists():
                        try:
                            content = stat_file.read_text(encoding="ascii", errors="replace")
                            rparen = content.rfind(")")
                            if rparen != -1 and content[rparen + 1:].split()[0] == "Z":
                                return TerminationResult(True, None, "terminated", time.monotonic() - start, "Terminated forcefully with SIGKILL (zombie)")
                        except Exception:
                            pass
                    return TerminationResult(False, None, "timeout", time.monotonic() - start, "Process required SIGKILL and may linger")
                except ProcessLookupError:
                    return TerminationResult(True, None, "terminated", time.monotonic() - start, "Terminated forcefully with SIGKILL")
            except ProcessLookupError:
                return TerminationResult(True, None, "terminated", time.monotonic() - start, "Terminated forcefully with SIGKILL")
        finally:
            if pidfd is not None:
                os.close(pidfd)

    @classmethod
    def terminate_process_group(cls, pgid: int, timeout_seconds: float = 5.0) -> TerminationResult:
        """Terminate an entire process group safely."""
        start = time.monotonic()
        if pgid <= 0 or os.name == "nt":
            return TerminationResult(False, None, "not_found", 0.0, "Invalid PGID")
        try:
            os.killpg(pgid, signal.SIGTERM)
        except ProcessLookupError:
            return TerminationResult(True, None, "not_found", time.monotonic() - start, "Process group does not exist")

        deadline = time.monotonic() + timeout_seconds
        while time.monotonic() < deadline:
            try:
                os.killpg(pgid, 0)
                time.sleep(0.05)
            except ProcessLookupError:
                return TerminationResult(True, None, "terminated", time.monotonic() - start, "Process group terminated with SIGTERM")

        try:
            os.killpg(pgid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        return TerminationResult(True, None, "terminated", time.monotonic() - start, "Process group terminated with SIGKILL")


# ---------------------------------------------------------------------------
# High-Level Safe Utilities & POSIX Resource Management
# ---------------------------------------------------------------------------

def _apply_posix_resource_limits(resource_limits: Optional[ResourceLimits]) -> None:
    """Apply POSIX resource limits (address space, CPU time, process limit) via setrlimit."""
    if not resource_limits or os.name == "nt":
        return
    try:
        import resource
    except ImportError:
        return

    if resource_limits.max_memory_bytes and resource_limits.max_memory_bytes > 0:
        try:
            resource.setrlimit(resource.RLIMIT_AS, (resource_limits.max_memory_bytes, resource_limits.max_memory_bytes))
        except (ValueError, OSError):
            pass
    if resource_limits.max_cpu_time_seconds and resource_limits.max_cpu_time_seconds > 0:
        try:
            cpu_s = max(1, int(resource_limits.max_cpu_time_seconds))
            resource.setrlimit(resource.RLIMIT_CPU, (cpu_s, cpu_s))
        except (ValueError, OSError):
            pass
    if resource_limits.max_processes and resource_limits.max_processes > 0:
        try:
            resource.setrlimit(resource.RLIMIT_NPROC, (resource_limits.max_processes, resource_limits.max_processes))
        except (ValueError, OSError):
            pass


class NativeWin32Process:
    """Minimal Popen-compatible process wrapper for Win32 processes launched with STARTUPINFOEX."""

    def __init__(
        self,
        h_process: int,
        h_thread: int,
        pid: int,
        stdin: Optional[Any] = None,
        stdout: Optional[Any] = None,
        stderr: Optional[Any] = None,
    ):
        self._handle = int(h_process)
        self._thread_handle = int(h_thread)
        self.pid = int(pid)
        self.stdin = stdin
        self.stdout = stdout
        self.stderr = stderr
        self.returncode: Optional[int] = None
        self._closed = False

    def poll(self) -> Optional[int]:
        if self.returncode is not None:
            return self.returncode
        if not self._handle:
            return None
        code = wintypes.DWORD()
        if kernel32.GetExitCodeProcess(self._handle, ctypes.byref(code)):
            if code.value != 259:  # STILL_ACTIVE
                self.returncode = code.value
                return self.returncode
        return None

    def wait(self, timeout: Optional[float] = None) -> int:
        if self.returncode is not None:
            return self.returncode
        timeout_ms = 0xFFFFFFFF if timeout is None else max(1, int(timeout * 1000))
        res = kernel32.WaitForSingleObject(self._handle, timeout_ms)
        if res == 0x00000102:  # WAIT_TIMEOUT
            raise subprocess.TimeoutExpired(cmd="native_win32", timeout=timeout)
        self.poll()
        return self.returncode if self.returncode is not None else 0

    def communicate(self, input: Optional[str] = None, timeout: Optional[float] = None) -> Tuple[str, str]:
        if input and self.stdin:
            try:
                self.stdin.write(input)
                self.stdin.flush()
                self.stdin.close()
            except Exception:
                pass
        self.wait(timeout=timeout)
        out = self.stdout.read() if self.stdout else ""
        err = self.stderr.read() if self.stderr else ""
        return out, err

    def terminate(self) -> None:
        if self._handle:
            kernel32.TerminateProcess(self._handle, 1)

    def kill(self) -> None:
        self.terminate()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        for stream in (self.stdin, self.stdout, self.stderr):
            if stream and not getattr(stream, "closed", True):
                try:
                    stream.close()
                except Exception:
                    pass
        if self._thread_handle:
            kernel32.CloseHandle(self._thread_handle)
            self._thread_handle = 0
        if self._handle:
            kernel32.CloseHandle(self._handle)
            self._handle = 0


# ---------------------------------------------------------------------------
# High-Level Safe Utilities
# ---------------------------------------------------------------------------

def safe_process_alive(pid: int, expected_create_time_ns: Optional[int] = None) -> bool:
    """Verify if a process is alive and matches the expected OS creation time without reaping."""
    if pid <= 0:
        return False
    if os.name == "nt":
        return WindowsProcessController.is_running(pid, expected_create_time_ns=expected_create_time_ns)
    else:
        return PosixProcessController.is_running(pid, expected_create_time_ns=expected_create_time_ns)


def safe_terminate_tree(
    target: Union[subprocess.Popen, SupervisedProcess, int],
    expected_create_time_ns: Optional[int] = None,
    timeout_seconds: float = 5.0,
) -> TerminationResult:
    """Safely terminate a process or tree, preventing PID recycling accidents."""
    if isinstance(target, SupervisedProcess):
        return target.terminate(timeout_seconds=timeout_seconds)

    pid = target.pid if isinstance(target, subprocess.Popen) else target
    if pid <= 0:
        return TerminationResult(False, None, "not_found", 0.0, "Invalid target")

    if os.name == "nt":
        start_time = time.monotonic()
        if expected_create_time_ns is not None:
            cur_time = WindowsProcessController.get_creation_time(pid)
            if cur_time is None:
                return TerminationResult(
                    success=False,
                    exit_code=None,
                    reason="identity_unknown",
                    duration_seconds=time.monotonic() - start_time,
                    detail=f"PID {pid} creation time cannot be verified; refusing destructive termination",
                )
            if not match_process_creation_time(cur_time, expected_create_time_ns, platform="nt"):
                return TerminationResult(
                    success=False,
                    exit_code=None,
                    reason="identity_mismatch",
                    duration_seconds=time.monotonic() - start_time,
                    detail=f"PID {pid} was recycled (expected={expected_create_time_ns}, actual={cur_time})",
                )

        # First enumerate child PIDs and capture their creation timestamps while parent is still open
        child_pids = WindowsProcessController.find_child_pids(pid)
        child_records = [
            (c_pid, WindowsProcessController.get_creation_time(c_pid))
            for c_pid in child_pids
        ]
        res = WindowsProcessController.terminate_by_handle(
            pid,
            expected_create_time_ns=expected_create_time_ns,
            timeout_seconds=timeout_seconds,
        )
        if not res.success:
            return res

        # Terminate any surviving children using verified creation times to prevent PID recycling accidents
        for c_pid, c_time in child_records:
            try:
                WindowsProcessController.terminate_by_handle(
                    c_pid,
                    expected_create_time_ns=c_time,
                    timeout_seconds=1.0,
                )
            except Exception:
                pass
        return res
    else:
        # On POSIX: verify identity FIRST before sending any signals to process group or leader
        start_time = time.monotonic()
        if expected_create_time_ns is not None:
            cur_time = PosixProcessController.get_creation_time(pid)
            if cur_time is None:
                return TerminationResult(
                    success=False,
                    exit_code=None,
                    reason="identity_unknown",
                    duration_seconds=time.monotonic() - start_time,
                    detail=f"PID {pid} creation time cannot be verified; refusing destructive termination",
                )
            raw_jiffies = None
            stat_file = Path(f"/proc/{pid}/stat")
            if stat_file.exists():
                try:
                    content = stat_file.read_text(encoding="ascii", errors="replace")
                    rparen = content.rfind(")")
                    if rparen != -1:
                        fields = content[rparen + 1:].split()
                        if len(fields) >= 20:
                            raw_jiffies = int(fields[19])
                except Exception:
                    pass
            if not match_process_creation_time(cur_time, expected_create_time_ns, platform="posix", raw_source_val=raw_jiffies):
                return TerminationResult(
                    success=False,
                    exit_code=None,
                    reason="identity_mismatch",
                    duration_seconds=time.monotonic() - start_time,
                    detail=f"PID {pid} was recycled",
                )

        # Identity verified: safely terminate process group then leader
        try:
            PosixProcessController.terminate_process_group(pid, timeout_seconds=timeout_seconds / 2)
        except Exception:
            pass
        return PosixProcessController.terminate_process(
            pid,
            expected_create_time_ns=expected_create_time_ns,
            timeout_seconds=timeout_seconds / 2,
        )


# ---------------------------------------------------------------------------
# Supervised Process and Supervisor
# ---------------------------------------------------------------------------

class SupervisedProcess:
    """A managed process instance with verified identity and Job Object protection."""

    def __init__(
        self,
        proc: Any,
        identity: ProcessIdentity,
        job_handle: Optional[int] = None,
        role: str = "worker",
        is_suspended: bool = False,
        sync_pipe_writer: Optional[int] = None,
    ):
        self.proc = proc
        self.identity = identity
        self.job_handle = job_handle
        self.role = role
        self.is_suspended = is_suspended
        self._sync_pipe_w = sync_pipe_writer
        self._closed = False

    @property
    def pid(self) -> int:
        return self.proc.pid

    @property
    def returncode(self) -> Optional[int]:
        return self.proc.returncode

    @property
    def stdout(self) -> Any:
        return self.proc.stdout

    @property
    def stderr(self) -> Any:
        return self.proc.stderr

    @property
    def stdin(self) -> Any:
        return self.proc.stdin

    def poll(self) -> Optional[int]:
        code = self.proc.poll()
        if code is not None and not self._closed:
            self.close()
        return code

    def wait(self, timeout: Optional[float] = None) -> int:
        try:
            code = self.proc.wait(timeout=timeout)
            return code
        finally:
            self.close()

    def communicate(
        self,
        input: Optional[str] = None,
        timeout: Optional[float] = None,
    ) -> Tuple[str, str]:
        try:
            return self.proc.communicate(input=input, timeout=timeout)
        finally:
            if self.proc.poll() is not None:
                self.close()

    def is_alive(self) -> bool:
        if self.proc.poll() is not None:
            return False
        alive = self.identity.is_alive()
        if not alive:
            try:
                self.proc.wait(timeout=0.05)
            except Exception:
                pass
        return alive

    def resume(self) -> bool:
        """Resume process from suspended two-phase start state after audit confirmation."""
        if not self.is_suspended:
            return True
        if os.name == "nt":
            h_proc = getattr(self.proc, "h_process", None) or getattr(self.proc, "_handle", None)
            if h_proc:
                res = WindowsProcessController.resume_process(h_proc)
                if res:
                    self.is_suspended = False
                return res
            return False
        else:
            if self._sync_pipe_w is not None:
                try:
                    os.write(self._sync_pipe_w, b"G")
                    os.close(self._sync_pipe_w)
                except Exception:
                    pass
                finally:
                    self._sync_pipe_w = None
                    self.is_suspended = False
            else:
                self.is_suspended = False
            return True

    def terminate(self, timeout_seconds: float = 5.0) -> TerminationResult:
        """Terminate this process and all descendants safely."""
        start = time.monotonic()
        if self._sync_pipe_w is not None:
            try:
                os.close(self._sync_pipe_w)
            except Exception:
                pass
            self._sync_pipe_w = None
        self.is_suspended = False
        if os.name == "nt":
            if self.job_handle:
                # Terminate all processes in the job atomically
                WindowsProcessController.terminate_job(self.job_handle)
                WindowsProcessController.close_handle(self.job_handle)
                self.job_handle = None
            res = WindowsProcessController.terminate_by_handle(
                self.pid,
                expected_create_time_ns=self.identity.create_time_ns,
                timeout_seconds=timeout_seconds,
            )
            try:
                self.proc.wait(timeout=0.1)
            except Exception:
                pass
            self.close()
            return res
        else:
            if self.role == "worker":
                try:
                    PosixProcessController.terminate_process_group(self.pid, timeout_seconds=timeout_seconds / 2)
                except Exception:
                    pass
            res = PosixProcessController.terminate_process(
                self.pid,
                expected_create_time_ns=self.identity.create_time_ns,
                timeout_seconds=timeout_seconds / 2 if self.role == "worker" else timeout_seconds,
            )
            try:
                self.proc.wait(timeout=0.1)
            except Exception:
                pass
            self.close()
            return res

    def close(self) -> None:
        """Clean up Win32 handles and process pipes."""
        if not self._closed:
            self._closed = True
            if self._sync_pipe_w is not None:
                try:
                    os.close(self._sync_pipe_w)
                except Exception:
                    pass
                self._sync_pipe_w = None
            for pipe in (self.proc.stdin, self.proc.stdout, self.proc.stderr):
                if pipe and not getattr(pipe, "closed", True):
                    try:
                        pipe.close()
                    except Exception:
                        pass
            if os.name == "nt" and self.job_handle:
                WindowsProcessController.close_handle(self.job_handle)
                self.job_handle = None

    def __enter__(self) -> SupervisedProcess:
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        if self.proc.poll() is None:
            self.terminate(timeout_seconds=2.0)
        self.close()


class ProcessSupervisor:
    """Spawns and supervises worker and coordinator processes."""

    @classmethod
    def capture_identity(cls, pid: int) -> ProcessIdentity:
        """Capture the stable identity of a newly started process."""
        now_iso = dt.datetime.now(dt.timezone.utc).isoformat()
        if os.name == "nt":
            create_ns = WindowsProcessController.get_creation_time(pid) or 0
            return ProcessIdentity(pid=pid, create_time_ns=create_ns, system="windows", start_iso=now_iso)
        else:
            create_ns = PosixProcessController.get_creation_time(pid) or int(time.time_ns())
            return ProcessIdentity(pid=pid, create_time_ns=create_ns, system="posix", start_iso=now_iso)

    @classmethod
    def spawn(
        cls,
        cmd: list[str],
        cwd: Optional[Union[str, Path]] = None,
        env: Optional[dict[str, str]] = None,
        stdin: Optional[Any] = None,
        stdout: Optional[Any] = None,
        stderr: Optional[Any] = None,
        role: str = "worker",
        use_job_object: bool = True,
        allowed_roots: Optional[Sequence[Union[str, Path]]] = None,
        resource_limits: Optional[ResourceLimits] = None,
        fs_sandbox: Optional[Any] = None,
        text: bool = True,
        encoding: str = "utf-8",
        errors: str = "replace",
        start_suspended: bool = False,
    ) -> SupervisedProcess:
        """Spawn a supervised process with fail-closed Job Object on Windows or session on POSIX.
        Enforces pre-execution containment, environment sanitization, authorized directory boundaries,
        and optional OS-level filesystem sandbox (Windows AppContainer, Linux Landlock, macOS Seatbelt).
        """
        # 1. Directory Canonicalization & Boundary Validation
        effective_cwd = cwd
        effective_allowed = list(allowed_roots) if allowed_roots else []
        if fs_sandbox is not None:
            effective_cwd = fs_sandbox.sandbox_root
            effective_allowed.append(fs_sandbox.sandbox_root)

        canon_cwd: Optional[str] = None
        if effective_cwd:
            resolved_cwd = Path(effective_cwd).resolve()
            if not resolved_cwd.is_dir():
                raise ValueError(f"Diretorio de trabalho nao existe: {resolved_cwd}")
            if effective_allowed:
                authorized = False
                for r in effective_allowed:
                    canon_root = Path(r).resolve()
                    try:
                        resolved_cwd.relative_to(canon_root)
                        authorized = True
                        break
                    except ValueError:
                        continue
                if not authorized:
                    from .human_workspace import HumanWorkspaceAccessDenied
                    raise HumanWorkspaceAccessDenied(
                        f"Acesso negado: diretorio de trabalho '{resolved_cwd}' fora das raizes autorizadas"
                    )
            canon_cwd = str(resolved_cwd)

        # 2. Strict Environment Sanitization: Coordinator secrets NEVER reach workers
        worker_env: dict[str, str]
        base_source = env if env is not None else os.environ
        worker_env = dict(base_source)

        if role == "worker":
            # Remove any sensitive coordinator or supervisor credentials
            for k in list(worker_env.keys()):
                kl = k.lower()
                if (
                    kl in SENSITIVE_COORDINATOR_VARS
                    or kl.startswith("ai_coordinator_supervisor_")
                    or "supervisor_secret" in kl
                    or "supervisor_key" in kl
                ):
                    del worker_env[k]
            worker_env["AI_COORDINATOR_ROLE"] = "worker"
        else:
            worker_env = dict(env) if env is not None else dict(os.environ)

        job_handle: Optional[int] = None
        creation_flags = 0

        if os.name == "nt":
            creation_flags |= subprocess.CREATE_NO_WINDOW
            if use_job_object and role == "worker":
                # Create Job Object BEFORE spawning the process (fail closed if OS rejects)
                job_handle = WindowsProcessController.create_job_object(
                    kill_on_close=True, resource_limits=resource_limits
                )
                if not job_handle:
                    raise RuntimeError("Falha na ativacao da sandbox: impossivel criar Job Object no sistema operacional")
                # Spawn process suspended to eliminate the race window before assignment
                creation_flags |= CREATE_SUSPENDED

        # 3. Windows AppContainer execution path
        if os.name == "nt" and fs_sandbox is not None and getattr(fs_sandbox, "windows_controller", None):
            class SECURITY_ATTRIBUTES(ctypes.Structure):
                _fields_ = [
                    ("nLength", wintypes.DWORD),
                    ("lpSecurityDescriptor", ctypes.c_void_p),
                    ("bInheritHandle", wintypes.BOOL),
                ]
            sa = SECURITY_ATTRIBUTES()
            sa.nLength = ctypes.sizeof(SECURITY_ATTRIBUTES)
            sa.bInheritHandle = True

            h_read_out, h_write_out = wintypes.HANDLE(), wintypes.HANDLE()
            h_read_err, h_write_err = wintypes.HANDLE(), wintypes.HANDLE()
            kernel32.CreatePipe(ctypes.byref(h_read_out), ctypes.byref(h_write_out), ctypes.byref(sa), 0)
            kernel32.SetHandleInformation(h_read_out, 1, 0)
            kernel32.CreatePipe(ctypes.byref(h_read_err), ctypes.byref(h_write_err), ctypes.byref(sa), 0)
            kernel32.SetHandleInformation(h_read_err, 1, 0)

            h_read_in, h_write_in = wintypes.HANDLE(), wintypes.HANDLE()
            if stdin == subprocess.PIPE or stdin is not None:
                kernel32.CreatePipe(ctypes.byref(h_read_in), ctypes.byref(h_write_in), ctypes.byref(sa), 0)
                kernel32.SetHandleInformation(h_write_in, 1, 0)

            inherited_handles = [h_write_out, h_write_err]
            if h_read_in.value:
                inherited_handles.append(h_read_in)

            win_ctrl = fs_sandbox.windows_controller
            si, attr_list = win_ctrl.build_startupinfo(inherited_handles=inherited_handles)

            si.StartupInfo.dwFlags |= 0x00000100  # STARTF_USESTDHANDLES
            si.StartupInfo.hStdOutput = h_write_out
            si.StartupInfo.hStdError = h_write_err
            if h_read_in.value:
                si.StartupInfo.hStdInput = h_read_in

            from .fs_sandbox import (
                PROCESS_INFORMATION,
                EXTENDED_STARTUPINFO_PRESENT,
                CREATE_UNICODE_ENVIRONMENT,
                build_win32_unicode_environment,
            )
            pi = PROCESS_INFORMATION()
            flags = EXTENDED_STARTUPINFO_PRESENT | creation_flags | CREATE_UNICODE_ENVIRONMENT
            cmd_line = subprocess.list2cmdline(cmd) if isinstance(cmd, list) else str(cmd)
            env_buf = build_win32_unicode_environment(worker_env)

            ok = kernel32.CreateProcessW(
                None, cmd_line, None, None, True,
                flags, ctypes.byref(env_buf), canon_cwd,
                ctypes.byref(si.StartupInfo), ctypes.byref(pi),
            )
            # Close child-side pipe handles in supervisor parent
            kernel32.CloseHandle(h_write_out)
            kernel32.CloseHandle(h_write_err)
            if h_read_in.value:
                kernel32.CloseHandle(h_read_in)

            if not ok:
                kernel32.CloseHandle(h_read_out)
                kernel32.CloseHandle(h_read_err)
                if h_write_in.value:
                    kernel32.CloseHandle(h_write_in)
                if job_handle:
                    WindowsProcessController.close_handle(job_handle)
                from .fs_sandbox import FileSandboxSecurityError
                raise FileSandboxSecurityError(
                    f"Falha ao iniciar processo em AppContainer (CreateProcessW={kernel32.GetLastError()})"
                )

            # Assign to Job Object before resuming
            if job_handle:
                assigned = WindowsProcessController.assign_to_job(job_handle, pi.dwProcessId, proc_handle=pi.hProcess)
                if not assigned:
                    kernel32.TerminateProcess(pi.hProcess, 1)
                    kernel32.CloseHandle(pi.hProcess)
                    kernel32.CloseHandle(pi.hThread)
                    WindowsProcessController.close_handle(job_handle)
                    raise RuntimeError(f"Falha ao vincular processo AppContainer {pi.dwProcessId} ao Job Object")

                if not start_suspended:
                    resumed = WindowsProcessController.resume_process(pi.hProcess)
                    if not resumed:
                        kernel32.TerminateProcess(pi.hProcess, 1)
                        kernel32.CloseHandle(pi.hProcess)
                        kernel32.CloseHandle(pi.hThread)
                        WindowsProcessController.close_handle(job_handle)
                        raise RuntimeError(f"Falha ao resumir processo AppContainer {pi.dwProcessId}")

            import msvcrt
            fd_out = msvcrt.open_osfhandle(h_read_out.value, os.O_RDONLY)
            fd_err = msvcrt.open_osfhandle(h_read_err.value, os.O_RDONLY)
            stdout_stream = os.fdopen(fd_out, "r", encoding=encoding, errors=errors)
            stderr_stream = os.fdopen(fd_err, "r", encoding=encoding, errors=errors)

            stdin_stream = None
            if h_write_in.value:
                fd_in = msvcrt.open_osfhandle(h_write_in.value, os.O_WRONLY)
                stdin_stream = os.fdopen(fd_in, "w", encoding=encoding, errors=errors)

            native_proc = NativeWin32Process(
                h_process=pi.hProcess,
                h_thread=pi.hThread,
                pid=pi.dwProcessId,
                stdin=stdin_stream,
                stdout=stdout_stream,
                stderr=stderr_stream,
            )
            identity = cls.capture_identity(pi.dwProcessId)
            return SupervisedProcess(
                proc=native_proc,
                identity=identity,
                job_handle=job_handle,
                role=role,
                is_suspended=start_suspended,
            )

        # 4. Standard Popen Path (with POSIX limits and Landlock / Seatbelt integration)
        actual_cmd = list(cmd)
        if os.name != "nt" and fs_sandbox is not None and sys.platform == "darwin":
            from .fs_sandbox import MacOsSeatbeltController
            if MacOsSeatbeltController.is_available():
                profile_str = MacOsSeatbeltController.build_profile(
                    fs_sandbox.sandbox_root,
                    fs_sandbox.coordinator_private_dir,
                    fs_sandbox.config.allowed_read_roots,
                )
                actual_cmd = ["/usr/bin/sandbox-exec", "-p", profile_str, *actual_cmd]

        def _posix_worker_preexec() -> None:
            _apply_posix_resource_limits(resource_limits)
            if fs_sandbox is not None and sys.platform.startswith("linux"):
                from .fs_sandbox import LinuxLandlockController
                if LinuxLandlockController.is_available():
                    landlock_fn = LinuxLandlockController.get_preexec_fn(
                        fs_sandbox.sandbox_root,
                        fs_sandbox.config.allowed_read_roots,
                    )
                    landlock_fn()

        kwargs: dict[str, Any] = {
            "cwd": canon_cwd,
            "env": worker_env,
            "stdin": stdin,
            "stdout": stdout,
            "stderr": stderr,
            "text": text,
            "encoding": encoding,
            "errors": errors,
            "close_fds": True,
        }
        if os.name == "nt":
            kwargs["creationflags"] = creation_flags
        else:
            if role == "worker":
                kwargs["start_new_session"] = True
                kwargs["preexec_fn"] = _posix_worker_preexec

        sync_pipe_w: Optional[int] = None
        r_fd: Optional[int] = None
        if os.name != "nt" and start_suspended and role == "worker":
            r_fd, w_fd = os.pipe()
            sync_pipe_w = w_fd
            if "pass_fds" in kwargs:
                kwargs["pass_fds"] = tuple(set(kwargs["pass_fds"]) | {r_fd})
            else:
                kwargs["pass_fds"] = (r_fd,)
            trampoline_code = (
                "import os, sys\n"
                "fd = int(sys.argv[1])\n"
                "token = os.read(fd, 1)\n"
                "os.close(fd)\n"
                "if token != b'G':\n"
                "    sys.exit(1)\n"
                "os.execvp(sys.argv[2], sys.argv[2:])\n"
            )
            actual_cmd = [sys.executable, "-I", "-S", "-c", trampoline_code, str(r_fd), *actual_cmd]

        proc = subprocess.Popen(actual_cmd, **kwargs)

        if r_fd is not None:
            try:
                os.close(r_fd)
            except Exception:
                pass

        if os.name == "nt" and job_handle:
            proc_handle = getattr(proc, "_handle", None)
            assigned = WindowsProcessController.assign_to_job(job_handle, proc.pid, proc_handle=proc_handle)
            if not assigned:
                if proc_handle:
                    kernel32.TerminateProcess(proc_handle, 1)
                else:
                    proc.kill()
                WindowsProcessController.close_handle(job_handle)
                raise RuntimeError(f"Falha na ativacao da sandbox: falha ao vincular processo {proc.pid} ao Job Object")

            if not start_suspended:
                resumed = WindowsProcessController.resume_process(proc_handle)
                if not resumed:
                    if proc_handle:
                        kernel32.TerminateProcess(proc_handle, 1)
                    WindowsProcessController.close_handle(job_handle)
                    raise RuntimeError(f"Falha ao resumir processo {proc.pid} apos vinculacao a sandbox")

        identity = cls.capture_identity(proc.pid)
        return SupervisedProcess(
            proc=proc,
            identity=identity,
            job_handle=job_handle,
            role=role,
            is_suspended=start_suspended,
            sync_pipe_writer=sync_pipe_w,
        )
