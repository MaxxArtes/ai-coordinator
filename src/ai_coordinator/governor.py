"""Emergency Resource Governor & Cascade Guard for AI Coordinator Core.

Provides machine-wide resource monitoring (zero external dependencies),
configurable CPU/RAM reserves (default 10% free each), hysteresis-based
backpressure bands, atomic shared admission across governed sessions via
SQLite, abandoned-lease recovery, and cascade protection.

Clearly distinguishes OS-enforced limits on governed process trees (e.g.
Win32 Job Objects) from observed external machine load outside Coordinator
authority.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, replace
import ctypes
import datetime as dt
import json
import math
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import time
from typing import Any, Callable, Dict, Optional, Tuple
import uuid

from .governor_guard import GovernorWideningRefused, enforce_widening_authority, widening_keys  # noqa: F401
from .os_pressure import OsPressureSnapshot, PressureThresholds, assess_os_pressure, probe_os_pressure
from .process import ProcessSupervisor, WindowsProcessController, query_job_cpu_rate, safe_process_alive
from .telemetry import MetricProvenance

if os.name == "nt":
    import ctypes.wintypes as wintypes

    class _MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [
            ("dwLength", wintypes.DWORD),
            ("dwMemoryLoad", wintypes.DWORD),
            ("ullTotalPhys", ctypes.c_uint64),
            ("ullAvailPhys", ctypes.c_uint64),
            ("ullTotalPageFile", ctypes.c_uint64),
            ("ullAvailPageFile", ctypes.c_uint64),
            ("ullTotalVirtual", ctypes.c_uint64),
            ("ullAvailVirtual", ctypes.c_uint64),
            ("ullAvailExtendedVirtual", ctypes.c_uint64),
        ]

    class _FILETIME(ctypes.Structure):
        _fields_ = [
            ("dwLowDateTime", wintypes.DWORD),
            ("dwHighDateTime", wintypes.DWORD),
        ]

    _kernel32 = ctypes.windll.kernel32

    # Private binding with a declared prototype, so setting argtypes here never
    # changes the shared ctypes.windll.kernel32 function other modules call.
    _memstat_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _memstat_k32.GlobalMemoryStatusEx.argtypes = [ctypes.POINTER(_MEMORYSTATUSEX)]
    _memstat_k32.GlobalMemoryStatusEx.restype = wintypes.BOOL


class ResourceGovernorError(ValueError):
    """Raised when admission is denied due to resource saturation or cascade limits."""

    def __init__(self, reason: str, message: str, snapshot: Optional[Dict[str, Any]] = None):
        super().__init__(message)
        self.reason = reason
        self.snapshot = snapshot or {}
        # 'denied' event row still to be written by acquire_lease (see _record_denial).
        self.denied_event: Optional[Tuple[Any, ...]] = None
        # Admission self-timing filled in by acquire_lease (see ADMISSION_TIMING_KEYS).
        self.timing: Dict[str, Any] = {}


# Admission self-timing. Each value is wall time in milliseconds measured with
# time.perf_counter by the governor around its own phases; a phase that did not
# run (or whose lock belongs to the caller's transaction) stays None, never 0.
# It is returned to the caller only and never written to the shared DB.
#   admission_ms          whole acquire_lease call, refusal path included
#   lock_wait_ms          time BEGIN IMMEDIATE blocked before the write lock was granted
#   lock_hold_ms          time inside BEGIN IMMEDIATE, until COMMIT (or the denial commit)
#                         (both summed over the two passes of a re-probed admission)
#   system_probe_ms       the CPU/RAM/disk probe call (probe_fn) under the lock
#   os_pressure_probe_ms  the consultative OS pressure probe call
#   telemetry_reprobe_ms  the bounded re-probe after an unknown CPU/RAM reading,
#                         pauses included, run outside the write lock when the
#                         admission owns it (None when no re-probe ran)
ADMISSION_TIMING_KEYS: Tuple[str, ...] = (
    "admission_ms", "lock_wait_ms", "lock_hold_ms", "system_probe_ms", "os_pressure_probe_ms",
    "telemetry_reprobe_ms",
)
ADMISSION_TIMING_SOURCE = "time.perf_counter"


def _elapsed_ms(t0: float) -> float:
    return round((time.perf_counter() - t0) * 1000.0, 3)


def _add_ms(total: Optional[float], t0: float, t1: Optional[float] = None) -> float:
    """total (None counts as 0) plus the ms from t0 to t1 (default now), for phases run more than once."""
    end = time.perf_counter() if t1 is None else t1
    return round((total or 0.0) + (end - t0) * 1000.0, 3)


class SaturationBand:
    NORMAL = "normal"          # < 75%
    ELEVATED = "elevated"      # 75% - 85%
    RESTRICTED = "restricted"  # 85% - 90%
    CRITICAL = "critical"      # 90% - 95%
    EMERGENCY = "emergency"    # >= 95% or reserve breached


# cpu_used_pct or ram_used_pct at or above this is the EMERGENCY band whatever
# the configured reserves (classify_saturation_band). Named so offline budget
# ceilings read the same value instead of repeating the literal.
EMERGENCY_USED_PCT = 95.0


@dataclass(frozen=True)
class SystemSnapshot:
    """Observed machine-wide resource utilization (governed + external).

    A reading the probe could not take is None, never 0: CPU None with
    cpu_source "unavailable;<reason>", RAM None (ram_* all None) with
    ram_source "unavailable;<reason>", disk None with disk_source
    "unavailable;<reason>". A 0 here is a real reading.
    """

    cpu_used_pct: Optional[float]
    cpu_free_pct: Optional[float]
    ram_used_pct: Optional[float]
    ram_free_pct: Optional[float]
    ram_total_mb: Optional[int]
    ram_avail_mb: Optional[int]
    disk_free_gb: Optional[float]
    disk_used_pct: Optional[float]
    observed_at: str
    probe_duration_ms: float
    platform: str = "windows" if os.name == "nt" else "posix"
    authority_scope: str = "governed_processes_only"
    cpu_source: str = "unknown"
    # Where ram_* and disk_* came from, as cpu_source does for cpu_*. A failed
    # probe returns None and says why here with "unavailable;<reason>";
    # "unknown" means the snapshot was built without a probe (test doubles,
    # older callers), whose numbers are taken as given. See provenance_of and
    # cpu_reading/ram_reading.
    ram_source: str = "unknown"
    disk_source: str = "unknown"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class GovernorConfig:
    """Configurable reserves and cascade limits."""

    min_free_cpu_pct: float = 10.0
    min_free_ram_pct: float = 10.0
    max_global_concurrent: int = 4
    max_delegation_depth: int = 3
    max_delegations_per_window: int = 12
    rate_window_seconds: float = 60.0
    lease_ttl_seconds: float = 300.0
    worker_max_subprocesses: int = 16
    # ActiveProcessLimit of the interactive client Job started by "launch" (role
    # coordinator). Workers and "exec" keep worker_max_subprocesses.
    coordinator_max_subprocesses: int = 64
    worker_cpu_cap_pct: Optional[float] = 75.0
    hysteresis_margin_pct: float = 5.0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# Upper bound for coordinator_max_subprocesses. The interactive coordinator runs
# test suites, Git Bash forks and tool servers, so it needs headroom above the
# worker budget, but the Job limit must stay a runaway (fork storm) guard rather
# than an effectively unlimited value; 1024 live processes in one session is
# already far beyond normal use.
COORDINATOR_MAX_SUBPROCESSES_CEILING = 1024

# Config columns added after the first public schema, applied with ALTER TABLE
# ADD COLUMN on existing machine-shared databases (see _migrate_additive_config_columns).
_ADDITIVE_CONFIG_COLUMNS: Tuple[Tuple[str, str], ...] = (
    ("coordinator_max_subprocesses", "INTEGER NOT NULL DEFAULT 64"),
)

# Event types accepted by ResourceGovernor.record_diagnostic_event.
DIAGNOSTIC_EVENT_TYPES = frozenset({"job_process_limit", "job_process_limit_degraded"})

# resource_governor_events.cpu_used_pct/ram_used_pct are REAL NOT NULL and older
# runtimes read them, so the schema stays as is: a reading that is unknown (probe
# failed, CPU source "unavailable;...", RAM total 0) is stored as this sentinel,
# never a valid percentage. Every row this runtime writes follows the rule
# ('acquired', 'denied', 'os_pressure_advisory' and the diagnostic rows, whose
# JSON detail also carries "cpu_used_pct": null / "ram_used_pct": null plus
# "probe_error"). Admission never reads these columns, so no decision changes.
# Older runtimes sharing the DB may still write an unknown reading as 0.
UNKNOWN_SAMPLE_PCT = -1.0
_UNKNOWN_SAMPLE_KEYS = ("cpu_used_pct", "ram_used_pct", "probe_error")

# SystemSnapshot.cpu_source values that are instantaneous native measurements;
# anything else (loadavg_estimate;..., unavailable;..., unknown) is not.
NATIVE_CPU_SOURCES = frozenset({"GetSystemTimes", "proc_stat", "host_processor_info"})
# SystemSnapshot.ram_source / disk_source values that are direct OS readings.
NATIVE_RAM_SOURCES = frozenset({"GlobalMemoryStatusEx", "/proc/meminfo", "vm_stat"})
NATIVE_DISK_SOURCES = frozenset({"shutil.disk_usage"})
_MEASURED_SOURCES = NATIVE_CPU_SOURCES | NATIVE_RAM_SOURCES | NATIVE_DISK_SOURCES


def provenance_of(source: Optional[str]) -> str:
    """Map a SystemSnapshot *_source label onto telemetry.MetricProvenance. Pure.

    A source is "<head>[;<qualifier>...]":
      measured   head is a native source above and no qualifier ends in "_estimate"
      estimated  head ends in "_estimate" (loadavg_estimate;...) or a native head
                 carries an "_estimate" qualifier (/proc/meminfo;MemFree_estimate)
      unknown    "unavailable;...", "unknown", empty or None, and any label this
                 table does not know (never promoted to measured)
    Labelling only: no admission decision, band or reserve reads it.
    """
    text = source.strip() if isinstance(source, str) else ""
    head, _, rest = text.partition(";")
    if not head or head in ("unavailable", "unknown"):
        return MetricProvenance.UNKNOWN
    if head.endswith("_estimate"):
        return MetricProvenance.ESTIMATED
    if head in _MEASURED_SOURCES:
        if any(part.endswith("_estimate") for part in rest.split(";")):
            return MetricProvenance.ESTIMATED
        return MetricProvenance.MEASURED
    return MetricProvenance.UNKNOWN


def snapshot_provenance(snap: Any) -> Dict[str, str]:
    """{cpu,ram,disk}_provenance of one probe result, from its *_source labels.

    getattr keeps probe_fn doubles without the newer fields working: a missing
    label is unknown provenance, never measured.
    """
    return {
        "cpu_provenance": provenance_of(getattr(snap, "cpu_source", None)),
        "ram_provenance": provenance_of(getattr(snap, "ram_source", None)),
        "disk_provenance": provenance_of(getattr(snap, "disk_source", None)),
    }


def _is_reading(value: Any) -> bool:
    """A finite number (bool excluded): the only thing a decision may read as a reading."""
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


# Reading kinds returned by cpu_reading / ram_reading.
#   native    a native source (NATIVE_CPU_SOURCES / NATIVE_RAM_SOURCES)
#   estimate  CPU from loadavg ("loadavg_estimate;..."): never a precise percentage
#   given     snapshot built without a probe (source label "unknown": test doubles,
#             older probe_fn callers); its numbers are taken as given, as before.
#             probe_system_snapshot always labels, so production never yields it.
#   unknown   "unavailable;...", a missing/invalid number, or a label this table
#             does not know (never promoted to a reading)
READING_NATIVE = "native"
READING_ESTIMATE = "estimate"
READING_GIVEN = "given"
READING_UNKNOWN = "unknown"


def _source_head(source: Any) -> str:
    return (source.strip() if isinstance(source, str) else "").partition(";")[0].strip() or "unknown"


def cpu_reading(snap: Any) -> Tuple[Optional[float], str]:
    """(cpu_used_pct or None, reading kind) of one probe result. Pure."""
    head = _source_head(getattr(snap, "cpu_source", None))
    value = getattr(snap, "cpu_used_pct", None)
    if head == "unavailable" or not _is_reading(value):
        return None, READING_UNKNOWN
    if head.endswith("_estimate"):
        return float(value), READING_ESTIMATE
    if head in NATIVE_CPU_SOURCES:
        return float(value), READING_NATIVE
    if head == "unknown":
        return float(value), READING_GIVEN
    return None, READING_UNKNOWN


def ram_reading(snap: Any) -> Tuple[Optional[float], Optional[int], Optional[int], str]:
    """(ram_used_pct, ram_total_mb, ram_avail_mb, reading kind) of one probe result. Pure.

    RAM is unknown when its label is "unavailable;...", the total is not a
    positive number, or used/available are not readings; then all three are
    None. "/proc/meminfo;MemFree_estimate" counts as native: MemFree understates
    what is available, so it can only make a decision stricter.
    """
    head = _source_head(getattr(snap, "ram_source", None))
    used = getattr(snap, "ram_used_pct", None)
    total = getattr(snap, "ram_total_mb", None)
    avail = getattr(snap, "ram_avail_mb", None)
    if (head == "unavailable" or not _is_reading(used) or not _is_reading(total) or total <= 0
            or not _is_reading(avail) or avail < 0):
        return None, None, None, READING_UNKNOWN
    if head in NATIVE_RAM_SOURCES:
        kind = READING_NATIVE
    elif head == "unknown":
        kind = READING_GIVEN
    else:
        return None, None, None, READING_UNKNOWN
    return float(used), int(total), int(avail), kind


def _known_sample(snap: Any) -> Tuple[Optional[float], Optional[float], list]:
    """(cpu_used_pct or None, ram_used_pct or None, problems) of one probe result.

    The probe does not raise on failure: it returns None with an
    "unavailable;..." label (older runtimes and test doubles: labelled zeros,
    RAM with ram_total_mb=0). Those are unknown, not 0. A loadavg estimate is
    kept as its value; the detail and the denial text carry its label.
    """
    problems = []
    cpu_used, cpu_kind = cpu_reading(snap)
    if cpu_kind == READING_UNKNOWN:
        problems.append(f"cpu_source={getattr(snap, 'cpu_source', None)}")
    ram_used, _, _, ram_kind = ram_reading(snap)
    if ram_kind == READING_UNKNOWN:
        ram_source = str(getattr(snap, "ram_source", "") or "")
        total = getattr(snap, "ram_total_mb", None)
        if ram_source.startswith("unavailable"):
            problems.append(f"ram_source={ram_source}")
        elif not _is_reading(total) or total <= 0:
            problems.append(f"ram_total_mb={total}")
        else:
            problems.append(f"ram_source={ram_source or None}")
    return cpu_used, ram_used, problems


def _stored_pct(value: Optional[float]) -> float:
    return UNKNOWN_SAMPLE_PCT if value is None else value


def _reserve_met(free_pct: Optional[float], reserve_pct: float) -> Optional[bool]:
    return None if free_pct is None else free_pct >= reserve_pct


def _pct_text(value: Optional[float]) -> str:
    """User-facing percentage; an unknown reading is named, never printed as 0 or None."""
    return "desconhecida" if value is None else f"{value}%"


def _now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _filetime_to_int(ft: Any) -> int:
    return (int(ft.dwHighDateTime) << 32) + int(ft.dwLowDateTime)


def _sample_windows_cpu_detailed(sample_seconds: float = 0.2) -> Tuple[Optional[float], str]:
    idle1, kern1, user1 = _FILETIME(), _FILETIME(), _FILETIME()
    if not _kernel32.GetSystemTimes(ctypes.byref(idle1), ctypes.byref(kern1), ctypes.byref(user1)):
        return None, "unavailable;GetSystemTimes_failed"
    time.sleep(max(0.05, sample_seconds))
    idle2, kern2, user2 = _FILETIME(), _FILETIME(), _FILETIME()
    if not _kernel32.GetSystemTimes(ctypes.byref(idle2), ctypes.byref(kern2), ctypes.byref(user2)):
        return None, "unavailable;GetSystemTimes_failed"
    d_idle = _filetime_to_int(idle2) - _filetime_to_int(idle1)
    d_kern = _filetime_to_int(kern2) - _filetime_to_int(kern1)
    d_user = _filetime_to_int(user2) - _filetime_to_int(user1)
    total = d_kern + d_user
    if total <= 0:
        return None, "unavailable;GetSystemTimes_no_delta"
    busy = max(0, total - d_idle)
    return round(min(100.0, max(0.0, (busy / total) * 100.0)), 2), "GetSystemTimes"


def _sample_windows_cpu(sample_seconds: float = 0.2) -> Optional[float]:
    return _sample_windows_cpu_detailed(sample_seconds)[0]


# Darwin: host_processor_info(PROCESSOR_CPU_LOAD_INFO) returns cumulative
# per-CPU ticks (user, system, idle, nice), so two reads give instantaneous
# machine-wide CPU. host_statistics(HOST_CPU_LOAD_INFO) is not used: xnu
# rate-limits it for non-platform binaries (python.org, Homebrew) to 2..10
# calls per second machine-wide and then silently returns the cached previous
# answer, so a second probe in the same second saw a zero delta and fell back
# to the loadavg estimate. host_processor_info is not rate-limited.
_DARWIN_PROCESSOR_CPU_LOAD_INFO = 2
_DARWIN_CPU_STATE_MAX = 4  # user, system, idle, nice
_DARWIN_CPU_STATE_IDLE = 2
_DARWIN_LIBSYSTEM_PATH = "/usr/lib/libSystem.B.dylib"
_darwin_host_handles: Optional[Tuple[Any, int, int]] = None


def _darwin_host_cpu_handles() -> Tuple[Any, int, int]:
    """Load libSystem once with explicit prototypes; cache (lib, host port, task port).

    Caching the host port avoids leaking a send right per sample. A concurrent
    first call can at worst resolve the same host port twice, which is harmless.
    """
    global _darwin_host_handles
    if _darwin_host_handles is None:
        lib = ctypes.CDLL(_DARWIN_LIBSYSTEM_PATH, use_errno=True)
        lib.mach_host_self.argtypes = []
        lib.mach_host_self.restype = ctypes.c_uint32  # host_t (mach_port_t)
        lib.host_processor_info.argtypes = [
            ctypes.c_uint32,                                   # host_t
            ctypes.c_int,                                      # processor_flavor_t
            ctypes.POINTER(ctypes.c_uint32),                   # natural_t *out_processor_count
            ctypes.POINTER(ctypes.POINTER(ctypes.c_int32)),    # processor_info_array_t *
            ctypes.POINTER(ctypes.c_uint32),                   # mach_msg_type_number_t *
        ]
        lib.host_processor_info.restype = ctypes.c_int         # kern_return_t
        lib.vm_deallocate.argtypes = [
            ctypes.c_uint32,                                   # vm_map_t (mach_port_t)
            ctypes.c_size_t,                                   # vm_address_t (uintptr_t)
            ctypes.c_size_t,                                   # vm_size_t
        ]
        lib.vm_deallocate.restype = ctypes.c_int
        # mach_task_self() is a macro over this exported global.
        task = int(ctypes.c_uint32.in_dll(lib, "mach_task_self_").value)
        host = int(lib.mach_host_self())
        if host == 0 or task == 0:
            raise OSError("mach_host_self/mach_task_self_ returned MACH_PORT_NULL")
        _darwin_host_handles = (lib, host, task)
    return _darwin_host_handles


def _read_darwin_cpu_ticks() -> Tuple[Tuple[int, int, int, int], ...]:
    """Per-CPU (user, system, idle, nice) tick counters, as unsigned 32-bit values."""
    lib, host, task = _darwin_host_cpu_handles()
    cpu_count = ctypes.c_uint32(0)
    info = ctypes.POINTER(ctypes.c_int32)()
    info_count = ctypes.c_uint32(0)
    rc = lib.host_processor_info(
        host, _DARWIN_PROCESSOR_CPU_LOAD_INFO, ctypes.byref(cpu_count), ctypes.byref(info), ctypes.byref(info_count)
    )
    if rc != 0:
        raise OSError(f"host_processor_info kern_return={rc}")
    if not info:
        raise OSError("host_processor_info returned no array")
    try:
        cpus, values = int(cpu_count.value), int(info_count.value)
        if cpus <= 0 or values != cpus * _DARWIN_CPU_STATE_MAX:
            # Fewer states than (user, system, idle, nice) per CPU would read past the array.
            raise OSError(f"host_processor_info cpus={cpus} count={values}, expected {_DARWIN_CPU_STATE_MAX} per cpu")
        return tuple(
            tuple(int(info[cpu * _DARWIN_CPU_STATE_MAX + state]) & 0xFFFFFFFF for state in range(_DARWIN_CPU_STATE_MAX))
            for cpu in range(cpus)
        )
    finally:
        # The array is out-of-line memory mapped into this task by the kernel.
        lib.vm_deallocate(
            task, ctypes.cast(info, ctypes.c_void_p).value, int(info_count.value) * ctypes.sizeof(ctypes.c_int32)
        )


def _sample_darwin_cpu(sample_seconds: float) -> float:
    first = _read_darwin_cpu_ticks()
    time.sleep(max(0.02, sample_seconds))
    second = _read_darwin_cpu_ticks()
    if len(first) != len(second):
        raise OSError(f"host_processor_info cpu count changed {len(first)} -> {len(second)}")
    dtot = didle = 0
    for before, after in zip(first, second):
        # natural_t counters are 32-bit and may wrap; take each delta modulo 2**32.
        deltas = [(b - a) % (1 << 32) for a, b in zip(before, after)]
        dtot += sum(deltas)
        didle += deltas[_DARWIN_CPU_STATE_IDLE]
    if dtot <= 0:
        raise OSError("host_processor_info reported no tick delta")
    return round(min(100.0, max(0.0, ((dtot - didle) / dtot) * 100.0)), 2)


def _sample_posix_cpu_detailed(sample_seconds: float = 0.12) -> Tuple[Optional[float], str]:
    """Return (cpu_used_pct, source). Fallbacks are labelled, never silent; no source is (None, "unavailable;...")."""
    stat_path = Path("/proc/stat")
    if stat_path.is_file():
        def _read_cpu() -> Tuple[int, int]:
            line = stat_path.read_text(encoding="utf-8").splitlines()[0]
            parts = [int(x) for x in line.split()[1:]]
            idle = parts[3] + (parts[4] if len(parts) > 4 else 0)
            return idle, sum(parts)

        idle1, tot1 = _read_cpu()
        time.sleep(max(0.02, sample_seconds))
        idle2, tot2 = _read_cpu()
        dtot = tot2 - tot1
        if dtot > 0:
            return round(min(100.0, max(0.0, ((dtot - (idle2 - idle1)) / dtot) * 100.0)), 2), "proc_stat"
    fallback_reason = ""
    if sys.platform == "darwin":
        try:
            return _sample_darwin_cpu(sample_seconds), "host_processor_info"
        except Exception as exc:  # labelled below; never silently swallowed
            fallback_reason = f";host_processor_info_error={type(exc).__name__}: {exc}"[:240]
    try:
        load1 = os.getloadavg()[0]
        cores = os.cpu_count() or 1
        return round(min(100.0, max(0.0, (load1 / cores) * 100.0)), 2), "loadavg_estimate" + fallback_reason
    except Exception as exc:
        return None, f"unavailable;loadavg_error={type(exc).__name__}" + fallback_reason


def _sample_posix_cpu(sample_seconds: float = 0.12) -> Optional[float]:
    return _sample_posix_cpu_detailed(sample_seconds)[0]


_MEMINFO_PATH = Path("/proc/meminfo")


def _sample_windows_memory() -> Tuple[int, int, float]:
    """(total_mb, avail_mb, used_pct) from GlobalMemoryStatusEx; OSError names the failure."""
    mem = _MEMORYSTATUSEX(dwLength=ctypes.sizeof(_MEMORYSTATUSEX))
    if not _memstat_k32.GlobalMemoryStatusEx(ctypes.byref(mem)):
        raise OSError(f"GlobalMemoryStatusEx_failed;winerror={ctypes.get_last_error()}")
    if mem.ullTotalPhys <= 0:
        raise OSError("GlobalMemoryStatusEx_zero_total")
    total_mb = int(mem.ullTotalPhys // (1024 * 1024))
    avail_mb = int(mem.ullAvailPhys // (1024 * 1024))
    used_pct = round(100.0 * (1.0 - (mem.ullAvailPhys / mem.ullTotalPhys)), 2)
    return total_mb, avail_mb, used_pct


def _sample_darwin_memory() -> Tuple[int, int, float]:
    """(total_mb, avail_mb, used_pct) from sysctl hw.memsize and vm_stat; raises on failure."""
    total_bytes = int(subprocess.check_output(["sysctl", "-n", "hw.memsize"], text=True, timeout=2).strip())
    vm_out = subprocess.check_output(["vm_stat"], text=True, timeout=2)
    page_size = 4096
    pages: Dict[str, int] = {}
    for line in vm_out.splitlines():
        if "page size of" in line:
            for tok in line.split():
                if tok.isdigit():
                    page_size = int(tok)
                    break
        elif ":" in line:
            k, v = line.split(":", 1)
            num = v.strip().rstrip(".")
            if num.isdigit():
                pages[k.strip()] = int(num)
    free_pages = (
        pages.get("Pages free", 0)
        + pages.get("Pages inactive", 0)
        + pages.get("Pages speculative", 0)
    )
    avail_bytes = free_pages * page_size
    total_mb = total_bytes // (1024 * 1024)
    avail_mb = min(total_mb, avail_bytes // (1024 * 1024))
    used_pct = round(100.0 * (1.0 - (avail_mb / total_mb)), 2) if total_mb > 0 else 0.0
    return total_mb, avail_mb, max(0.0, min(100.0, used_pct))


def _sample_memory_detailed() -> Tuple[Optional[int], Optional[int], Optional[float], str]:
    """Return (total_mb, avail_mb, used_pct, ram_source).

    When no source works the numbers are (None, None, None): unknown, never 0.
    ram_source is "GlobalMemoryStatusEx", "/proc/meminfo" (MemAvailable),
    "/proc/meminfo;MemFree_estimate" (old kernels without MemAvailable: MemFree
    understates what is available), "vm_stat", or "unavailable;<reasons>".
    An unreadable /proc/meminfo still raises, as before.
    """
    reasons = []
    if os.name == "nt":
        try:
            return (*_sample_windows_memory(), "GlobalMemoryStatusEx")
        except OSError as exc:
            reasons.append(str(exc) or type(exc).__name__)
    if _MEMINFO_PATH.is_file():
        vals: Dict[str, int] = {}
        for line in _MEMINFO_PATH.read_text(encoding="utf-8").splitlines():
            if ":" in line:
                k, rest = line.split(":", 1)
                num = rest.strip().split()[0]
                if num.isdigit():
                    vals[k] = int(num)
        tot_kb = vals.get("MemTotal", 0)
        avail_kb = vals.get("MemAvailable", vals.get("MemFree", 0))
        if tot_kb > 0:
            used_pct = round(100.0 * (1.0 - (avail_kb / tot_kb)), 2)
            source = "/proc/meminfo" if "MemAvailable" in vals else "/proc/meminfo;MemFree_estimate"
            return tot_kb // 1024, avail_kb // 1024, used_pct, source
        reasons.append("proc_meminfo_no_MemTotal")
    if sys.platform == "darwin":
        try:
            total_mb, avail_mb, used_pct = _sample_darwin_memory()
        except Exception as exc:  # labelled below; never silently swallowed
            reasons.append(f"vm_stat_error={type(exc).__name__}")
        else:
            if total_mb > 0:
                return total_mb, avail_mb, used_pct, "vm_stat"
            reasons.append("vm_stat_zero_total")
    if not reasons:
        reasons.append("no_memory_source")
    return None, None, None, ("unavailable;" + ";".join(reasons))[:240]


def _sample_memory() -> Tuple[Optional[int], Optional[int], Optional[float]]:
    return _sample_memory_detailed()[:3]


def probe_system_snapshot(
    disk_path: str | Path = ".",
    *,
    cpu_sample_seconds: float = 0.12,
) -> SystemSnapshot:
    """Measure global CPU, RAM, and disk utilization with zero external deps."""
    t0 = time.perf_counter()
    if os.name == "nt":
        cpu_used, cpu_source = _sample_windows_cpu_detailed(cpu_sample_seconds)
    else:
        cpu_used, cpu_source = _sample_posix_cpu_detailed(cpu_sample_seconds)
    total_mb, avail_mb, ram_used, ram_source = _sample_memory_detailed()
    disk_source = "shutil.disk_usage"
    disk_free_gb: Optional[float] = None
    disk_used_pct: Optional[float] = None
    try:
        du = shutil.disk_usage(str(disk_path))
        if du.total > 0:
            disk_free_gb = round(du.free / (1024 ** 3), 2)
            disk_used_pct = round((du.used / du.total) * 100.0, 2)
        else:
            disk_source = "unavailable;disk_usage_zero_total"
    except Exception as exc:
        disk_source = f"unavailable;disk_usage_error={type(exc).__name__}"
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return SystemSnapshot(
        cpu_used_pct=cpu_used,
        cpu_free_pct=None if cpu_used is None else round(max(0.0, 100.0 - cpu_used), 2),
        ram_used_pct=ram_used,
        ram_free_pct=None if ram_used is None else round(max(0.0, 100.0 - ram_used), 2),
        ram_total_mb=total_mb,
        ram_avail_mb=avail_mb,
        disk_free_gb=disk_free_gb,
        disk_used_pct=disk_used_pct,
        observed_at=_now_iso(),
        probe_duration_ms=elapsed_ms,
        cpu_source=cpu_source,
        ram_source=ram_source,
        disk_source=disk_source,
    )


def classify_saturation_band(
    snapshot: SystemSnapshot,
    config: GovernorConfig,
    previous_band: str = SaturationBand.NORMAL,
) -> str:
    """Classify machine load into bands with hysteresis to avoid oscillation.

    Reads the numbers only. A metric that is None (unknown) is no evidence of
    headroom: it is left out of the thresholds and the band is then at least
    unknown_metric_floor(previous_band) (operator decision 02/12, rev 41). A
    known metric at the emergency line or below its reserve still gives
    EMERGENCY.
    """
    band, known = band_shown_by_readings(snapshot, config, previous_band)
    if known == 2 or band == SaturationBand.EMERGENCY:
        return band
    floor = unknown_metric_floor(previous_band)
    return floor if band is None else _at_least(band, floor)


def band_shown_by_readings(
    snapshot: SystemSnapshot, config: GovernorConfig, previous_band: str = SaturationBand.NORMAL,
) -> Tuple[Optional[str], int]:
    """(band the known metrics show, number of known metrics). Pure.

    An unknown (None) metric is left out and adds nothing; the band is None
    when no metric is known. This is evidence only: classify_saturation_band
    adds the unknown-metric floor on top of it.
    """
    known = []
    for used, free, reserve in (
        (snapshot.cpu_used_pct, snapshot.cpu_free_pct, config.min_free_cpu_pct),
        (snapshot.ram_used_pct, snapshot.ram_free_pct, config.min_free_ram_pct),
    ):
        if used is None:
            continue
        if free is None:
            free = 100.0 - used
        if free < reserve or used >= EMERGENCY_USED_PCT:
            return SaturationBand.EMERGENCY, len(known) + 1
        known.append(used)
    if not known:
        return None, 0
    return _band_from_peak(max(known), config, previous_band), len(known)


def unknown_metric_floor(previous_band: str) -> str:
    """The band an unknown metric stands for. Pure.

    At least RESTRICTED, and never below the stored band up to CRITICAL: a
    failed reading is no evidence that the load dropped, so it does not take
    the band below the last observation (hysteresis recovers only through
    metrics actually read). It stops at CRITICAL, the most conservative band
    that still admits light work, so a probe that keeps failing cannot hold
    the machine in EMERGENCY and block diagnosis, checkpoint and recovery. A
    stored label this table does not know counts as CRITICAL.
    """
    if previous_band in (SaturationBand.CRITICAL, SaturationBand.EMERGENCY) or previous_band not in _BAND_SEVERITY:
        return SaturationBand.CRITICAL
    return SaturationBand.RESTRICTED


def _band_from_peak(peak: float, config: GovernorConfig, previous_band: str) -> str:
    if peak >= 90.0:
        return SaturationBand.CRITICAL
    if peak >= 85.0:
        return SaturationBand.RESTRICTED
    if peak >= 75.0:
        return SaturationBand.ELEVATED

    # Hysteresis: when recovering from a degraded band, require a margin below 75%
    margin = max(0.0, config.hysteresis_margin_pct)
    if previous_band in (SaturationBand.EMERGENCY, SaturationBand.CRITICAL, SaturationBand.RESTRICTED):
        if peak >= (75.0 - margin):
            return SaturationBand.ELEVATED
    return SaturationBand.NORMAL


_BAND_SEVERITY = {
    SaturationBand.NORMAL: 0,
    SaturationBand.ELEVATED: 1,
    SaturationBand.RESTRICTED: 2,
    SaturationBand.CRITICAL: 3,
    SaturationBand.EMERGENCY: 4,
}


def _at_least(band: str, floor: str) -> str:
    """The stricter of two bands (a label this table does not know counts as the strictest)."""
    return band if _BAND_SEVERITY.get(band, len(_BAND_SEVERITY)) >= _BAND_SEVERITY[floor] else floor


def effective_concurrency_cap(band: str, config: GovernorConfig) -> int:
    base = max(1, int(config.max_global_concurrent))
    if band == SaturationBand.EMERGENCY:
        return 0
    if band == SaturationBand.CRITICAL:
        return 1
    if band == SaturationBand.RESTRICTED:
        return 1
    if band == SaturationBand.ELEVATED:
        return max(1, base // 2)
    return base


def effective_worker_cpu_cap(band: str, config: GovernorConfig) -> Optional[float]:
    cap = config.worker_cpu_cap_pct
    if cap is None:
        return None
    if band == SaturationBand.CRITICAL:
        return min(cap, 25.0)
    if band == SaturationBand.RESTRICTED:
        return min(cap, 50.0)
    if band == SaturationBand.ELEVATED:
        return min(cap, 65.0)
    return cap


def _per_job_cpu_cap(band: str, config: GovernorConfig, active_count: int) -> float:
    """CPU cap rebalance_active_job gives one running Job: the band's worker cap shared by the active leases."""
    base_cap = effective_worker_cpu_cap(band, config)
    if base_cap is None:
        base_cap = 100.0
    if band == SaturationBand.EMERGENCY:
        return max(5.0, round(min(15.0, base_cap / active_count), 2))
    return max(5.0, round(base_cap / active_count, 2))


