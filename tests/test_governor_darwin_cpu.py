"""Synthetic Darwin CPU ticks: the host_processor_info delta code runs on every OS.

The raw tick reader (or libSystem itself) and sleep are replaced, so wraparound,
nice accounting, per-CPU summing and labelled fallbacks are checked without a Mac.
"""
import ctypes
import types

import pytest

from ai_coordinator import governor

WRAP = 1 << 32


def _feed(monkeypatch, *samples):
    """Each sample is one CPU's (user, system, idle, nice) or a tuple of such per-CPU tuples."""
    normalized = [sample if isinstance(sample[0], tuple) else (sample,) for sample in samples]
    pending = iter(normalized)
    monkeypatch.setattr(governor, "_read_darwin_cpu_ticks", lambda: next(pending))
    slept = []
    monkeypatch.setattr(governor.time, "sleep", slept.append)
    return slept


class _NoProcStat:
    """Stands in for pathlib.Path inside governor: /proc/stat never exists."""

    def __init__(self, *_args):
        pass

    def is_file(self):
        return False


def _as_darwin(monkeypatch, loadavg=(2.0, 1.0, 0.5), cores=4):
    """Make _sample_posix_cpu_detailed take the Darwin branch on any host."""
    monkeypatch.setattr(governor, "sys", types.SimpleNamespace(platform="darwin"))
    monkeypatch.setattr(governor, "Path", _NoProcStat)

    def getloadavg():
        if loadavg is None:
            raise OSError("getloadavg unavailable")
        return loadavg

    monkeypatch.setattr(governor, "os", types.SimpleNamespace(getloadavg=getloadavg, cpu_count=lambda: cores))


def test_counter_wraparound_at_2_pow_32(monkeypatch):
    slept = _feed(monkeypatch, (WRAP - 100, 50, WRAP - 10, 0), (100, 150, 30, 0))
    # deltas: user 200, system 100, idle 40, nice 0 -> 300 busy of 340
    assert governor._sample_darwin_cpu(0.12) == 88.24
    assert slept == [0.12]


def test_every_counter_may_wrap_independently(monkeypatch):
    _feed(monkeypatch, (WRAP - 1, WRAP - 2, WRAP - 3, WRAP - 4), (9, 8, 47, 16))
    # deltas: user 10, system 10, idle 50, nice 20 -> 40 busy of 90
    assert governor._sample_darwin_cpu(0.12) == round(40 / 90 * 100, 2)


def test_nice_ticks_count_as_busy(monkeypatch):
    _feed(monkeypatch, (0, 0, 0, 0), (10, 10, 60, 20))
    assert governor._sample_darwin_cpu(0.12) == 40.0
    _feed(monkeypatch, (5, 5, 5, 5), (5, 5, 55, 55))
    assert governor._sample_darwin_cpu(0.12) == 50.0


def test_idle_only_and_busy_only_bounds(monkeypatch):
    _feed(monkeypatch, (1, 1, 1, 1), (1, 1, 101, 1))
    assert governor._sample_darwin_cpu(0.12) == 0.0
    _feed(monkeypatch, (1, 1, 1, 1), (51, 51, 1, 1))
    assert governor._sample_darwin_cpu(0.12) == 100.0


def test_ticks_of_every_cpu_are_summed(monkeypatch):
    # cpu0 fully busy (100 ticks), cpu1 idle (100 ticks) wrapping on its own: 50% overall.
    _feed(monkeypatch, ((0, 0, 0, 0), (0, 0, WRAP - 40, 0)), ((60, 40, 0, 0), (0, 0, 60, 0)))
    assert governor._sample_darwin_cpu(0.12) == 50.0
    # Weighted by ticks, not averaged per CPU: 30 busy of 120.
    _feed(monkeypatch, ((0, 0, 0, 0), (0, 0, 0, 0)), ((30, 0, 0, 0), (0, 0, 90, 0)))
    assert governor._sample_darwin_cpu(0.12) == 25.0


