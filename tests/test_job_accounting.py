"""Job accounting reader: CPU, processes, I/O and peak memory of a Job, read without the governor DB."""
import os
import subprocess
import sys

import pytest

from ai_coordinator import process
from ai_coordinator.process import JOB_ACCOUNTING_FIELDS, query_job_accounting

windows_only = pytest.mark.skipif(os.name != "nt", reason="Job Objects are Windows-only")

MIB = 1024 * 1024
NOT_A_JOB = 0x7FFFFFFC  # a handle value that is not an open Job in this process

# Burns about 0.3 s of CPU (user + kernel, as the process sees it) and keeps
# 64 MiB of written, committed memory alive while doing so.
CHILD = (
    "import time\n"
    "block = b'x' * (64 * 1024 * 1024)\n"
    "start = time.process_time()\n"
    "while time.process_time() - start < 0.3:\n"
    "    pass\n"
    "assert len(block) == 64 * 1024 * 1024\n"
)


def _run_in_new_job(code, *args):
    """Run a child inside a fresh Job (suspended, assigned, resumed) and return the open Job handle."""
    from ai_coordinator.process import CREATE_SUSPENDED, WindowsProcessController

    job = WindowsProcessController.create_job_object(kill_on_close=True)
    assert job
    proc = subprocess.Popen([sys.executable, "-I", "-S", "-c", code, *map(str, args)],
                            creationflags=CREATE_SUSPENDED)
    try:
        assert WindowsProcessController.assign_to_job(job, proc.pid, proc_handle=proc._handle)
        assert WindowsProcessController.resume_process(proc._handle)
        assert proc.wait(timeout=60) == 0
    except BaseException:
        proc.kill()
        proc.wait(timeout=10)
        WindowsProcessController.close_handle(job)
        raise
    return job


@windows_only
def test_reads_cpu_processes_and_peak_memory_of_a_finished_job():
    from ai_coordinator.process import WindowsProcessController

    job = _run_in_new_job(CHILD)
    try:
        info = query_job_accounting(job)
    finally:
        WindowsProcessController.close_handle(job)
    assert info is not None
    assert set(JOB_ACCOUNTING_FIELDS) <= set(info)
    assert info["source"] == "QueryInformationJobObject"
    assert isinstance(info["observed_at_ms"], int)
    assert info["cpu_user_s"] + info["cpu_kernel_s"] >= 0.2
    assert info["total_processes"] >= 1
    assert info["active_processes"] is not None and info["terminated_processes"] is not None
    assert info["peak_job_memory_bytes"] >= 64 * MIB
    assert info["peak_process_memory_bytes"] >= 64 * MIB
    for key in ("read_bytes", "write_bytes", "read_ops", "write_ops"):
        assert isinstance(info[key], int) and info[key] >= 0


# Writes a known 4 MiB payload to a file with one unbuffered write, then reads it back.
IO_PAYLOAD = 4 * MIB
IO_CHILD = (
    "import sys\n"
    f"payload = bytes(range(256)) * ({IO_PAYLOAD} // 256)\n"
    "with open(sys.argv[1], 'wb', buffering=0) as f:\n"
    "    assert f.write(payload) == len(payload)\n"
    "with open(sys.argv[1], 'rb', buffering=0) as f:\n"
    "    assert f.read() == payload\n"
)


@windows_only
def test_io_counters_see_a_known_payload_in_bytes_and_operations(tmp_path):
    from ai_coordinator.process import WindowsProcessController

    job = _run_in_new_job(IO_CHILD, tmp_path / "payload.bin")
    try:
        info = query_job_accounting(job)
    finally:
        WindowsProcessController.close_handle(job)
    assert info is not None
    # Lower bounds only (interpreter start-up adds its own I/O), but byte counts and
    # operation counts must land in their own fields: a swap or a wrong offset fails here.
    assert info["write_bytes"] >= IO_PAYLOAD and info["read_bytes"] >= IO_PAYLOAD
    assert info["write_ops"] >= 1 and info["read_ops"] >= 1
    assert info["write_bytes"] > info["write_ops"] and info["read_bytes"] > info["read_ops"]
    assert info["read_ops"] < IO_PAYLOAD and info["write_ops"] < IO_PAYLOAD


@windows_only
def test_process_lifetime_is_read_only_after_exit():
    from ai_coordinator.process import PROCESS_LIFETIME_SCOPE, query_process_lifetime

    proc = subprocess.Popen([sys.executable, "-I", "-S", "-c", "import time; time.sleep(0.5)"])
    try:
        # ExitTime is undefined while the process runs: unknown, not a guess.
        assert query_process_lifetime(proc._handle) is None
        assert proc.wait(timeout=60) == 0
        lifetime = query_process_lifetime(proc._handle)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=10)
    assert lifetime is not None
    assert lifetime["lifetime_s"] >= 0.45  # slept 0.5 s; FILETIME has system-clock granularity
    assert lifetime["source"] == "GetProcessTimes" and lifetime["scope"] == PROCESS_LIFETIME_SCOPE
    assert isinstance(lifetime["observed_at_ms"], int)


@pytest.mark.parametrize("handle", [None, 0])
def test_process_lifetime_without_a_handle_is_none(handle):
    assert process.query_process_lifetime(handle) is None


@windows_only
def test_a_failed_query_leaves_its_fields_unknown_not_zero(monkeypatch):
    from ai_coordinator.process import WindowsProcessController

    real = process._jobdiag_k32.QueryInformationJobObject

    def no_extended_limits(handle, info_class, buffer, size, returned):
        if info_class == process.JobObjectExtendedLimitInformation:
            return 0
        return real(handle, info_class, buffer, size, returned)

    job = _run_in_new_job("pass")
    try:
        monkeypatch.setattr(process._jobdiag_k32, "QueryInformationJobObject", no_extended_limits)
        info = query_job_accounting(job)
    finally:
        monkeypatch.undo()
        WindowsProcessController.close_handle(job)
    assert info is not None and info["total_processes"] >= 1
    assert info["peak_job_memory_bytes"] is None and info["peak_process_memory_bytes"] is None


@pytest.mark.parametrize("handle", [None, 0, NOT_A_JOB])
def test_bad_or_missing_handle_returns_none(handle):
    assert query_job_accounting(handle) is None


@windows_only
def test_extended_limit_struct_names_the_documented_peak_fields():
    names = [name for name, _ in process.JOBOBJECT_EXTENDED_LIMIT_INFORMATION._fields_]
    assert names[-2:] == ["PeakProcessMemoryUsed", "PeakJobMemoryUsed"]
    # x64 layout from the SDK: 64-byte basic limits + 48-byte IO_COUNTERS + 4 SIZE_T.
    if sys.maxsize > 2**32:
        assert process.ctypes.sizeof(process.JOBOBJECT_EXTENDED_LIMIT_INFORMATION) == 144
        assert process.ctypes.sizeof(process.JOBOBJECT_BASIC_AND_IO_ACCOUNTING_INFORMATION) == 96
