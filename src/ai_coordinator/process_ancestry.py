"""Verified parent-process ancestry, safe against PID reuse.

A parent PID recorded by the OS can outlive its process: once the parent
exits, the PID may be handed to an unrelated, younger process. Every hop of
the walk therefore checks creation times; a "parent" created after its child
is a reused PID and ends the walk instead of being followed.

Used by the governor to decide whether a caller runs inside a governed lease.
On Windows the other members of the caller's immediate Job Object are walked
too (walk_caller_job_members), because an orphan whose parent exited keeps
running inside the governed Job even though its parent chain is broken.
Any failure to read the process table raises ``AncestryUnavailable`` so callers
can fail closed.
"""
from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import subprocess
from typing import Callable, Dict, List, Optional, Tuple

from .process import PosixProcessController  # same creation-time unit as lease identities

DEFAULT_MAX_DEPTH = 64

if os.name == "nt":
    import ctypes
    import ctypes.wintypes as wintypes

    _TH32CS_SNAPPROCESS = 0x00000002
    _PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    _ERROR_NO_MORE_FILES = 18
    _INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
    _EPOCH_AS_FILETIME = 116444736000000000  # 100ns intervals from 1601-01-01 to 1970-01-01

    class _FILETIME(ctypes.Structure):
        _fields_ = [
            ("dwLowDateTime", wintypes.DWORD),
            ("dwHighDateTime", wintypes.DWORD),
        ]

    class _PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_size_t),  # ULONG_PTR
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", wintypes.LONG),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * 260),
        ]

    # Private kernel32 instance: these prototypes never collide with the shared
    # ctypes.windll.kernel32 singleton that other modules (and tests) configure.
    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)

    _k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    _k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE

    _k32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
    _k32.Process32FirstW.restype = wintypes.BOOL

    _k32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
    _k32.Process32NextW.restype = wintypes.BOOL

    _k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _k32.OpenProcess.restype = wintypes.HANDLE

    _k32.GetProcessTimes.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(_FILETIME),
        ctypes.POINTER(_FILETIME),
        ctypes.POINTER(_FILETIME),
        ctypes.POINTER(_FILETIME),
    ]
    _k32.GetProcessTimes.restype = wintypes.BOOL

    _k32.CloseHandle.argtypes = [wintypes.HANDLE]
    _k32.CloseHandle.restype = wintypes.BOOL

    # Job membership of the caller (see walk_caller_job_members).
    _JOB_OBJECT_BASIC_PROCESS_ID_LIST = 3
    _ERROR_MORE_DATA = 234

    # Pseudo-handle -1: restype HANDLE keeps it pointer-sized on x64.
    _k32.GetCurrentProcess.argtypes = []
    _k32.GetCurrentProcess.restype = wintypes.HANDLE

    _k32.IsProcessInJob.argtypes = [wintypes.HANDLE, wintypes.HANDLE, ctypes.POINTER(wintypes.BOOL)]
    _k32.IsProcessInJob.restype = wintypes.BOOL

    _k32.QueryInformationJobObject.argtypes = [
        wintypes.HANDLE,                 # hJob (NULL = the caller's immediate Job)
        ctypes.c_int,                    # JOBOBJECTINFOCLASS
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
    ]
    _k32.QueryInformationJobObject.restype = wintypes.BOOL

    def _process_id_list_type(capacity: int) -> type:
        class _JOBOBJECT_BASIC_PROCESS_ID_LIST(ctypes.Structure):
            _fields_ = [
                ("NumberOfAssignedProcesses", wintypes.DWORD),
                ("NumberOfProcessIdsInList", wintypes.DWORD),
                ("ProcessIdList", ctypes.c_size_t * capacity),  # ULONG_PTR[]
            ]
        return _JOBOBJECT_BASIC_PROCESS_ID_LIST


class AncestryUnavailable(OSError):
    """The process ancestry could not be determined; callers must fail closed."""


@dataclass(frozen=True)
class AncestorProcess:
    pid: int
    # Same unit as ProcessSupervisor.capture_identity; None when the OS refused
    # to report it (e.g. access denied to a process of another user).
    create_time_ns: Optional[int]


@dataclass(frozen=True)
class ProcessAncestry:
    """chain[0] is the inspected process itself, then its parent, and so on.

    dangling_parent_pid is the parent PID recorded by the OS for the last chain
    member when that parent has exited (Windows keeps the stale PID; POSIX
    reparents instead) or its PID now names a younger process.
    dangling_child_create_time_ns is the newest known creation time at or below
    that point: the dead parent was created no later than it.
    """

    chain: Tuple[AncestorProcess, ...]
    dangling_parent_pid: Optional[int] = None
    dangling_child_create_time_ns: Optional[int] = None