# --- Unknown or estimated telemetry (operator decision 02/12, rev 41) -----------
# CPU or RAM that could not be read is never taken as 0% used. When admission
# needs a metric that is unknown it:
#   1. re-probes, bounded by TELEMETRY_REPROBE_MAX_EXTRA extra probes and the
#      TELEMETRY_REPROBE_PAUSES_S pauses before them, never starting a pause that
#      would take the re-probe past TELEMETRY_REPROBE_BUDGET_S (one probe already
#      started may still end past it; defaults: 0.15 s of pauses plus two probes),
#      with the admission write lock released (acquire_lease decides in a second
#      pass under the lock, without probing again unless the wait for the lock
#      outlived LAST_RELIABLE_READING_TTL_S);
#   2. falls back to the last NATIVE reading of that metric taken by this
#      governor instance, only while it is younger than LAST_RELIABLE_READING_TTL_S
#      (monotonic clock), labelled basis "last_reliable_reading" with its age_ms;
#   3. otherwise refuses medium and heavy with a retryable reason (cpu_unknown,
#      ram_unknown) and admits light only as if the band were at least RESTRICTED,
#      or CRITICAL when the stored band was CRITICAL or EMERGENCY (its concurrency
#      and CPU caps; see unknown_metric_floor), flagging the lease; a RAM
#      reservation (and admission next to reservations other leases hold)
#      always needs RAM read by this admission, never a remembered reading;
#   4. puts the reason, sources, basis and age in the result, the refusal and
#      the event detail.
# A loadavg CPU estimate is never a precise percentage: it may only tighten. The
# band is at least RESTRICTED (a stricter band the estimate itself shows stands)
# and heavy is refused with cpu_estimate_insufficient unless the estimate shows
# pressure (then heavy_activity_blocked or saturation_emergency, as measured).
# release_lease and reclaim never probe; status and rebalance report unknown
# readings explicitly and no probe failure escapes as an exception. The values
# are proposals awaiting operator tuning.
TELEMETRY_REPROBE_MAX_EXTRA = 2
TELEMETRY_REPROBE_PAUSES_S: Tuple[float, ...] = (0.05, 0.1)
TELEMETRY_REPROBE_BUDGET_S = 0.5
LAST_RELIABLE_READING_TTL_S = 10.0