def test_cpu_count_change_between_reads_is_an_error(monkeypatch):
    _feed(monkeypatch, ((0, 0, 0, 0), (0, 0, 0, 0)), (10, 0, 10, 0))
    with pytest.raises(OSError, match="cpu count changed 2 -> 1"):
        governor._sample_darwin_cpu(0.12)


def test_short_window_still_sleeps_the_minimum(monkeypatch):
    slept = _feed(monkeypatch, (0, 0, 0, 0), (1, 0, 1, 0))
    governor._sample_darwin_cpu(0.0)
    assert slept == [0.02]


def test_zero_delta_is_an_error_not_zero_percent(monkeypatch):
    _feed(monkeypatch, (7, 7, 7, 7), (7, 7, 7, 7))
    with pytest.raises(OSError, match="no tick delta"):
        governor._sample_darwin_cpu(0.12)


def test_zero_delta_falls_back_to_a_labelled_loadavg_estimate(monkeypatch):
    _feed(monkeypatch, (7, 7, 7, 7), (7, 7, 7, 7))
    _as_darwin(monkeypatch, loadavg=(2.0, 1.0, 0.5), cores=4)
    value, source = governor._sample_posix_cpu_detailed(0.12)
    assert value == 50.0
    assert source == "loadavg_estimate;host_processor_info_error=OSError: host_processor_info reported no tick delta"


def test_fallback_without_loadavg_is_labelled_unavailable(monkeypatch):
    _feed(monkeypatch, (7, 7, 7, 7), (7, 7, 7, 7))
    _as_darwin(monkeypatch, loadavg=None)
    value, source = governor._sample_posix_cpu_detailed(0.12)
    assert value is None  # unknown, never 0
    assert source.startswith("unavailable;loadavg_error=OSError")
    assert "host_processor_info_error=OSError: host_processor_info reported no tick delta" in source


def test_native_darwin_reading_is_labelled_host_processor_info(monkeypatch):
    _feed(monkeypatch, (0, 0, 0, 0), (25, 25, 50, 0))
    _as_darwin(monkeypatch)
    assert governor._sample_posix_cpu_detailed(0.12) == (50.0, "host_processor_info")
    assert "host_processor_info" in governor.NATIVE_CPU_SOURCES


class _FakeLibSystem:
    """host_processor_info/vm_deallocate double that writes through the same
    out-pointers libSystem would and checks every array is handed back.

    Each call answers the next sample (a list of per-CPU tick tuples); the last
    one repeats."""

    HOST, TASK = 4242, 77

    def __init__(self, *samples, cpus=None, values=None, rc=0, null_array=False):
        self.samples = list(samples)
        self.cpus, self.values = cpus, values
        self.rc, self.null_array = rc, null_array
        self.calls = 0
        self.arrays = []
        self.deallocated = []

    def host_processor_info(self, host, flavor, cpu_count_ref, info_ref, info_count_ref):
        self.calls += 1
        assert (host, flavor) == (self.HOST, governor._DARWIN_PROCESSOR_CPU_LOAD_INFO)
        if self.rc:
            return self.rc
        per_cpu = self.samples[min(self.calls, len(self.samples)) - 1]
        # integer_t on the wire: unsigned counters come back as signed 32-bit values.
        flat = [ctypes.c_int32(value & 0xFFFFFFFF).value for cpu in per_cpu for value in cpu]
        array = (ctypes.c_int32 * max(1, len(flat)))(*flat)
        self.arrays.append(array)
        cpu_count_ref._obj.value = len(per_cpu) if self.cpus is None else self.cpus
        info_count_ref._obj.value = len(flat) if self.values is None else self.values
        if not self.null_array:
            info_ref._obj.contents = ctypes.c_int32.from_buffer(array)
        return 0

    def vm_deallocate(self, task, address, size):
        self.deallocated.append((task, address, size))
        return 0


def _with_lib(monkeypatch, lib):
    monkeypatch.setattr(governor, "_darwin_host_cpu_handles", lambda: (lib, lib.HOST, lib.TASK))


