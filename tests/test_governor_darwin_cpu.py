"""Synthetic Darwin CPU ticks: the host_statistics delta code runs on every OS.

The raw tick reader (or libSystem itself) and sleep are replaced, so wraparound,
nice accounting and labelled fallbacks are checked without a Mac.
"""
import ctypes
import types

import pytest

from ai_coordinator import governor

WRAP = 1 << 32


def _feed(monkeypatch, *samples):
    pending = iter(samples)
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
    assert source == "loadavg_estimate;host_statistics_error=OSError: host_statistics reported no tick delta"


def test_fallback_without_loadavg_is_labelled_unavailable(monkeypatch):
    _feed(monkeypatch, (7, 7, 7, 7), (7, 7, 7, 7))
    _as_darwin(monkeypatch, loadavg=None)
    value, source = governor._sample_posix_cpu_detailed(0.12)
    assert value == 0.0
    assert source.startswith("unavailable;loadavg_error=OSError")
    assert "host_statistics_error=OSError: host_statistics reported no tick delta" in source


def test_native_darwin_reading_is_labelled_host_statistics(monkeypatch):
    _feed(monkeypatch, (0, 0, 0, 0), (25, 25, 50, 0))
    _as_darwin(monkeypatch)
    assert governor._sample_posix_cpu_detailed(0.12) == (50.0, "host_statistics")


class _FakeLibSystem:
    """host_statistics double that writes through the same buffers libSystem would."""

    def __init__(self, ticks, count=4, rc=0):
        self.ticks, self.count, self.rc = ticks, count, rc
        self.calls = 0

    def host_statistics(self, host, flavor, buffer, count_ref):
        self.calls += 1
        assert (host, flavor) == (4242, governor._DARWIN_HOST_CPU_LOAD_INFO)
        assert count_ref._obj.value == governor._DARWIN_HOST_CPU_LOAD_INFO_COUNT  # capacity passed in
        states = ctypes.cast(buffer, ctypes.POINTER(ctypes.c_uint32 * 4)).contents
        for index, value in enumerate(self.ticks):
            states[index] = value
        count_ref._obj.value = self.count
        return self.rc


def _with_lib(monkeypatch, lib):
    monkeypatch.setattr(governor, "_darwin_host_cpu_handles", lambda: (lib, 4242))


def test_raw_reader_parses_the_four_cpu_states(monkeypatch):
    lib = _FakeLibSystem((WRAP - 1, 2, 3, 4))
    _with_lib(monkeypatch, lib)
    assert governor._read_darwin_cpu_ticks() == (WRAP - 1, 2, 3, 4)
    assert lib.calls == 1


@pytest.mark.parametrize("count", [0, 3, 5])
def test_raw_reader_rejects_a_count_other_than_four(monkeypatch, count):
    _with_lib(monkeypatch, _FakeLibSystem((1, 2, 3, 4), count=count))
    with pytest.raises(OSError, match=f"count={count}, expected 4"):
        governor._read_darwin_cpu_ticks()


def test_count_mismatch_and_kern_failure_fall_back_labelled(monkeypatch):
    _as_darwin(monkeypatch)
    monkeypatch.setattr(governor.time, "sleep", lambda _s: None)
    _with_lib(monkeypatch, _FakeLibSystem((1, 2, 3, 4), count=3))
    value, source = governor._sample_posix_cpu_detailed(0.12)
    assert value == 50.0
    assert source == "loadavg_estimate;host_statistics_error=OSError: host_statistics count=3, expected 4"
    _with_lib(monkeypatch, _FakeLibSystem((1, 2, 3, 4), rc=5))
    _, source = governor._sample_posix_cpu_detailed(0.12)
    assert source == "loadavg_estimate;host_statistics_error=OSError: host_statistics kern_return=5"