# Refusals of the policy above; all retryable (cli._RETRYABLE_DENIALS).
CPU_UNKNOWN = "cpu_unknown"
RAM_UNKNOWN = "ram_unknown"
CPU_ESTIMATE_INSUFFICIENT = "cpu_estimate_insufficient"
TELEMETRY_DENIALS = frozenset({CPU_UNKNOWN, RAM_UNKNOWN, CPU_ESTIMATE_INSUFFICIENT})


class TelemetryBasis:
    """What a decision read for one metric."""

    CURRENT_PROBE = "current_probe"                  # this call's probe or one of its re-probes
    LAST_RELIABLE_READING = "last_reliable_reading"  # remembered native reading within the TTL
    LOADAVG_ESTIMATE = "loadavg_estimate"            # CPU only; may tighten, never loosen
    UNKNOWN = "unknown"                              # nothing usable


class TelemetryPolicy:
    """How admission treated the readings, worst first."""

    UNKNOWN_RESTRICTED = "unknown_telemetry_restricted"
    ESTIMATE_RESTRICTED = "estimate_restricted"
    LAST_RELIABLE_READING = "last_reliable_reading"
    MEASURED = "measured"


@dataclass(frozen=True)
class MetricEvidence:
    """One metric as a decision sees it. used_pct is None when it is unknown."""

    basis: str
    used_pct: Optional[float]
    source: str                           # label of the reading behind used_pct
    probe_source: str                     # label the current probe returned
    age_ms: Optional[int] = None          # basis last_reliable_reading only
    expired_age_ms: Optional[int] = None  # unknown although a reading older than the TTL exists
    total_mb: Optional[int] = None        # RAM only
    avail_mb: Optional[int] = None        # RAM only

    def to_dict(self, *, ram: bool) -> Dict[str, Any]:
        out = asdict(self)
        if not ram:
            del out["total_mb"], out["avail_mb"]
        return out