def _walk_chain(
    start_pid: int,
    *,
    parent_of: Callable[[int], Optional[int]],
    exists: Callable[[int], bool],
    creation_time: Callable[[int], Optional[int]],
    max_depth: int = DEFAULT_MAX_DEPTH,
    newer_parent_is_reuse: bool = True,
) -> ProcessAncestry:
    """OS-independent walk; the three readers raise AncestryUnavailable on failure.

    parent_of returns None when the process is not in the table any more.

    newer_parent_is_reuse: on Windows a parent younger than its child is a PID
    reused after the real parent exited, which ends the walk. POSIX reparents
    orphans to an older process instead, so there a younger parent only comes
    from an untrustworthy clock reading (macOS ps lstart is naive local time:
    in the repeated DST hour a process can look one hour older than it is; a
    wall-clock step does the same) or a race with an exiting parent. Callers
    pass False there and the hop is indeterminate (AncestryUnavailable).
    """
    own_ct = creation_time(start_pid)
    if not own_ct or own_ct <= 0:
        raise AncestryUnavailable(f"horario de criacao do processo {start_pid} indisponivel")
    chain: List[AncestorProcess] = [AncestorProcess(start_pid, own_ct)]
    visited = {start_pid}
    # Newest creation time known at or below the current hop: every ancestor
    # must be at least as old, even across hops whose own time is unreadable.
    bound = own_ct
    pid = start_pid
    for _ in range(max_depth):
        ppid = parent_of(pid)
        if ppid is None:
            raise AncestryUnavailable(f"processo {pid} saiu da tabela durante a verificacao")
        if ppid <= 0 or ppid == pid or ppid in visited:
            # Root of the tree, or a cycle that only a stale parent link can form.
            return ProcessAncestry(tuple(chain))
        if not exists(ppid):
            return ProcessAncestry(tuple(chain), ppid, bound)
        pct = creation_time(ppid)
        if pct is not None and pct > 0 and pct > bound:
            if not newer_parent_is_reuse:
                raise AncestryUnavailable(
                    f"processo pai {ppid} parece mais novo que o descendente {pid}; horario de criacao "
                    "nao confiavel (fuso/horario de verao, ajuste de relogio ou pai encerrando)"
                )
            # A parent younger than its child: the real parent exited and the PID was reused.
            return ProcessAncestry(tuple(chain), ppid, bound)
        known = pct if pct is not None and pct > 0 else None
        chain.append(AncestorProcess(ppid, known))
        visited.add(ppid)
        if known is not None:
            bound = known
        pid = ppid
    raise AncestryUnavailable(f"cadeia de processos excede {max_depth} niveis")


def _windows_parent_table() -> Dict[int, int]:
    handle = _k32.CreateToolhelp32Snapshot(_TH32CS_SNAPPROCESS, 0)
    if not handle or handle == _INVALID_HANDLE_VALUE:
        raise AncestryUnavailable(f"CreateToolhelp32Snapshot falhou (winerror={ctypes.get_last_error()})")
    table: Dict[int, int] = {}
    try:
        entry = _PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(_PROCESSENTRY32W)
        ok = _k32.Process32FirstW(handle, ctypes.byref(entry))
        while ok:
            table[int(entry.th32ProcessID)] = int(entry.th32ParentProcessID)
            ok = _k32.Process32NextW(handle, ctypes.byref(entry))
        error = ctypes.get_last_error()
        if error != _ERROR_NO_MORE_FILES:
            raise AncestryUnavailable(f"Process32NextW falhou (winerror={error})")
    finally:
        _k32.CloseHandle(handle)
    if not table:
        raise AncestryUnavailable("Toolhelp32 devolveu uma tabela de processos vazia")
    return table


def _windows_creation_time(pid: int) -> Optional[int]:
    """Unix ns, computed exactly like WindowsProcessController.get_creation_time."""
    handle = _k32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return None
    try:
        created, exited, kernel, user = _FILETIME(), _FILETIME(), _FILETIME(), _FILETIME()
        if not _k32.GetProcessTimes(
            handle, ctypes.byref(created), ctypes.byref(exited), ctypes.byref(kernel), ctypes.byref(user)
        ):
            return None
        filetime_100ns = (int(created.dwHighDateTime) << 32) + int(created.dwLowDateTime)
        return (filetime_100ns - _EPOCH_AS_FILETIME) * 100
    finally:
        _k32.CloseHandle(handle)


