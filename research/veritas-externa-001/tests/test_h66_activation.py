"""DUET-066: ativar proposta de trajetoria segue a mesma regra de aprovar (D66-1, P-H66)."""
import base64
import json
import time

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization

from ai_coordinator import human_authority as ha
from ai_coordinator.storage import Store, HumanWorkspaceAccessDenied, get_trusted_kernel_identity


@pytest.fixture
def world(tmp_path, monkeypatch):
    for k in (ha.PUBKEY_ENV, ha.GRANT_ENV, "AI_COORDINATOR_ROLE", "AI_COORDINATOR_TASK_ID"):
        monkeypatch.delenv(k, raising=False)
    root, proj, other = tmp_path / "root", tmp_path / "proj", tmp_path / "outro"
    proj.mkdir()
    other.mkdir()
    s = Store(root)
    key = Ed25519PrivateKey.generate()

    def enroll():
        (root / "auth").mkdir(parents=True, exist_ok=True)
        (root / "auth" / "human_ed25519.pub").write_text(base64.b64encode(
            key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode())

    def grant(ops=("dag_approve",), projects=(proj,), gid="g66"):
        t = time.time()
        b = {"kind": ha.GRANT_KIND, "v": 1, "grant_id": gid, "owner": get_trusted_kernel_identity(), "ops": list(ops),
             "projects": [str(p) for p in projects], "not_before": t - 1, "expires": t + 3600}
        p = tmp_path / f"{gid}{time.time_ns()}.json"
        p.write_text(json.dumps({"body": b, "sig": base64.b64encode(key.sign(ha.canon(b))).decode()}))
        return str(p)

    def approved(human_grant=None):
        t = s.new(project=str(proj), goal="g", mirror=False)
        s.create_plan_revision(t["id"], nodes=[{"node_id": "a", "title": "A"}], edges=[], summary="A")
        prop = s.propose_trajectory(t["id"], base_revision=1, proposed_nodes=[{"node_id": "a", "title": "A"}, {"node_id": "b", "title": "B"}],
                                    proposed_edges=[{"from_node": "a", "to_node": "b"}], reason="r")
        s.resolve_trajectory_proposal(prop.id, "approved", human_grant=human_grant)
        return prop.id

    yield s, enroll, grant, approved
    s.db.close()


def test_without_key_coordinator_still_activates(world):
    s, _enroll, _grant, approved = world
    pid = approved()
    s.activate_trajectory_proposal(pid)
    assert s.get_trajectory_proposal(pid).status == "activated"


def test_worker_role_cannot_activate_even_without_key(world, monkeypatch):
    s, _enroll, _grant, approved = world
    pid = approved()
    monkeypatch.setenv("AI_COORDINATOR_ROLE", "worker")
    with pytest.raises(HumanWorkspaceAccessDenied):
        s.activate_trajectory_proposal(pid)
    assert s.get_trajectory_proposal(pid).status == "approved"


def test_strict_mode_needs_grant_to_activate(world):
    s, enroll, grant, approved = world
    enroll()
    pid = approved(human_grant=grant())
    with pytest.raises(HumanWorkspaceAccessDenied):
        s.activate_trajectory_proposal(pid)
    assert s.get_trajectory_proposal(pid).status == "approved"
    s.activate_trajectory_proposal(pid, human_grant=grant())
    assert s.get_trajectory_proposal(pid).status == "activated"


@pytest.mark.parametrize("kind", ["outro_projeto", "outra_operacao"])
def test_strict_mode_grant_must_cover_project_and_op(world, tmp_path, kind):
    s, enroll, grant, approved = world
    enroll()
    pid = approved(human_grant=grant())
    bad = grant(projects=(tmp_path / "outro",), gid="x") if kind == "outro_projeto" else grant(ops=("human_workspace",), gid="y")
    with pytest.raises(HumanWorkspaceAccessDenied):
        s.activate_trajectory_proposal(pid, human_grant=bad)
    assert s.get_trajectory_proposal(pid).status == "approved"


def test_strict_mode_grant_from_environment(world, monkeypatch):
    s, enroll, grant, approved = world
    enroll()
    pid = approved(human_grant=grant())
    monkeypatch.setenv(ha.GRANT_ENV, grant())
    s.activate_trajectory_proposal(pid)
    assert s.get_trajectory_proposal(pid).status == "activated"


def test_cli_passes_the_grant_to_activation(world, tmp_path):
    import os
    import subprocess
    import sys
    s, enroll, grant, approved = world
    enroll()
    pid = approved(human_grant=grant())
    env = {k: v for k, v in os.environ.items() if k not in (ha.GRANT_ENV, "AI_COORDINATOR_ROLE")}
    cmd = [sys.executable, "-m", "ai_coordinator", "--root", str(s.root), "dag-proposal", "--proposal", pid, "--activate"]
    p = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=60)
    assert p.returncode != 0 and s.get_trajectory_proposal(pid).status == "approved"
    cmd[5:5] = ["--human-grant", grant()]
    p = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stdout + p.stderr
    assert s.get_trajectory_proposal(pid).status == "activated"