@dataclass(frozen=True)
class TelemetryView:
    """CPU and RAM evidence of one decision, with the re-probes it took."""

    cpu: MetricEvidence
    ram: MetricEvidence
    reprobes: int = 0
    reprobe_ms: Optional[float] = None

    @property
    def policy(self) -> str:
        bases = (self.cpu.basis, self.ram.basis)
        if TelemetryBasis.UNKNOWN in bases:
            return TelemetryPolicy.UNKNOWN_RESTRICTED
        if self.cpu.basis == TelemetryBasis.LOADAVG_ESTIMATE:
            return TelemetryPolicy.ESTIMATE_RESTRICTED
        if TelemetryBasis.LAST_RELIABLE_READING in bases:
            return TelemetryPolicy.LAST_RELIABLE_READING
        return TelemetryPolicy.MEASURED

    def to_dict(self) -> Dict[str, Any]:
        return {
            "policy": self.policy,
            "cpu": self.cpu.to_dict(ram=False),
            "ram": self.ram.to_dict(ram=True),
            "reprobes": self.reprobes,
            "reprobe_ms": self.reprobe_ms,
            "last_reliable_ttl_s": LAST_RELIABLE_READING_TTL_S,
        }

    def note(self, *, with_cpu_source: bool) -> str:
        """Compact "k=v | ..." text for denial brackets and event details; "" when nothing is degraded."""
        parts = []
        if self.policy != TelemetryPolicy.MEASURED:
            parts.append(f"telemetria={self.policy}")
        for name, evidence in (("cpu", self.cpu), ("ram", self.ram)):
            if evidence.basis == TelemetryBasis.CURRENT_PROBE:
                continue
            parts.append(f"{name}_base={evidence.basis}")
            if name == "ram" or with_cpu_source:
                parts.append(f"{name}_source={evidence.probe_source}")
            if evidence.basis == TelemetryBasis.LAST_RELIABLE_READING:
                parts.append(f"{name}_fonte_base={evidence.source}")
                parts.append(f"{name}_idade_ms={evidence.age_ms}")
            if evidence.expired_age_ms is not None:
                parts.append(f"{name}_leitura_expirada_ms={evidence.expired_age_ms}")
        if self.reprobes:
            parts.append(f"ressondagens={self.reprobes}")
        return " | ".join(parts)


def _decision_snapshot(snap: SystemSnapshot, view: TelemetryView) -> SystemSnapshot:
    """The numbers a decision reads (internal: never reported as the probe's result).

    The current probe (and a loadavg estimate) keep the probe's own numbers; a
    remembered reading replaces them, with its own source label; an unknown
    metric becomes None.
    """
    changes: Dict[str, Any] = {}
    cpu, ram = view.cpu, view.ram
    if cpu.basis in (TelemetryBasis.UNKNOWN, TelemetryBasis.LAST_RELIABLE_READING):
        changes["cpu_used_pct"] = cpu.used_pct
        changes["cpu_free_pct"] = None if cpu.used_pct is None else round(max(0.0, 100.0 - cpu.used_pct), 2)
        changes["cpu_source"] = cpu.source
    if ram.basis != TelemetryBasis.CURRENT_PROBE:
        changes["ram_used_pct"] = ram.used_pct
        changes["ram_free_pct"] = None if ram.used_pct is None else round(max(0.0, 100.0 - ram.used_pct), 2)
        changes["ram_total_mb"] = ram.total_mb
        changes["ram_avail_mb"] = ram.avail_mb
        changes["ram_source"] = ram.source
    return replace(snap, **changes) if changes else snap


def telemetry_decision_bands(
    snap: SystemSnapshot, view: TelemetryView, config: GovernorConfig, previous_band: str,
) -> Tuple[str, str]:
    """(evidence_band, band) of one decision. Pure.

    evidence_band classifies the decision numbers (an unknown metric already
    puts it at unknown_metric_floor(previous_band) or above); band also lifts
    a loadavg estimate to at least RESTRICTED, so an estimate can tighten but
    never loosen.
    """
    evidence = classify_saturation_band(_decision_snapshot(snap, view), config, previous_band)
    if view.cpu.basis == TelemetryBasis.LOADAVG_ESTIMATE:
        return evidence, _at_least(evidence, SaturationBand.RESTRICTED)
    return evidence, evidence


def telemetry_refusal(weight: str, view: TelemetryView, evidence_band: str, reserved_ram_mib: int = 0) -> Optional[str]:
    """Reason the unknown/estimated telemetry policy refuses this request, or None. Pure.

    Any weight other than "light" counts as needing the metric. A RAM
    reservation needs RAM read by this admission's probe (or its re-probe): a
    remembered reading never backs one (P4: old data may deny, never grant).
    """
    light = weight == "light"
    if view.cpu.basis == TelemetryBasis.UNKNOWN and not light:
        return CPU_UNKNOWN
    if view.ram.basis == TelemetryBasis.UNKNOWN and not light:
        return RAM_UNKNOWN
    if reserved_ram_mib > 0 and view.ram.basis != TelemetryBasis.CURRENT_PROBE:
        return RAM_UNKNOWN
    if (view.cpu.basis == TelemetryBasis.LOADAVG_ESTIMATE and weight not in ("light", "medium")
            and evidence_band in (SaturationBand.NORMAL, SaturationBand.ELEVATED)):
        return CPU_ESTIMATE_INSUFFICIENT
    return None


def _telemetry_refusal_message(reason: str, weight: str, view: TelemetryView, reserved_ram_mib: int) -> str:
    ttl = f"{LAST_RELIABLE_READING_TTL_S:g}"
    if reason == CPU_UNKNOWN:
        return (f"CPU desconhecida (sonda: {view.cpu.probe_source}) e sem leitura confiavel nos ultimos {ttl} s; "
                f"atividade '{weight}' aguarda nova medicao")
    if reason == RAM_UNKNOWN:
        if view.ram.basis == TelemetryBasis.UNKNOWN and weight != "light":
            return (f"RAM desconhecida (sonda: {view.ram.probe_source}) e sem leitura confiavel nos ultimos {ttl} s; "
                    f"atividade '{weight}' aguarda nova medicao")
        return (f"Reserva de RAM de {reserved_ram_mib} MiB exige RAM medida nesta admissao "
                f"(sonda: {view.ram.probe_source}); leitura lembrada ou ausente nao concede reserva")
    return (f"CPU apenas estimada ({view.cpu.probe_source}: {_pct_text(view.cpu.used_pct)}), "
            f"insuficiente para atividade '{weight}'; aguarda medicao nativa")


def _unavailable_snapshot(reason: str, duration_ms: float) -> SystemSnapshot:
    """What a probe that raised stands for: every reading unknown, labelled with the error."""
    label = f"unavailable;{reason}"[:240]
    return SystemSnapshot(
        cpu_used_pct=None, cpu_free_pct=None, ram_used_pct=None, ram_free_pct=None,
        ram_total_mb=None, ram_avail_mb=None, disk_free_gb=None, disk_used_pct=None,
        observed_at=_now_iso(), probe_duration_ms=duration_ms,
        cpu_source=label, ram_source=label, disk_source=label,
    )