def _posix_parent_of(pid: int) -> Optional[int]:
    if pid == os.getpid():
        return os.getppid()
    if Path("/proc/self/stat").is_file():
        try:
            content = Path(f"/proc/{pid}/stat").read_text(encoding="ascii", errors="replace")
        except FileNotFoundError:
            return None
        except OSError as exc:
            raise AncestryUnavailable(f"/proc/{pid}/stat ilegivel: {exc}") from exc
        fields = content[content.rfind(")") + 1:].split()
        try:
            return int(fields[1])
        except (IndexError, ValueError) as exc:
            raise AncestryUnavailable(f"/proc/{pid}/stat sem ppid") from exc
    try:
        out = subprocess.run(["ps", "-o", "ppid=", "-p", str(pid)], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError) as exc:
        raise AncestryUnavailable(f"ps indisponivel: {exc}") from exc
    text = out.stdout.strip()
    if not text:
        return None  # ps exits 1 with no output when the PID does not exist
    try:
        return int(text.split()[0])
    except ValueError as exc:
        raise AncestryUnavailable(f"ps devolveu ppid invalido: {text[:40]!r}") from exc


def _posix_exists(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True  # exists, owned by another user
    except OSError as exc:
        raise AncestryUnavailable(f"kill(0) falhou para {pid}: {exc}") from exc
    return True


def walk_process_ancestry(pid: Optional[int] = None, *, max_depth: int = DEFAULT_MAX_DEPTH) -> ProcessAncestry:
    """Walk the verified ancestry of ``pid`` (default: the calling process)."""
    start = os.getpid() if pid is None else int(pid)
    if os.name == "nt":
        table = _windows_parent_table()
        if start not in table:
            raise AncestryUnavailable(f"processo {start} ausente da tabela Toolhelp32")
        return _walk_chain(
            start,
            parent_of=table.get,
            exists=table.__contains__,
            creation_time=_windows_creation_time,
            max_depth=max_depth,
        )
    return _walk_chain(
        start,
        parent_of=_posix_parent_of,
        exists=_posix_exists,
        creation_time=PosixProcessController.get_creation_time,
        max_depth=max_depth,
        newer_parent_is_reuse=False,
    )


def _windows_job_member_pids() -> Optional[List[int]]:
    """PIDs in the caller's immediate Job Object, or None when it is in no Job."""
    in_job = wintypes.BOOL(0)
    if not _k32.IsProcessInJob(_k32.GetCurrentProcess(), None, ctypes.byref(in_job)):
        raise AncestryUnavailable(f"IsProcessInJob falhou (winerror={ctypes.get_last_error()})")
    if not in_job.value:
        return None
    capacity = 256
    for _ in range(8):
        listing = _process_id_list_type(capacity)()
        returned = wintypes.DWORD(0)
        if _k32.QueryInformationJobObject(
            None, _JOB_OBJECT_BASIC_PROCESS_ID_LIST, ctypes.byref(listing), ctypes.sizeof(listing),
            ctypes.byref(returned),
        ):
            count = min(int(listing.NumberOfProcessIdsInList), capacity)
            return [int(listing.ProcessIdList[index]) for index in range(count)]
        error = ctypes.get_last_error()
        if error != _ERROR_MORE_DATA:
            raise AncestryUnavailable(f"QueryInformationJobObject(lista de processos) falhou (winerror={error})")
        capacity = max(capacity * 2, int(listing.NumberOfAssignedProcesses) + 64)
    raise AncestryUnavailable("a lista de processos do Job nao coube no buffer apos varias tentativas")


def walk_caller_job_members(*, max_depth: int = DEFAULT_MAX_DEPTH) -> Optional[List[ProcessAncestry]]:
    """Verified ancestry of every other process in the caller's immediate Job (Windows).

    The parent chain of the caller breaks when an intermediate process exits
    (``cmd /c start``, ``Start-Process``), but the orphan stays inside the Job
    it was created in, next to the governed client. Returns None when the
    caller is in no Job, and always on POSIX, which has no Job objects.

    Members that exited before they could be read are skipped. A member whose
    own creation time cannot be read is reported as a one-element chain with
    an unknown time, so a PID match against a lease stays indeterminate.
    Raises AncestryUnavailable when the Job or the process table cannot be read.
    """
    if os.name != "nt":
        return None
    members = _windows_job_member_pids()
    if members is None:
        return None
    table = _windows_parent_table()
    times: Dict[int, Optional[int]] = {}

    def creation_time(pid: int) -> Optional[int]:
        if pid not in times:
            times[pid] = _windows_creation_time(pid)
        return times[pid]

    own = os.getpid()
    walks: List[ProcessAncestry] = []
    for pid in members:
        if pid == own or pid not in table:
            continue  # the caller was walked already; a missing member has exited
        try:
            walks.append(_walk_chain(
                pid, parent_of=table.get, exists=table.__contains__, creation_time=creation_time,
                max_depth=max_depth,
            ))
        except AncestryUnavailable:
            walks.append(ProcessAncestry((AncestorProcess(pid, None),)))
    return walks
