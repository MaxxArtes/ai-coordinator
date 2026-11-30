import os
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from ai_coordinator import cli
from ai_coordinator.process import ResourceLimits, WindowsProcessController


@pytest.mark.skipif(os.name != "nt", reason="Win32 suspended launch")
@pytest.mark.parametrize("failure", [None, "job", "spawn", "assign", "identity", "resume"])
def test_governed_launch_releases_reservation_and_requires_containment(monkeypatch, tmp_path, failure):
    governor = Mock()
    governor.acquire_lease.return_value = {
        "lease_id": "lab-lease",
        "worker_max_subprocesses": 4,
        "effective_worker_cpu_cap_pct": 50.0,
    }
    store = SimpleNamespace(root=tmp_path, governor=governor, context=lambda _: [])
    child = Mock(pid=123, _handle=321, returncode=0)
    child.poll.return_value = 0
    start = Mock(return_value=child)
    if failure == "spawn":
        start.side_effect = OSError("spawn failed")
    create = Mock(return_value=None if failure == "job" else 42)
    assign = Mock(return_value=failure != "assign")
    resume = Mock(return_value=failure != "resume")
    close = Mock()
    monkeypatch.setattr(cli.subprocess, "Popen", start)
    monkeypatch.setattr(cli, "launcher", lambda *_: ["synthetic-codex"])
    monkeypatch.setattr(cli, "scope", lambda *_, **__: {})
    monkeypatch.setattr(WindowsProcessController, "create_job_object", create)
    monkeypatch.setattr(WindowsProcessController, "assign_to_job", assign)
    monkeypatch.setattr(WindowsProcessController, "get_creation_time", lambda _: None if failure == "identity" else 100)
    monkeypatch.setattr(WindowsProcessController, "resume_process", resume)
    monkeypatch.setattr(WindowsProcessController, "close_handle", close)

    if failure:
        with pytest.raises(OSError):
            cli.launch(store, {}, "codex", str(tmp_path))
    else:
        assert cli.launch(store, {}, "codex", str(tmp_path)) == 0

    assert start.called == (failure != "job")
    assert assign.called == (failure not in {"job", "spawn"})
    assert resume.called == (failure in {None, "resume"})
    assert governor.attach_worker.called == (failure in {None, "resume"})
    assert child.kill.called == (failure in {"assign", "identity", "resume"})
    assert child.wait.called == child.kill.called
    if failure != "job":
        close.assert_called_once_with(42)
    governor.release_lease.assert_called_once_with("lab-lease")


@pytest.mark.skipif(os.name != "nt", reason="Win32 CPU limit")
def test_job_creation_rejects_unavailable_cpu_cap(monkeypatch):
    from ai_coordinator import process

    win32 = Mock()
    win32.CreateJobObjectW.return_value = 42
    win32.SetInformationJobObject.side_effect = [True, False]
    monkeypatch.setattr(process, "kernel32", win32)

    assert WindowsProcessController.create_job_object(
        resource_limits=ResourceLimits(cpu_rate_percent=50.0)
    ) is None
    win32.CloseHandle.assert_called_once_with(42)


