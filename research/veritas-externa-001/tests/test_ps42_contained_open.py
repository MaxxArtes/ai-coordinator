"""P-S42: workspace tools must not follow a link swapped in after path validation,
must not serve hard-linked files from a worker root, and list_dir must not report
metadata of link targets. The swap is injected deterministically right after
validate_contained_path returns."""
import os
import types
from pathlib import Path

import pytest

from ai_coordinator import tool_broker as TB

pytestmark = pytest.mark.skipif(os.name == "nt", reason="POSIX descriptor walk")


@pytest.fixture
def env(tmp_path):
    root = tmp_path / "root"; out = tmp_path / "outside"; root.mkdir(); out.mkdir()
    priv = root / ".coord"; priv.mkdir(); (priv / "f.txt").write_text("PRIVATE")
    (out / "f.txt").write_text("OUTSIDE"); (out / "secret.txt").write_text("OUTSIDE")
    (root / "d").mkdir(); (root / "d" / "f.txt").write_text("INSIDE")
    (root / "ok.py").write_text("def hello(a):\n    return a\n")
    ctx = types.SimpleNamespace(project_root=root, sandbox_root=root, coordinator_private_dir=priv)
    return types.SimpleNamespace(root=root, out=out, priv=priv, ctx=ctx, tmp=tmp_path)


def _swap_after_validation(monkeypatch, env, target):
    real = TB.validate_contained_path

    def validate_then_swap(path, root):
        resolved = real(path, root)
        d = env.root / "d"
        if d.is_dir() and not d.is_symlink():
            os.rename(d, env.tmp / "d_hold")
            os.symlink(target, d)
        return resolved
    monkeypatch.setattr(TB, "validate_contained_path", validate_then_swap)


@pytest.mark.parametrize("tool,params", [
    ("_builtin_workspace_read_file", {"path": "d/f.txt"}),
    ("_builtin_workspace_read_lines", {"path": "d/f.txt", "start_line": 1, "end_line": 1}),
])
@pytest.mark.parametrize("where", ["outside", "private"])
def test_swap_after_validation_is_refused(monkeypatch, env, tool, params, where):
    if not hasattr(TB, tool):
        pytest.skip(tool + " absent in this tree")
    _swap_after_validation(monkeypatch, env, env.out if where == "outside" else env.priv)
    try:
        r = getattr(TB, tool)(env.ctx, dict(params))
    except (TB.ToolAccessDeniedError, PermissionError, OSError, ValueError):
        return
    assert "OUTSIDE" not in str(r) and "PRIVATE" not in str(r)
    pytest.fail("swapped link was followed: " + str(r)[:80])


def test_swap_of_listed_directory_is_refused(monkeypatch, env):
    (env.out / "only_outside.txt").write_text("x")
    _swap_after_validation(monkeypatch, env, env.out)
    try:
        r = TB._builtin_workspace_list_dir(env.ctx, {"subpath": "d"})
    except (TB.ToolAccessDeniedError, OSError):
        return
    assert "only_outside.txt" not in [e["name"] for e in r["entries"]]


def test_hardlink_in_worker_root_is_refused(env):
    os.link(env.out / "secret.txt", env.root / "h")
    with pytest.raises(TB.ToolAccessDeniedError):
        TB._builtin_workspace_read_file(env.ctx, {"path": "h"})


def test_hardlink_to_private_file_is_refused(env):
    os.link(env.priv / "f.txt", env.root / "hp")
    with pytest.raises(TB.ToolAccessDeniedError):
        TB._builtin_workspace_read_file(env.ctx, {"path": "hp"})


def test_hardlink_allowed_when_reading_project_root_only(env):
    # compatibility: project trees (not worker-writable) may hold hard links made by tools
    os.link(env.root / "ok.py", env.root / "ok_link.py")
    ctx = types.SimpleNamespace(project_root=env.root, sandbox_root=None, coordinator_private_dir=env.priv)
    assert "hello" in TB._builtin_workspace_read_file(ctx, {"path": "ok_link.py"})["content"]