def test_raw_reader_parses_every_cpu_and_returns_the_array(monkeypatch):
    lib = _FakeLibSystem([(WRAP - 1, 2, 3, 4), (5, 6, 7, 8)])
    _with_lib(monkeypatch, lib)
    assert governor._read_darwin_cpu_ticks() == ((WRAP - 1, 2, 3, 4), (5, 6, 7, 8))
    assert lib.calls == 1
    assert lib.deallocated == [(lib.TASK, ctypes.addressof(lib.arrays[0]), 8 * ctypes.sizeof(ctypes.c_int32))]


@pytest.mark.parametrize("cpus,values", [(1, 0), (1, 3), (2, 7), (0, 0)])
def test_raw_reader_rejects_a_state_count_other_than_four_per_cpu(monkeypatch, cpus, values):
    lib = _FakeLibSystem([(1, 2, 3, 4), (5, 6, 7, 8)], cpus=cpus, values=values)
    _with_lib(monkeypatch, lib)
    with pytest.raises(OSError, match=f"cpus={cpus} count={values}, expected 4 per cpu"):
        governor._read_darwin_cpu_ticks()
    # Even a rejected answer is handed back to the kernel.
    assert lib.deallocated == [(lib.TASK, ctypes.addressof(lib.arrays[0]), values * ctypes.sizeof(ctypes.c_int32))]


def test_raw_reader_failures_never_deallocate_what_was_not_returned(monkeypatch):
    lib = _FakeLibSystem([(1, 2, 3, 4)], rc=5)
    _with_lib(monkeypatch, lib)
    with pytest.raises(OSError, match="kern_return=5"):
        governor._read_darwin_cpu_ticks()
    lib = _FakeLibSystem([(1, 2, 3, 4)], null_array=True)
    _with_lib(monkeypatch, lib)
    with pytest.raises(OSError, match="returned no array"):
        governor._read_darwin_cpu_ticks()
    assert lib.deallocated == []


def test_back_to_back_probes_measure_through_the_native_call(monkeypatch):
    """xnu served host_statistics from a machine-wide per-second cache after 2..10
    calls, so a second probe within the same second read identical ticks and fell
    back to the loadavg estimate. host_processor_info answers every call afresh."""
    lib = _FakeLibSystem(
        [(0, 0, 0, 0), (0, 0, 0, 0)],
        [(50, 0, 0, 0), (0, 0, 50, 0)],
        [(50, 0, 0, 0), (0, 0, 50, 0)],
        [(80, 10, 0, 0), (0, 0, 110, 0)],
    )
    assert not hasattr(lib, "host_statistics")
    _with_lib(monkeypatch, lib)
    _as_darwin(monkeypatch)
    monkeypatch.setattr(governor.time, "sleep", lambda _s: None)
    assert governor._sample_posix_cpu_detailed(0.12) == (50.0, "host_processor_info")
    assert governor._sample_posix_cpu_detailed(0.12) == (40.0, "host_processor_info")
    assert lib.calls == 4
    assert [entry[1] for entry in lib.deallocated] == [ctypes.addressof(a) for a in lib.arrays]


def test_count_mismatch_and_kern_failure_fall_back_labelled(monkeypatch):
    _as_darwin(monkeypatch)
    monkeypatch.setattr(governor.time, "sleep", lambda _s: None)
    _with_lib(monkeypatch, _FakeLibSystem([(1, 2, 3, 4)], values=3))
    value, source = governor._sample_posix_cpu_detailed(0.12)
    assert value == 50.0
    assert source == ("loadavg_estimate;host_processor_info_error=OSError: "
                      "host_processor_info cpus=1 count=3, expected 4 per cpu")
    _with_lib(monkeypatch, _FakeLibSystem([(1, 2, 3, 4)], rc=5))
    _, source = governor._sample_posix_cpu_detailed(0.12)
    assert source == "loadavg_estimate;host_processor_info_error=OSError: host_processor_info kern_return=5"