def _needs_reprobe(snap: SystemSnapshot) -> bool:
    return cpu_reading(snap)[1] == READING_UNKNOWN or ram_reading(snap)[3] == READING_UNKNOWN


class _ReprobeOutsideLock(Exception):
    """Internal to acquire_lease: the probe under its own write lock found CPU or RAM unknown.

    Raised before any write but the reclaim, so acquire_lease rolls back,
    re-probes without the lock and decides in a second pass. Never escapes.
    """

    def __init__(self, snapshot: SystemSnapshot):
        super().__init__("telemetry re-probe outside the admission lock")
        self.snapshot = snapshot


def _merge_readings(previous: SystemSnapshot, latest: SystemSnapshot) -> SystemSnapshot:
    """Per metric, the latest reading that is not unknown (else the latest failure label)."""
    cpu_from = latest if cpu_reading(latest)[1] != READING_UNKNOWN or cpu_reading(previous)[1] == READING_UNKNOWN \
        else previous
    ram_from = latest if ram_reading(latest)[3] != READING_UNKNOWN or ram_reading(previous)[3] == READING_UNKNOWN \
        else previous
    return replace(
        latest,
        cpu_used_pct=cpu_from.cpu_used_pct, cpu_free_pct=cpu_from.cpu_free_pct, cpu_source=cpu_from.cpu_source,
        ram_used_pct=ram_from.ram_used_pct, ram_free_pct=ram_from.ram_free_pct, ram_total_mb=ram_from.ram_total_mb,
        ram_avail_mb=ram_from.ram_avail_mb, ram_source=ram_from.ram_source,
    )


def resolve_global_governor_db(fallback_root: Path) -> Path:
    """Resolve the machine-shared governor database across all roots/profiles/USERPROFILEs.

    AI_COORDINATOR_GLOBAL_GOVERNOR_DIR is honored only under pytest so production
    sessions cannot bypass the shared machine authority via environment overrides.
    """
    if "PYTEST_CURRENT_TEST" in os.environ:
        override = os.environ.get("AI_COORDINATOR_GLOBAL_GOVERNOR_DIR")
        if override:
            base = Path(override).expanduser().resolve()
            base.mkdir(parents=True, exist_ok=True)
            return base / "governor.sqlite"

    candidates = []
    if os.name == "nt":
        prog_data = os.environ.get("ProgramData") or os.environ.get("ALLUSERSPROFILE") or r"C:\ProgramData"
        sys_drive = os.environ.get("SystemDrive", "C:")
        candidates.append(Path(prog_data) / "ai-coordinator" / "global_governor")
        candidates.append(Path(sys_drive + r"\Users\Public\ai-coordinator\global_governor"))
    else:
        uid = os.getuid() if hasattr(os, "getuid") else 0
        candidates.append(Path(f"/var/tmp/ai-coordinator-governor-{uid}"))

    for base in candidates:
        try:
            base.mkdir(parents=True, exist_ok=True)
            return base / "governor.sqlite"
        except OSError:
            continue
    return fallback_root / "coordination.sqlite"