def test_list_dir_reports_link_not_target(env):
    os.symlink(env.out / "secret.txt", env.root / "lnk")
    r = TB._builtin_workspace_list_dir(env.ctx, {"subpath": "."})
    e = [x for x in r["entries"] if x["name"] == "lnk"][0]
    assert e["size"] == 0 and e["is_dir"] is False


@pytest.mark.skipif(not hasattr(TB, "_builtin_workspace_search"), reason="search absent in this tree")
def test_search_skips_hardlinked_outside_file(env):
    os.link(env.out / "secret.txt", env.root / "h2")
    r = TB._builtin_workspace_search(env.ctx, {"pattern": "OUTSIDE"})
    assert r["matches"] == []


def test_ordinary_reads_still_work(env):
    os.symlink(env.root / "ok.py", env.root / "inside_link.py")
    assert TB._builtin_workspace_read_file(env.ctx, {"path": "d/f.txt"})["content"] == "INSIDE"
    assert TB._builtin_workspace_read_file(env.ctx, {"path": "inside_link.py"})["content"].startswith("def")
    if hasattr(TB, "_builtin_workspace_read_lines"):
        assert TB._builtin_workspace_read_lines(env.ctx, {"path": "ok.py", "start_line": 2, "end_line": 2})["lines"] == ["    return a"]
    if hasattr(TB, "_builtin_workspace_python_symbols"):
        assert TB._builtin_workspace_python_symbols(env.ctx, {"path": "ok.py"})["symbols"][0]["name"] == "hello"
    names = [e["name"] for e in TB._builtin_workspace_list_dir(env.ctx, {"subpath": "d"})["entries"]]
    assert names == ["f.txt"]


def test_file_swapped_for_link_after_validation_is_refused(monkeypatch, env):
    real = TB.validate_contained_path

    def validate_then_swap(path, root):
        resolved = real(path, root)
        f = env.root / "d" / "f.txt"
        if not f.is_symlink():
            os.rename(f, env.tmp / "f_hold")
            os.symlink(env.out / "f.txt", f)
        return resolved
    monkeypatch.setattr(TB, "validate_contained_path", validate_then_swap)
    try:
        r = TB._builtin_workspace_read_file(env.ctx, {"path": "d/f.txt"})
    except (TB.ToolAccessDeniedError, OSError, ValueError):
        return
    assert "OUTSIDE" not in str(r), "swapped file link was followed"


def test_private_dir_renamed_into_place_is_refused(monkeypatch, env):
    # no link at all: the private directory itself is moved where a validated directory was
    real = TB.validate_contained_path

    def validate_then_rename(path, root):
        resolved = real(path, root)
        d = env.root / "d"
        if not (env.tmp / "d_hold").exists():
            os.rename(d, env.tmp / "d_hold")
            os.rename(env.priv, d)
        return resolved
    monkeypatch.setattr(TB, "validate_contained_path", validate_then_rename)
    try:
        r = TB._builtin_workspace_read_file(env.ctx, {"path": "d/f.txt"})
    except (TB.ToolAccessDeniedError, OSError, ValueError):
        return
    assert "PRIVATE" not in str(r), "private directory content was served"


def _can_bind_mount(tmp):
    import subprocess
    a, b = tmp / "bm_a", tmp / "bm_b"; a.mkdir(); b.mkdir()
    ok = subprocess.run(["mount", "--bind", str(a), str(b)], capture_output=True).returncode == 0
    if ok:
        subprocess.run(["umount", str(b)])
    return ok


def test_private_dir_reachable_through_bind_mount_is_refused(env):
    # an operator layout, not a worker action: the store directory mounted inside the tree
    import subprocess
    if os.geteuid() != 0 or not _can_bind_mount(env.tmp):
        pytest.skip("bind mounts unavailable")
    (env.root / "mnt").mkdir()
    subprocess.run(["mount", "--bind", str(env.priv), str(env.root / "mnt")], check=True)
    try:
        try:
            r = TB._builtin_workspace_read_file(env.ctx, {"path": "mnt/f.txt"})
        except (TB.ToolAccessDeniedError, OSError, ValueError):
            return
        assert "PRIVATE" not in str(r), "private directory served through a bind mount"
    finally:
        subprocess.run(["umount", str(env.root / "mnt")])