@pytest.mark.skipif(os.name != "nt", reason="Win32 suspended launch")
def test_native_governed_launcher_runs_a_bounded_fixture(monkeypatch, tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    store = cli.Store(tmp_path / "coordinator")
    target = project / "ran.txt"
    monkeypatch.setattr(cli, "scope", lambda *_, **__: {})
    monkeypatch.setattr(cli, "launcher", lambda *_: [
        sys.executable, "-I", "-S", "-c", "from pathlib import Path; Path('ran.txt').write_text('ok')",
    ])

    try:
        assert cli.launch(store, {}, "codex", str(project)) == 0
        assert target.read_text() == "ok"
        assert store.governor.status()["active_leases_count"] == 0
    finally:
        store.governor.close()
        store.db.close()


@pytest.mark.skipif(os.name != "nt", reason="Windows job commit limit")
def test_opt_in_job_commit_limit_allows_cooperative_recovery(monkeypatch, tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    store = cli.Store(tmp_path / "coordinator")
    code = (
        "import ctypes, pathlib\n"
        "allocate = ctypes.windll.kernel32.VirtualAlloc\n"
        "allocate.restype = ctypes.c_void_p\n"
        "assert not allocate(None, 96*1024*1024, 0x3000, 4)\n"
        "assert allocate(None, 65536, 0x3000, 4)\n"
        "pathlib.Path('checkpoint').write_text('continued')\n"
    )
    monkeypatch.setattr(cli, "scope", lambda *args, **kwargs: {})
    monkeypatch.setattr(cli, "launcher", lambda *args: [sys.executable, "-I", "-S", "-c", code])
    try:
        assert cli.launch(store, {}, "codex", project, job_memory_limit_mib=64) == 0
        assert (project / "checkpoint").read_text() == "continued"
        assert store.governor.status()["reserves"]["reserved_ram_mib"] == 0
    finally:
        store.governor.close()
        store.db.close()


@pytest.fixture
def dispatch(monkeypatch, tmp_path):
    task_id = "1210ff494600475c"
    task = {
        "id": task_id,
        "goal": "isolated fixture",
        "revision": 113,
        "snapshot": {},
        "ai_memory_workstream_id": None,
    }
    store = SimpleNamespace(root=tmp_path, task=lambda ident: task.copy())
    start = Mock(return_value=0)
    scope = Mock(return_value={"workspace": "lab", "project": "fixture"})
    monkeypatch.setattr(cli.subprocess, "call", start)
    monkeypatch.setattr(cli, "launcher", lambda *_: ["synthetic-codex"])
    monkeypatch.setattr(cli, "scope", scope)

    def launch(stored, requested):
        task["project"] = str(stored)
        return cli.launch(store, {}, "codex", str(requested), task_id)

    return launch, start, scope


@pytest.mark.skipif(os.name != "nt", reason="Windows path spellings")
def test_legacy_drive_case_and_forward_slashes_are_same_project(dispatch, tmp_path):
    project = tmp_path / "MixedCaseRepo"
    project.mkdir()
    launch, start, scope = dispatch
    assert launch(project, project.as_posix().lower() + "/.") == 0
    assert os.path.samefile(start.call_args.kwargs["cwd"], project)
    assert os.path.samefile(scope.call_args.args[0], project)
    assert start.call_args.kwargs["env"]["AI_COORDINATOR_TASK_ID"] == "1210ff494600475c"


@pytest.mark.skipif(os.name != "nt", reason="Windows directory junction")
def test_junction_can_open_its_own_task(dispatch, tmp_path):
    project = tmp_path / "Project"
    project.mkdir()
    alias = tmp_path / "alias"
    subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J", str(alias), str(project)],
                   check=True, capture_output=True)
    launch, start, _ = dispatch
    assert launch(alias, project) == 0
    assert os.path.samefile(start.call_args.kwargs["cwd"], project)


def test_foreign_directory_with_copied_scope_is_still_denied(dispatch, tmp_path):
    own = tmp_path / "project"
    other = tmp_path / "project-other"
    for folder in (own, other):
        folder.mkdir()
        (folder / ".ai-memory.toml").write_text('workspace = "lab"\nproject = "fixture"\n')
    launch, start, scope = dispatch
    with pytest.raises(ValueError, match="Tarefa pertence a outro projeto"):
        launch(own, other)
    scope.assert_not_called()
    start.assert_not_called()


def test_removed_project_fails_closed(dispatch, tmp_path):
    project = tmp_path / "new-project"
    project.mkdir()
    launch, start, scope = dispatch
    with pytest.raises(ValueError, match="Tarefa pertence a outro projeto"):
        launch(tmp_path / "missing", project)
    scope.assert_not_called()
    start.assert_not_called()


def test_normalization_cannot_switch_directories(dispatch, tmp_path, monkeypatch):
    requested = tmp_path / "requested"
    other = tmp_path / "other"
    requested.mkdir()
    other.mkdir()
    monkeypatch.setattr(cli, "project_path", lambda _: str(other))
    launch, start, scope = dispatch
    with pytest.raises(ValueError, match="Normalizacao do projeto"):
        launch(requested, requested)
    scope.assert_not_called()
    start.assert_not_called()


def test_verified_same_directory_fails_closed_on_zero_ino(dispatch, tmp_path, monkeypatch):
    project = tmp_path / "project"
    project.mkdir()
    real_stat = os.stat
    st = real_stat(project)
    fake_stat = os.stat_result((st.st_mode, 0, st.st_dev, 1, 0, 0, 0, 0, 0, 0))
    target_norm = os.path.normcase(os.fspath(project))

    def stub_stat(path, *args, **kwargs):
        if isinstance(path, (str, bytes, os.PathLike)) and os.path.normcase(os.fspath(path)) == target_norm:
            return fake_stat
        return real_stat(path, *args, **kwargs)

    monkeypatch.setattr(cli.os, "stat", stub_stat)
    with pytest.raises(ValueError, match="Identidade do diretorio indeterminada"):
        cli._verified_same_directory(project, project)

    launch, start, scope = dispatch
    with pytest.raises(ValueError, match="Identidade do diretorio indeterminada"):
        launch(project, project)
    scope.assert_not_called()
    start.assert_not_called()


def test_verified_same_directory_fails_closed_on_zero_dev(dispatch, tmp_path, monkeypatch):
    project = tmp_path / "project"
    project.mkdir()
    real_stat = os.stat
    st = real_stat(project)
    fake_stat = os.stat_result((st.st_mode, st.st_ino or 12345, 0, 1, 0, 0, 0, 0, 0, 0))
    target_norm = os.path.normcase(os.fspath(project))

    def stub_stat(path, *args, **kwargs):
        if isinstance(path, (str, bytes, os.PathLike)) and os.path.normcase(os.fspath(path)) == target_norm:
            return fake_stat
        return real_stat(path, *args, **kwargs)

    monkeypatch.setattr(cli.os, "stat", stub_stat)
    with pytest.raises(ValueError, match="Identidade do diretorio indeterminada"):
        cli._verified_same_directory(project, project)

    launch, start, scope = dispatch
    with pytest.raises(ValueError, match="Identidade do diretorio indeterminada"):
        launch(project, project)
    scope.assert_not_called()
    start.assert_not_called()


def test_verified_same_directory_fails_closed_on_oserror(tmp_path, monkeypatch):
    project = tmp_path / "project"
    project.mkdir()
    real_stat = os.stat
    target_norm = os.path.normcase(os.fspath(project))

    def failing_stat(path, *args, **kwargs):
        if isinstance(path, (str, bytes, os.PathLike)) and os.path.normcase(os.fspath(path)) == target_norm:
            raise OSError("simulated stat failure")
        return real_stat(path, *args, **kwargs)

    monkeypatch.setattr(cli.os, "stat", failing_stat)
    with pytest.raises(ValueError, match="Nao foi possivel verificar a identidade do diretorio"):
        cli._verified_same_directory(project, project)


def test_verified_same_directory_rejects_foreign_and_accepts_valid_alias(tmp_path):
    project = tmp_path / "project"
    foreign = tmp_path / "foreign"
    project.mkdir()
    foreign.mkdir()
    assert cli._verified_same_directory(project, foreign) is False

    if os.name == "nt":
        alias = tmp_path / "alias"
        subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J", str(alias), str(project)],
                       check=True, capture_output=True)
        assert cli._verified_same_directory(alias, project) is True