class ResourceGovernor:
    """Shared SQLite-coordinated admission controller and lease manager."""

    def __init__(
        self,
        db: sqlite3.Connection,
        root: Path,
        *,
        probe_fn: Optional[Callable[[], SystemSnapshot]] = None,
        shared_db_path: Optional[Path] = None,
        os_pressure_fn: Optional[Callable[[], OsPressureSnapshot]] = None,
        os_pressure_thresholds: Optional[PressureThresholds] = None,
    ):
        self.root = root
        self._owns_db = False
        target_path = shared_db_path or resolve_global_governor_db(root)
        if target_path == root / "coordination.sqlite":
            self.db = db
        else:
            self.db = sqlite3.connect(target_path, timeout=20.0, check_same_thread=False)
            self.db.row_factory = sqlite3.Row
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.execute("PRAGMA synchronous=NORMAL")
            self.db.execute("PRAGMA busy_timeout=20000")
            self._owns_db = True
        self._probe_fn = probe_fn or (lambda: probe_system_snapshot(self.root))
        self._os_pressure_fn = os_pressure_fn or probe_os_pressure
        self._os_pressure_thresholds = os_pressure_thresholds or PressureThresholds()
        # Unknown-telemetry state of this instance (see TELEMETRY_REPROBE_* above):
        # the last native reading per metric, and the clock/sleep the re-probe and
        # the TTL use (replaceable in tests).
        self._last_reliable: Dict[str, Dict[str, Any]] = {}
        self._clock: Callable[[], float] = time.monotonic
        self._sleep: Callable[[float], None] = time.sleep
        self._init_schema()

    def _os_pressure_advisory(self) -> Dict[str, Any]:
        """Consultative L2 reading for admission; it never grants or denies a lease.

        Measured, unknown and observed-only dimensions stay separate; a probe
        failure is reported as such instead of being treated as healthy.
        """
        try:
            snapshot = self._os_pressure_fn()
            advisory = assess_os_pressure(snapshot, self._os_pressure_thresholds)
            advisory["measured"] = sorted(name for name, ok in snapshot.coverage().items() if ok)
            advisory["probe_duration_ms"] = snapshot.probe_duration_ms
            advisory["commit_used_pct"] = snapshot.commit_used_pct
            return advisory
        except Exception as exc:
            return {
                "advisory_only": True,
                "level": "unknown",
                "error": f"{type(exc).__name__}: {exc}"[:200],
                "signals": [],
                "unknown": ["os_pressure_probe"],
                "observed_only": [],
                "measured": [],
                "handles_kind": None,
            }

    def _safe_probe(self) -> SystemSnapshot:
        """probe_fn whose failure is an unknown snapshot, never an exception; remembers native readings."""
        t0 = time.perf_counter()
        try:
            snap = self._probe_fn()
        except Exception as exc:
            snap = _unavailable_snapshot(f"probe_error={type(exc).__name__}", _elapsed_ms(t0))
        self._remember_reliable(snap)
        return snap

    def _remember_reliable(self, snap: SystemSnapshot) -> None:
        at = self._clock()
        cpu_used, cpu_kind = cpu_reading(snap)
        if cpu_kind == READING_NATIVE:
            self._last_reliable["cpu"] = {"used_pct": cpu_used, "source": snap.cpu_source, "at": at}
        ram_used, total_mb, avail_mb, ram_kind = ram_reading(snap)
        if ram_kind == READING_NATIVE:
            self._last_reliable["ram"] = {"used_pct": ram_used, "total_mb": total_mb, "avail_mb": avail_mb,
                                          "source": snap.ram_source, "at": at}

    def _remembered(self, metric: str) -> Tuple[Optional[Dict[str, Any]], Optional[int]]:
        """(reading, age_ms) of the last native reading; the reading is None once it is past the TTL."""
        last = self._last_reliable.get(metric)
        if last is None:
            return None, None
        age_s = self._clock() - last["at"]
        age_ms = int(round(age_s * 1000))
        if 0.0 <= age_s <= LAST_RELIABLE_READING_TTL_S:
            return last, age_ms
        return None, age_ms

    def _probe_once(self, timing: Optional[Dict[str, Any]] = None) -> SystemSnapshot:
        t0 = time.perf_counter()
        snap = self._safe_probe()
        if timing is not None:
            timing["system_probe_ms"] = _elapsed_ms(t0)
        return snap

    def _reprobe(
        self, snap: SystemSnapshot, timing: Optional[Dict[str, Any]] = None,
    ) -> Tuple[SystemSnapshot, int, float, float]:
        """The bounded re-probe after an unknown CPU/RAM reading (TELEMETRY_REPROBE_*).

        Returns (merged snapshot, re-probes taken, wall ms, self._clock() when
        the last probe returned). Admission that owns its transaction runs it
        after releasing the write lock (see acquire_lease): the pauses and the
        extra probes do no DB work and must not hold up every other writer.
        """
        t1 = time.perf_counter()
        started = self._clock()
        reprobes = 0
        for pause in TELEMETRY_REPROBE_PAUSES_S[:TELEMETRY_REPROBE_MAX_EXTRA]:
            if self._clock() - started + pause > TELEMETRY_REPROBE_BUDGET_S:
                break
            self._sleep(pause)
            snap = _merge_readings(snap, self._safe_probe())
            reprobes += 1
            if not _needs_reprobe(snap):
                break
        reprobe_ms = _elapsed_ms(t1)
        if timing is not None:
            timing["telemetry_reprobe_ms"] = reprobe_ms
        return snap, reprobes, reprobe_ms, self._clock()

    def _read_telemetry(
        self, *, reprobe: bool, timing: Optional[Dict[str, Any]] = None,
    ) -> Tuple[SystemSnapshot, TelemetryView]:
        """Probe once (plus the bounded re-probe in place when asked and a metric is unknown) and build the view."""
        snap = self._probe_once(timing)
        reprobes, reprobe_ms = 0, None
        if reprobe and _needs_reprobe(snap):
            snap, reprobes, reprobe_ms, _ = self._reprobe(snap, timing)
        return snap, self._telemetry_view(snap, reprobes, reprobe_ms)

    def _telemetry_view(self, snap: SystemSnapshot, reprobes: int, reprobe_ms: Optional[float]) -> TelemetryView:
        cpu_used, cpu_kind = cpu_reading(snap)
        cpu_label = str(getattr(snap, "cpu_source", "") or "unknown")
        if cpu_kind in (READING_NATIVE, READING_GIVEN):
            cpu = MetricEvidence(TelemetryBasis.CURRENT_PROBE, cpu_used, cpu_label, cpu_label)
        elif cpu_kind == READING_ESTIMATE:
            cpu = MetricEvidence(TelemetryBasis.LOADAVG_ESTIMATE, cpu_used, cpu_label, cpu_label)
        else:
            last, age_ms = self._remembered("cpu")
            if last is not None:
                cpu = MetricEvidence(TelemetryBasis.LAST_RELIABLE_READING, last["used_pct"], last["source"],
                                     cpu_label, age_ms=age_ms)
            else:
                cpu = MetricEvidence(TelemetryBasis.UNKNOWN, None, cpu_label, cpu_label, expired_age_ms=age_ms)
        ram_used, total_mb, avail_mb, ram_kind = ram_reading(snap)
        ram_label = str(getattr(snap, "ram_source", "") or "unknown")
        if ram_kind != READING_UNKNOWN:
            ram = MetricEvidence(TelemetryBasis.CURRENT_PROBE, ram_used, ram_label, ram_label,
                                 total_mb=total_mb, avail_mb=avail_mb)
        else:
            last, age_ms = self._remembered("ram")
            if last is not None:
                ram = MetricEvidence(TelemetryBasis.LAST_RELIABLE_READING, last["used_pct"], last["source"],
                                     ram_label, age_ms=age_ms, total_mb=last["total_mb"], avail_mb=last["avail_mb"])
            else:
                ram = MetricEvidence(TelemetryBasis.UNKNOWN, None, ram_label, ram_label, expired_age_ms=age_ms)
        return TelemetryView(cpu, ram, reprobes, reprobe_ms)

    def close(self) -> None:
        if self._owns_db:
            try:
                self.db.close()
            except Exception:
                pass

    def _init_schema(self) -> None:
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS resource_governor_config (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                min_free_cpu_pct REAL NOT NULL DEFAULT 10.0,
                min_free_ram_pct REAL NOT NULL DEFAULT 10.0,
                max_global_concurrent INTEGER NOT NULL DEFAULT 4,
                max_delegation_depth INTEGER NOT NULL DEFAULT 3,
                max_delegations_per_window INTEGER NOT NULL DEFAULT 12,
                rate_window_seconds REAL NOT NULL DEFAULT 60.0,
                lease_ttl_seconds REAL NOT NULL DEFAULT 300.0,
                worker_max_subprocesses INTEGER NOT NULL DEFAULT 16,
                coordinator_max_subprocesses INTEGER NOT NULL DEFAULT 64,
                worker_cpu_cap_pct REAL DEFAULT 75.0,
                hysteresis_margin_pct REAL NOT NULL DEFAULT 5.0,
                last_band TEXT NOT NULL DEFAULT 'normal',
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS resource_governor_leases (
                lease_id TEXT PRIMARY KEY,
                task_id TEXT NOT NULL,
                run_id TEXT,
                project TEXT NOT NULL,
                profile TEXT NOT NULL DEFAULT 'default',
                activity_weight TEXT NOT NULL DEFAULT 'medium',
                owner_pid INTEGER NOT NULL,
                owner_create_time INTEGER,
                worker_pid INTEGER,
                worker_create_time INTEGER,
                delegation_depth INTEGER NOT NULL DEFAULT 0,
                parent_lease_id TEXT,
                status TEXT NOT NULL DEFAULT 'active',
                acquired_at REAL NOT NULL,
                expires_at REAL NOT NULL,
                released_at REAL
            );
            CREATE INDEX IF NOT EXISTS idx_rg_leases_status ON resource_governor_leases(status, expires_at);
            CREATE TABLE IF NOT EXISTS resource_governor_ram_reservations (
                lease_id TEXT PRIMARY KEY REFERENCES resource_governor_leases(lease_id),
                reserved_mib INTEGER NOT NULL CHECK (reserved_mib > 0)
            );

            CREATE TABLE IF NOT EXISTS resource_governor_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_type TEXT NOT NULL,
                band TEXT NOT NULL,
                cpu_used_pct REAL NOT NULL,
                ram_used_pct REAL NOT NULL,
                active_leases INTEGER NOT NULL,
                detail TEXT,
                created_at REAL NOT NULL
            );
            """
        )
        self._migrate_additive_config_columns()
        row = self.db.execute("SELECT id FROM resource_governor_config WHERE id=1").fetchone()
        if row is None:
            self.db.execute(
                "INSERT INTO resource_governor_config (id, updated_at) VALUES (1, ?)",
                (_now_iso(),),
            )
        self.db.commit()

    def _migrate_additive_config_columns(self) -> None:
        """Add config columns introduced after the table was first created.

        The governor DB is machine-shared and older runtimes keep opening it, so
        changes are additive only: older code SELECTs * and reads named columns,
        and INSERTs (id, updated_at), which picks up the column DEFAULT. Two
        processes may migrate at once; the loser sees "duplicate column name".
        """
        existing = {str(r[1]) for r in self.db.execute("PRAGMA table_info(resource_governor_config)").fetchall()}
        for name, ddl in _ADDITIVE_CONFIG_COLUMNS:
            if name in existing:
                continue
            try:
                self.db.execute(f"ALTER TABLE resource_governor_config ADD COLUMN {name} {ddl}")
            except sqlite3.OperationalError as exc:
                if "duplicate column name" not in str(exc).lower():
                    raise
        if self.db.in_transaction:
            self.db.commit()

    def get_config(self) -> Tuple[GovernorConfig, str]:
        row = self.db.execute("SELECT * FROM resource_governor_config WHERE id=1").fetchone()
        coordinator_budget = (
            int(row["coordinator_max_subprocesses"])
            if "coordinator_max_subprocesses" in row.keys()
            else GovernorConfig.coordinator_max_subprocesses
        )
        cfg = GovernorConfig(
            min_free_cpu_pct=float(row["min_free_cpu_pct"]),
            min_free_ram_pct=float(row["min_free_ram_pct"]),
            max_global_concurrent=int(row["max_global_concurrent"]),
            max_delegation_depth=int(row["max_delegation_depth"]),
            max_delegations_per_window=int(row["max_delegations_per_window"]),
            rate_window_seconds=float(row["rate_window_seconds"]),
            lease_ttl_seconds=float(row["lease_ttl_seconds"]),
            worker_max_subprocesses=int(row["worker_max_subprocesses"]),
            coordinator_max_subprocesses=coordinator_budget,
            worker_cpu_cap_pct=(
                float(row["worker_cpu_cap_pct"]) if row["worker_cpu_cap_pct"] is not None else None
            ),
            hysteresis_margin_pct=float(row["hysteresis_margin_pct"]),
        )
        return cfg, str(row["last_band"])

    def update_config(self, **updates: Any) -> GovernorConfig:
        """Apply a validated configuration update atomically.

        Widening (see governor_guard) is refused for workers, for any caller
        descending from a process of an active lease in this DB or sharing its
        immediate Job Object with one (Windows), and when that cannot be
        determined; tightening is always allowed. A mixed update with any
        widening key raises GovernorWideningRefused and applies nothing. This
        is defence in depth, not authorization, and older runtimes sharing the
        DB do not enforce it (see the governor_guard docstring).

        Outside this guard by design: _init_schema inserting the default row
        and the additive column migration, which only write documented defaults
        for rows/columns that did not exist yet and never change a stored value.
        """
        allowed = {
            "min_free_cpu_pct",
            "min_free_ram_pct",
            "max_global_concurrent",
            "max_delegation_depth",
            "max_delegations_per_window",
            "rate_window_seconds",
            "lease_ttl_seconds",
            "worker_max_subprocesses",
            "coordinator_max_subprocesses",
            "worker_cpu_cap_pct",
            "hysteresis_margin_pct",
        }
        bad = set(updates) - allowed
        if bad:
            raise ValueError(f"Parametros invalidos do governor: {sorted(bad)}")
        if not updates:
            return self.get_config()[0]
        if "coordinator_max_subprocesses" in updates:
            value = updates["coordinator_max_subprocesses"]
            # type() rather than isinstance(): bool is an int subclass and must not pass.
            if type(value) is not int or not (1 <= value <= COORDINATOR_MAX_SUBPROCESSES_CEILING):
                raise ValueError(
                    "coordinator_max_subprocesses deve ser um inteiro entre 1 e "
                    f"{COORDINATOR_MAX_SUBPROCESSES_CEILING}"
                )
        if "worker_max_subprocesses" in updates:
            value = updates["worker_max_subprocesses"]
            # 0 or less would create every worker/exec Job without ActiveProcessLimit.
            if type(value) is not int or value < 1:
                raise ValueError("worker_max_subprocesses deve ser um inteiro >= 1")
        for k in ("min_free_cpu_pct", "min_free_ram_pct"):
            if k in updates and not (0.0 <= float(updates[k]) <= 90.0):
                raise ValueError(f"{k} deve estar entre 0 e 90")
        if "max_global_concurrent" in updates and int(updates["max_global_concurrent"]) < 1:
            raise ValueError("max_global_concurrent deve ser >= 1")
        if "max_delegation_depth" in updates and int(updates["max_delegation_depth"]) < 0:
            raise ValueError("max_delegation_depth deve ser >= 0")

        keys = list(updates)
        # Classify against the row being replaced, under the write lock, so a
        # concurrent change cannot turn an "unchanged" value into a widening.
        manages_transaction = not self.db.in_transaction
        if manages_transaction:
            self.db.execute("BEGIN IMMEDIATE")
        try:
            enforce_widening_authority(self.db, widening_keys(self.get_config()[0], updates))
            self.db.execute(
                "UPDATE resource_governor_config SET "
                + ", ".join(f"{k}=?" for k in keys)
                + ", updated_at=? WHERE id=1",
                [updates[k] for k in keys] + [_now_iso()],
            )
            self.db.commit()
        except Exception:
            if manages_transaction:
                self.db.rollback()
            raise
        return self.get_config()[0]

    def reclaim_abandoned_leases(self, now_ts: Optional[float] = None) -> int:
        """Expire leases only when OS processes have actually exited; renew live leases."""
        ts = now_ts if now_ts is not None else time.time()
        cfg, _ = self.get_config()
        rows = self.db.execute(
            "SELECT lease_id, owner_pid, owner_create_time, worker_pid, worker_create_time, expires_at "
            "FROM resource_governor_leases WHERE status='active'"
        ).fetchall()
        reclaimed = 0
        for r in rows:
            expired = float(r["expires_at"]) <= ts
            owner_dead = not safe_process_alive(int(r["owner_pid"]), r["owner_create_time"])
            worker_pid = r["worker_pid"]
            worker_dead = (
                worker_pid is not None
                and not safe_process_alive(int(worker_pid), r["worker_create_time"])
            )
            # Never free a lease while either the owner or worker OS process is still alive
            process_gone = owner_dead and (worker_pid is None or worker_dead)
            if process_gone:
                self.db.execute(
                    "UPDATE resource_governor_leases SET status='expired', released_at=? WHERE lease_id=?",
                    (ts, r["lease_id"]),
                )
                reclaimed += 1
            elif expired:
                # Process is still alive past initial TTL: renew lease instead of freeing its slot
                self.db.execute(
                    "UPDATE resource_governor_leases SET expires_at=? WHERE lease_id=? AND status='active'",
                    (ts + cfg.lease_ttl_seconds, r["lease_id"]),
                )
        return reclaimed

    def status(self) -> Dict[str, Any]:
        """Return non-mutating operational status (reclaims dead leases on read).

        One probe, no re-probe; a failing probe never raises here. "band" is the
        band admission would use (unknown or estimated telemetry lifts it to at
        least restricted); "system" is the raw probe result, unknown readings
        null; "telemetry" names the basis of each metric and the weights the
        telemetry and band rules admit now (rate and concurrency limits aside).
        """
        cfg, prev_band = self.get_config()
        external_transaction = self.db.in_transaction
        reclaimed = self.reclaim_abandoned_leases()
        if not external_transaction and self.db.in_transaction:
            self.db.commit()
        snap, view = self._read_telemetry(reprobe=False)
        evidence_band, band = telemetry_decision_bands(snap, view, cfg, prev_band)
        decision = _decision_snapshot(snap, view)
        active = self.db.execute(
            "SELECT l.lease_id, task_id, run_id, project, profile, activity_weight, owner_pid, owner_create_time, "
            "worker_pid, worker_create_time, delegation_depth, COALESCE(r.reserved_mib,0) AS reserved_ram_mib "
            "FROM resource_governor_leases l LEFT JOIN resource_governor_ram_reservations r USING (lease_id) "
            "WHERE l.status='active'"
        ).fetchall()
        reserved = sum(row["reserved_ram_mib"] for row in active)
        headroom = self._admission_ram_headroom(decision, view, cfg, reserved)
        weights = [
            weight for weight in ("light", "medium", "heavy")
            if band != SaturationBand.EMERGENCY
            and telemetry_refusal(weight, view, evidence_band) is None
            and not (weight == "heavy" and band in (SaturationBand.RESTRICTED, SaturationBand.CRITICAL))
        ]
        return {
            "band": band,
            "previous_band": prev_band,
            # As in admission: reservations held need RAM read now (headroom None blocks them).
            "admitting": bool(weights) and len(active) < effective_concurrency_cap(band, cfg)
            and (not reserved or (headroom is not None and headroom > 0)),
            "effective_concurrency_cap": effective_concurrency_cap(band, cfg),
            "effective_worker_cpu_cap_pct": effective_worker_cpu_cap(band, cfg),
            "active_leases_count": len(active),
            "active_leases": [dict(r) for r in active],
            "reclaimed_leases": reclaimed,
            "reserves": {
                "min_free_cpu_pct": cfg.min_free_cpu_pct,
                "min_free_ram_pct": cfg.min_free_ram_pct,
                # None: the reading is unknown, so whether the reserve is met is unknown too.
                "cpu_reserve_met": _reserve_met(decision.cpu_free_pct, cfg.min_free_cpu_pct),
                "ram_reserve_met": _reserve_met(decision.ram_free_pct, cfg.min_free_ram_pct),
                "reserved_ram_mib": reserved,
                "uncommitted_ram_mib": headroom,
            },
            "config": cfg.to_dict(),
            # Sources plus their MetricProvenance (cpu/ram/disk_provenance); labels only.
            "system": {**snap.to_dict(), **snapshot_provenance(snap)},
            "telemetry": {**view.to_dict(), "evidence_band": evidence_band, "admitting_weights": weights},
            "os_pressure": self._os_pressure_advisory(),
        }

    @staticmethod
    def _ram_headroom(snap: SystemSnapshot, cfg: GovernorConfig, reserved: int) -> Optional[int]:
        """Uncommitted RAM in MiB, or None when RAM is unknown (never 0 for unknown)."""
        _, total_mb, avail_mb, kind = ram_reading(snap)
        if kind == READING_UNKNOWN or total_mb is None or avail_mb is None:
            return None
        # Conservative advance reservations stay charged until exit, even after allocation.
        floor = math.ceil(total_mb * cfg.min_free_ram_pct / 100)
        return max(0, avail_mb - floor - reserved)

    @classmethod
    def _admission_ram_headroom(
        cls, decision: SystemSnapshot, view: TelemetryView, cfg: GovernorConfig, reserved: int,
    ) -> Optional[int]:
        """Headroom for reservation accounting: only RAM this probe read counts (never a remembered reading)."""
        if view.ram.basis != TelemetryBasis.CURRENT_PROBE:
            return None
        return cls._ram_headroom(decision, cfg, reserved)

    def acquire_lease(
        self,
        *,
        task_id: str,
        project: str,
        run_id: Optional[str] = None,
        profile: str = "default",
        activity_weight: str = "medium",
        delegation_depth: int = 0,
        parent_lease_id: Optional[str] = None,
        reserved_ram_mib: int = 0,
    ) -> Dict[str, Any]:
        """Atomically evaluate saturation, cascade limits, and acquire an execution lease.

        The result (and, on a refusal, exc.snapshot and exc.timing) carries the
        admission self-timing described at ADMISSION_TIMING_KEYS. Timing is
        measurement only: no decision reads it and nothing of it is persisted.
        """
        if type(reserved_ram_mib) is not int or reserved_ram_mib < 0:
            raise ValueError("reserved_ram_mib must be a non-negative integer")
        started = time.perf_counter()
        timing: Dict[str, Any] = dict.fromkeys(ADMISSION_TIMING_KEYS)
        # Probed before BEGIN IMMEDIATE so the global admission lock is not held by L2 sampling.
        t0 = time.perf_counter()
        os_pressure = self._os_pressure_advisory()
        timing["os_pressure_probe_ms"] = _elapsed_ms(t0)
        manages_transaction = not self.db.in_transaction
        # Set when the probe under the lock came back with CPU or RAM unknown: the
        # lock is released, the bounded re-probe runs without it, and a second
        # pass decides on its result (see _ReprobeOutsideLock). A caller's own
        # transaction cannot be released, so there the re-probe runs in place.
        reprobed: Optional[Tuple[SystemSnapshot, int, float, float]] = None
        while True:
            locked_at = 0.0
            if manages_transaction:
                t0 = time.perf_counter()
                self.db.execute("BEGIN IMMEDIATE")
                locked_at = time.perf_counter()
                timing["lock_wait_ms"] = _add_ms(timing["lock_wait_ms"], t0, locked_at)
                # A refusal discards everything after this point (band, reclaim) as
                # before, but keeps its 'denied' row; see _record_denial.
                self.db.execute("SAVEPOINT admission_attempt")
            try:
                res = self._acquire_lease_locked(
                    task_id=task_id,
                    project=project,
                    run_id=run_id,
                    profile=profile,
                    activity_weight=activity_weight,
                    delegation_depth=delegation_depth,
                    parent_lease_id=parent_lease_id,
                    reserved_ram_mib=reserved_ram_mib,
                    os_pressure=os_pressure,
                    defer_denied_event=manages_transaction,
                    timing=timing,
                    reprobed=reprobed,
                    reprobe_outside_lock=manages_transaction and reprobed is None,
                )
                if manages_transaction:
                    self.db.commit()
                    timing["lock_hold_ms"] = _add_ms(timing["lock_hold_ms"], locked_at)
                res.update(self._finish_admission_timing(timing, started, manages_transaction))
                return res
            except _ReprobeOutsideLock as pending:
                # Raised before anything but the reclaim was written; that is undone
                # here with the lock released, and redone by the next pass.
                self.db.rollback()
                timing["lock_hold_ms"] = _add_ms(timing["lock_hold_ms"], locked_at)
                reprobed = self._reprobe(pending.snapshot, timing)
            except ResourceGovernorError as exc:
                if manages_transaction:
                    self._record_denial(exc)
                    timing["lock_hold_ms"] = _add_ms(timing["lock_hold_ms"], locked_at)
                exc.timing = self._finish_admission_timing(timing, started, manages_transaction)
                exc.snapshot.update(exc.timing)
                raise
            except Exception:
                if manages_transaction:
                    self.db.rollback()
                raise

    @staticmethod
    def _finish_admission_timing(timing: Dict[str, Any], started: float, manages_transaction: bool) -> Dict[str, Any]:
        out = dict(timing)
        out["admission_ms"] = _elapsed_ms(started)
        # "caller_transaction": the write lock was taken by the caller, so its wait
        # and hold are not this call's to measure (both stay None).
        out["lock_scope"] = "admission" if manages_transaction else "caller_transaction"
        out["timing_unit"] = "ms"
        out["timing_source"] = ADMISSION_TIMING_SOURCE
        out["timing_observed_at_ms"] = int(time.time() * 1000)
        return out

    def _record_denial(self, exc: ResourceGovernorError) -> None:
        """Undo the refused attempt and persist only its 'denied' row, under the same write lock.

        Before, the row was rolled back together with the attempt and never
        reached the DB. 'denied' rows are not counted by admission or rate
        limiting, and last_band stays as it was before the attempt, so no
        admission decision changes. A failure here never hides the refusal.
        """
        try:
            self.db.execute("ROLLBACK TO SAVEPOINT admission_attempt")
            self.db.execute("RELEASE SAVEPOINT admission_attempt")
            if exc.denied_event is not None:
                self.db.execute(
                    "INSERT INTO resource_governor_events(event_type, band, cpu_used_pct, ram_used_pct, active_leases, detail, created_at) "
                    "VALUES ('denied', ?, ?, ?, ?, ?, ?)",
                    exc.denied_event,
                )
                exc.denied_event = None
            self.db.commit()
        except sqlite3.Error:
            try:
                self.db.rollback()
            except sqlite3.Error:
                pass

    def _acquire_lease_locked(
        self,
        *,
        task_id: str,
        project: str,
        run_id: Optional[str] = None,
        profile: str = "default",
        activity_weight: str = "medium",
        delegation_depth: int = 0,
        parent_lease_id: Optional[str] = None,
        reserved_ram_mib: int = 0,
        os_pressure: Optional[Dict[str, Any]] = None,
        defer_denied_event: bool = False,
        timing: Optional[Dict[str, Any]] = None,
        reprobed: Optional[Tuple[SystemSnapshot, int, float, float]] = None,
        reprobe_outside_lock: bool = False,
    ) -> Dict[str, Any]:
        now_ts = time.time()
        cfg, prev_band = self.get_config()
        self.reclaim_abandoned_leases(now_ts)
        if reprobed is None:
            # Probe under the lock, as always; when CPU or RAM came back unknown,
            # the bounded re-probe (TELEMETRY_REPROBE_*) runs outside it if the
            # lock is ours, else here.
            snap = self._probe_once(timing)
            reprobes, reprobe_ms = 0, None
            if _needs_reprobe(snap):
                if reprobe_outside_lock:
                    raise _ReprobeOutsideLock(snap)
                snap, reprobes, reprobe_ms, _ = self._reprobe(snap, timing)
        else:
            snap, reprobes, reprobe_ms, read_at = reprobed
            if self._clock() - read_at > LAST_RELIABLE_READING_TTL_S:
                # The wait for the lock outlived the TTL, so the re-probe is no
                # longer this admission's reading: probe once more under the lock
                # (its native readings were remembered and age like any other).
                snap = self._safe_probe()
        view = self._telemetry_view(snap, reprobes, reprobe_ms)
        evidence_band, band = telemetry_decision_bands(snap, view, cfg, prev_band)
        decision = _decision_snapshot(snap, view)
        self.db.execute(
            "UPDATE resource_governor_config SET last_band=?, updated_at=? WHERE id=1",
            (band, _now_iso()),
        )

        active_count = int(
            self.db.execute("SELECT COUNT(*) FROM resource_governor_leases WHERE status='active'").fetchone()[0]
        )
        eff_cap = effective_concurrency_cap(band, cfg)
        cpu_source = str(getattr(snap, "cpu_source", "") or "unknown")
        # Event columns only: an unknown reading is stored as UNKNOWN_SAMPLE_PCT, never 0.
        known_cpu, known_ram, _ = _known_sample(snap)
        event_cpu, event_ram = _stored_pct(known_cpu), _stored_pct(known_ram)
        telemetry = view.to_dict()

        def _deny(reason: str, msg: str) -> None:
            # Name the reason and where the CPU and RAM figures came from, so an
            # estimate (loadavg_estimate;...) or a failed RAM probe (ram_total_mb=0)
            # is never presented as a measurement here; a degraded basis (unknown,
            # remembered reading with its age, estimate, re-probes) is named too.
            measured = "sim" if cpu_source in NATIVE_CPU_SOURCES else "nao"
            ram_measured = "sim" if known_ram is not None else "nao"
            note = view.note(with_cpu_source=False)
            message = (f"{msg} [motivo={reason} | cpu_source={cpu_source} | cpu_medida={measured}"
                       f" | ram_medida={ram_measured}{' | ' + note if note else ''}]")
            event = (band, event_cpu, event_ram, active_count, f"{reason}: {message}", now_ts)
            if not defer_denied_event:
                self.db.execute(
                    "INSERT INTO resource_governor_events(event_type, band, cpu_used_pct, ram_used_pct, active_leases, detail, created_at) "
                    "VALUES ('denied', ?, ?, ?, ?, ?, ?)",
                    event,
                )
            error = ResourceGovernorError(
                reason,
                message,
                {"band": band, "active_leases": active_count, "system": snap.to_dict(), "os_pressure": os_pressure,
                 "cpu_source": cpu_source, "cpu_medida": measured, "ram_medida": ram_measured,
                 "telemetry": telemetry},
            )
            if defer_denied_event:
                error.denied_event = event
            raise error

        if delegation_depth > cfg.max_delegation_depth:
            _deny(
                "cascade_depth_exceeded",
                f"Profundidade de delegacao {delegation_depth} excede limite {cfg.max_delegation_depth}",
            )

        recent_acquires = int(
            self.db.execute(
                "SELECT COUNT(*) FROM resource_governor_events WHERE event_type='acquired' AND created_at >= ?",
                (now_ts - cfg.rate_window_seconds,),
            ).fetchone()[0]
        )
        if recent_acquires >= cfg.max_delegations_per_window:
            _deny(
                "rate_limit_exceeded",
                f"Frequencia de solicitacoes ({recent_acquires}/{cfg.max_delegations_per_window} em {cfg.rate_window_seconds}s) excedida",
            )

        if band == SaturationBand.EMERGENCY:
            # Pressure shown by a known reading (or by an estimate) denies, whatever else is unknown.
            _deny(
                "saturation_emergency",
                f"Contencao emergencial ativa (CPU usada {_pct_text(decision.cpu_used_pct)}, "
                f"RAM usada {_pct_text(decision.ram_used_pct)})",
            )

        refusal = telemetry_refusal(activity_weight, view, evidence_band, reserved_ram_mib)
        if refusal is not None:
            _deny(refusal, _telemetry_refusal_message(refusal, activity_weight, view, reserved_ram_mib))

        if band in (SaturationBand.RESTRICTED, SaturationBand.CRITICAL) and activity_weight == "heavy":
            _deny(
                "heavy_activity_blocked",
                f"Atividade pesada bloqueada na faixa '{band}' (CPU {_pct_text(decision.cpu_used_pct)}, "
                f"RAM {_pct_text(decision.ram_used_pct)})",
            )

        if active_count >= eff_cap:
            _deny(
                "concurrency_limit",
                f"Concorrencia governada atingiu o limite efetivo ({active_count}/{eff_cap}) na faixa '{band}'",
            )

        reserved = self.db.execute(
            "SELECT COALESCE(SUM(reserved_mib), 0) FROM resource_governor_ram_reservations "
            "JOIN resource_governor_leases USING (lease_id) WHERE status='active'"
        ).fetchone()[0]
        headroom = self._admission_ram_headroom(decision, view, cfg, reserved)
        # headroom None: RAM was not read by this admission (unknown, or only a
        # remembered reading). A new reservation was refused by telemetry_refusal;
        # the reservations other leases hold cannot be checked either, so the
        # request waits as it did when unknown RAM read as 0 (unknown RAM with no
        # remembered reading never gets here with reservations held: the floor's
        # concurrency cap of 1 refuses first).
        if headroom is None and reserved:
            _deny(RAM_UNKNOWN, f"Reservas de RAM ativas ({reserved} MiB) exigem RAM medida nesta admissao "
                               f"(sonda: {view.ram.probe_source}); leitura lembrada nao basta")
        if headroom is not None and (reserved_ram_mib > headroom or (reserved and not headroom)):
            _deny("ram_reservation_limit", f"RAM solicitada: {reserved_ram_mib} MiB, disponivel: {headroom} MiB")
        lease_id = uuid.uuid4().hex[:16]
        owner_pid = os.getpid()
        owner_ident = ProcessSupervisor.capture_identity(owner_pid)
        owner_ct = owner_ident.create_time_ns if owner_ident else None
        self.db.execute(
            """INSERT INTO resource_governor_leases(
                lease_id, task_id, run_id, project, profile, activity_weight,
                owner_pid, owner_create_time, delegation_depth, parent_lease_id,
                status, acquired_at, expires_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?)""",
            (
                lease_id,
                task_id,
                run_id,
                project,
                profile,
                activity_weight,
                owner_pid,
                owner_ct,
                delegation_depth,
                parent_lease_id,
                now_ts,
                now_ts + cfg.lease_ttl_seconds,
            ),
        )
        if reserved_ram_mib:
            self.db.execute(
                "INSERT INTO resource_governor_ram_reservations(lease_id, reserved_mib) VALUES (?,?)",
                (lease_id, reserved_ram_mib),
            )
        # The lease's record of a degraded admission (unknown telemetry, remembered
        # reading, estimate, re-probes); a measured admission keeps "lease=<id>".
        note = view.note(with_cpu_source=True)
        self.db.execute(
            "INSERT INTO resource_governor_events(event_type, band, cpu_used_pct, ram_used_pct, active_leases, detail, created_at) "
            "VALUES ('acquired', ?, ?, ?, ?, ?, ?)",
            (band, event_cpu, event_ram, active_count + 1,
             f"lease={lease_id}" + (f" [{note}]" if note else ""), now_ts),
        )
        if os_pressure and os_pressure.get("level") not in (None, "normal"):
            dims = ",".join(sorted(sig["dimension"] for sig in os_pressure.get("signals", []))) or "probe"
            self.db.execute(
                "INSERT INTO resource_governor_events(event_type, band, cpu_used_pct, ram_used_pct, active_leases, detail, created_at) "
                "VALUES ('os_pressure_advisory', ?, ?, ?, ?, ?, ?)",
                (band, event_cpu, event_ram, active_count + 1,
                 f"lease={lease_id} level={os_pressure['level']} dims={dims}", now_ts),
            )
        return {
            "lease_id": lease_id,
            "band": band,
            "effective_concurrency_cap": eff_cap,
            "effective_worker_cpu_cap_pct": effective_worker_cpu_cap(band, cfg),
            "worker_max_subprocesses": cfg.worker_max_subprocesses,
            "coordinator_max_subprocesses": cfg.coordinator_max_subprocesses,
            "os_pressure": os_pressure,
            "telemetry": telemetry,
            "telemetry_policy": view.policy,
            "admitted_under_unknown_telemetry": view.policy == TelemetryPolicy.UNKNOWN_RESTRICTED,
        }

    def attach_worker(self, lease_id: str, worker_pid: int, worker_create_time: Optional[int]) -> None:
        self.db.execute(
            "UPDATE resource_governor_leases SET worker_pid=?, worker_create_time=? WHERE lease_id=? AND status='active'",
            (worker_pid, worker_create_time, lease_id),
        )

    def release_lease(self, lease_id: str) -> None:
        self.db.execute(
            "UPDATE resource_governor_leases SET status='released', released_at=? WHERE lease_id=? AND status='active'",
            (time.time(), lease_id),
        )
        if self._owns_db:
            self.db.commit()

    def record_diagnostic_event(self, event_type: str, detail: Dict[str, Any]) -> Optional[int]:
        """Append a diagnostic row to resource_governor_events and return its id.

        Only diagnostic types are accepted, so this can never forge the
        'acquired'/'denied' rows that admission and rate limiting count.
        """
        if event_type not in DIAGNOSTIC_EVENT_TYPES:
            raise ValueError(f"Tipo de evento de diagnostico invalido: {event_type}")
        _, band = self.get_config()
        cpu_used: Optional[float] = None
        ram_used: Optional[float] = None
        try:
            snap = self._probe_fn()
        except Exception as exc:
            problems = [type(exc).__name__]
        else:
            cpu_used, ram_used, problems = _known_sample(snap)
        payload = dict(detail)
        if cpu_used is None:
            payload["cpu_used_pct"] = None
        if ram_used is None:
            payload["ram_used_pct"] = None
        if problems:
            payload["probe_error"] = "; ".join(problems)
        active = int(
            self.db.execute("SELECT COUNT(*) FROM resource_governor_leases WHERE status='active'").fetchone()[0]
        )
        external_transaction = self.db.in_transaction
        cur = self.db.execute(
            "INSERT INTO resource_governor_events(event_type, band, cpu_used_pct, ram_used_pct, active_leases, detail, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                event_type,
                band,
                _stored_pct(cpu_used),
                _stored_pct(ram_used),
                active,
                json.dumps(payload, sort_keys=True),
                time.time(),
            ),
        )
        if self._owns_db or not external_transaction:
            self.db.commit()
        return cur.lastrowid

    def update_diagnostic_event(self, event_id: int, detail: Dict[str, Any]) -> None:
        """Rewrite the detail of a diagnostic row (e.g. the final hit count of a lease).

        The unknown-sample markers written by record_diagnostic_event are kept,
        so a row stored with UNKNOWN_SAMPLE_PCT never loses its explanation.
        """
        external_transaction = self.db.in_transaction
        types = sorted(DIAGNOSTIC_EVENT_TYPES)
        type_filter = "event_type IN (" + ",".join("?" for _ in types) + ")"
        payload = dict(detail)
        row = self.db.execute(
            f"SELECT detail FROM resource_governor_events WHERE id=? AND {type_filter}", (event_id, *types)
        ).fetchone()
        try:
            previous = json.loads(row[0]) if row and row[0] else {}
        except ValueError:
            previous = {}
        if isinstance(previous, dict):
            for key in _UNKNOWN_SAMPLE_KEYS:
                if key in previous and key not in payload:
                    payload[key] = previous[key]
        self.db.execute(
            f"UPDATE resource_governor_events SET detail=? WHERE id=? AND {type_filter}",
            (json.dumps(payload, sort_keys=True), event_id, *types),
        )
        if self._owns_db or not external_transaction:
            self.db.commit()

    def release_for_run(self, run_id: str) -> None:
        self.db.execute(
            "UPDATE resource_governor_leases SET status='released', released_at=? WHERE run_id=? AND status='active'",
            (time.time(), run_id),
        )
        if self._owns_db:
            self.db.commit()

    def rebalance_active_job(self, job_handle: Optional[int], lease_id: Optional[str] = None) -> Dict[str, Any]:
        """Dynamically throttle an already-active Win32 Job Object based on current load & active leases.

        One probe, no re-probe (the next call, a second later, is the re-probe);
        a failing probe never raises here. With CPU and RAM both read by this
        probe the cap follows the band as before. Otherwise (a metric unknown,
        only remembered, or CPU a loadavg estimate) the cap the Job has now is
        kept: it is lowered only when the readings available show a band whose
        cap is below it, never raised, and left untouched when the Job's cap
        cannot be read (cpu_cap_kept, operator decision 02/12, rev 41). The
        stored band is then never lowered either.

        probe_duration_ms in the result is the wall time of the probe_fn call
        measured here with time.perf_counter (measurement only, not persisted).
        """
        cfg, prev_band = self.get_config()
        t0 = time.perf_counter()
        snap = self._safe_probe()
        probe_ms = _elapsed_ms(t0)
        view = self._telemetry_view(snap, 0, None)
        measured = view.policy == TelemetryPolicy.MEASURED
        evidence_band, band = telemetry_decision_bands(snap, view, cfg, prev_band)
        if not measured:
            band = _at_least(band, prev_band)
        self.db.execute(
            "UPDATE resource_governor_config SET last_band=?, updated_at=? WHERE id=1",
            (band, _now_iso()),
        )
        active_count = max(
            1,
            int(self.db.execute("SELECT COUNT(*) FROM resource_governor_leases WHERE status='active'").fetchone()[0]),
        )
        job = os.name == "nt" and bool(job_handle)
        applied = kept = False
        if measured:
            per_job_cap: Optional[float] = _per_job_cpu_cap(band, cfg, active_count)
            if job:
                applied = WindowsProcessController.set_job_cpu_rate(job_handle, per_job_cap)
        else:
            # Only what the readings show may lower the cap; the unknown floor alone never moves it.
            shown, _ = band_shown_by_readings(_decision_snapshot(snap, view), cfg, prev_band)
            current = query_job_cpu_rate(job_handle) if job else None
            tighter = None if shown is None else _per_job_cpu_cap(shown, cfg, active_count)
            if current is not None and tighter is not None and tighter < current:
                per_job_cap = tighter
                applied = WindowsProcessController.set_job_cpu_rate(job_handle, tighter)
            else:
                per_job_cap, kept = current, True
        if self._owns_db:
            self.db.commit()
        return {
            "band": band,
            "active_leases": active_count,
            # The cap in force after this call; None when it was kept and could not be read.
            "applied_cpu_cap_pct": per_job_cap,
            "job_updated": applied,
            "cpu_cap_kept": kept,
            "telemetry": {**view.to_dict(), "evidence_band": evidence_band},
            "lease_id": lease_id,
            "probe_duration_ms": probe_ms,
            "probe_duration_source": ADMISSION_TIMING_SOURCE,
        }
