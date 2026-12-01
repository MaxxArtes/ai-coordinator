"""Shared isolation for the test suite."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _no_real_local_provider_sources(monkeypatch: pytest.MonkeyPatch) -> None:
    """The IPC handler's shared reader never discovers the CLI sessions of the machine running the tests."""
    try:
        from desktop.ipc import provider_adapters
    except ImportError:
        return
    monkeypatch.setattr(
        provider_adapters,
        "_DEFAULT_READER",
        provider_adapters.LocalProviderReader(provider_adapters.LocalSourcePaths()),
    )


@pytest.fixture(autouse=True)
def _deterministic_governor_baseline(
    monkeypatch: pytest.MonkeyPatch,
    request: pytest.FixtureRequest,
    tmp_path: pytest.TempPathFactory,
) -> None:
    """Isolate global governor DB per test and keep non-governor tests deterministic."""
    from ai_coordinator import governor
    if request.node.name not in (
        "test_cross_userprofile_global_authority_and_no_env_bypass",
        "test_global_authority_unavailable_fails_closed",
        "test_sanitized_env_without_programdata_resolves_shared_authority",
    ):
        monkeypatch.setattr(governor, "resolve_global_governor_db", lambda root: tmp_path / "global_governor" / "governor.sqlite")
    if request.path.name == "test_resource_governor.py":
        return

    monkeypatch.setattr(
        governor,
        "probe_system_snapshot",
        lambda *args, **kwargs: governor.SystemSnapshot(
            cpu_used_pct=25.0,
            cpu_free_pct=75.0,
            ram_used_pct=40.0,
            ram_free_pct=60.0,
            ram_total_mb=16384,
            ram_avail_mb=9830,
            disk_free_gb=100.0,
            disk_used_pct=50.0,
            observed_at="2026-11-27T21:00:00.000000Z",
            probe_duration_ms=1.0,
        ),
    )
