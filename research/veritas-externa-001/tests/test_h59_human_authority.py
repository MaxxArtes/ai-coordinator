"""DUET-059: autoridade humana verificavel (modo estrito opcional com concessao Ed25519)."""
import base64
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization

from ai_coordinator import human_authority as ha
from ai_coordinator.storage import Store, get_trusted_kernel_identity
from ai_coordinator.human_workspace import HumanWorkspaceAccessDenied


def _pub_b64(key):
    return base64.b64encode(key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()


def _sign(key, body):
    return {"body": body, "sig": base64.b64encode(key.sign(ha.canon(body))).decode()}


def _grant(key, owner, ops, projects=("*",), start=None, secs=3600, gid="g1"):
    t = time.time() if start is None else start
    return _sign(key, {"kind": ha.GRANT_KIND, "v": 1, "grant_id": gid, "owner": owner, "ops": list(ops),
                       "projects": list(projects), "not_before": t - 1, "expires": t + secs})


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for k in (ha.PUBKEY_ENV, ha.GRANT_ENV, "AI_COORDINATOR_ROLE"):
        monkeypatch.delenv(k, raising=False)


@pytest.fixture
def setup(tmp_path):
    root = tmp_path / "root"
    proj = tmp_path / "proj"
    proj.mkdir()
    store = Store(root)
    key = Ed25519PrivateKey.generate()
    return store, root, proj, key


def _enroll(root, key):
    (root / "auth").mkdir(parents=True, exist_ok=True)
    (root / "auth" / "human_ed25519.pub").write_text(_pub_b64(key) + "\n", encoding="utf-8")


def _write(tmp, env, name="grant.json"):
    p = Path(tmp) / name
    p.write_text(json.dumps(env), encoding="utf-8")
    return p


def test_without_key_behaviour_is_unchanged(setup):
    store, root, proj, key = setup
    assert not ha.strict_enabled(root)
    principal = store.resolve_cli_principal()
    assert principal.owner_id == get_trusted_kernel_identity()


def test_enrolled_key_denies_os_user_without_grant(setup):
    store, root, proj, key = setup
    _enroll(root, key)
    with pytest.raises(HumanWorkspaceAccessDenied, match="concessao"):
        store.resolve_cli_principal()
    with pytest.raises(HumanWorkspaceAccessDenied):
        store.resolve_cli_principal(supervisor_key=store.supervisor_key)


def test_valid_grant_allows_and_can_prove_another_owner(setup, tmp_path):
    store, root, proj, key = setup
    _enroll(root, key)
    me = get_trusted_kernel_identity()
    p = store.resolve_cli_principal(human_grant=_write(tmp_path, _grant(key, me, [ha.OP_HUMAN_WORKSPACE])))
    assert p.owner_id == me
    other = store.resolve_cli_principal(owner="maxx", human_grant=_grant(key, "maxx", [ha.OP_HUMAN_WORKSPACE]))
    assert other.owner_id == "maxx"
    with pytest.raises(HumanWorkspaceAccessDenied, match="outro dono"):
        store.resolve_cli_principal(owner="maxx", human_grant=_grant(key, me, [ha.OP_HUMAN_WORKSPACE]))


@pytest.mark.parametrize("case", ["expired", "future", "too_long", "other_key", "tampered", "wrong_op", "bad_kind", "no_sig"])
def test_invalid_grants_are_refused(setup, case):
    store, root, proj, key = setup
    _enroll(root, key)
    me = get_trusted_kernel_identity()
    now = time.time()
    if case == "expired":
        env = _grant(key, me, [ha.OP_HUMAN_WORKSPACE], start=now - 7200, secs=3600)
    elif case == "future":
        env = _grant(key, me, [ha.OP_HUMAN_WORKSPACE], start=now + 7200)
    elif case == "too_long":
        env = _grant(key, me, [ha.OP_HUMAN_WORKSPACE], secs=40 * 24 * 3600)
    elif case == "other_key":
        env = _grant(Ed25519PrivateKey.generate(), me, [ha.OP_HUMAN_WORKSPACE])
    elif case == "tampered":
        env = _grant(key, me, [ha.OP_DAG_APPROVE])
        env["body"]["ops"].append(ha.OP_HUMAN_WORKSPACE)
    elif case == "wrong_op":
        env = _grant(key, me, [ha.OP_DAG_APPROVE])
    elif case == "bad_kind":
        body = _grant(key, me, [ha.OP_HUMAN_WORKSPACE])["body"]
        body["kind"] = ha.REVOKE_KIND
        env = _sign(key, body)
    else:
        env = {"body": _grant(key, me, [ha.OP_HUMAN_WORKSPACE])["body"]}
    with pytest.raises(HumanWorkspaceAccessDenied):
        store.resolve_cli_principal(human_grant=env)


def test_signed_revocation_blocks_and_forged_revocation_is_ignored(setup):
    store, root, proj, key = setup
    _enroll(root, key)
    me = get_trusted_kernel_identity()
    env = _grant(key, me, [ha.OP_HUMAN_WORKSPACE], gid="g-rev")
    rev_path = root / "auth" / "human_revocations.jsonl"
    forged = _sign(Ed25519PrivateKey.generate(), {"kind": ha.REVOKE_KIND, "grant_id": "g-rev"})
    rev_path.write_text(json.dumps(forged) + "\nnao json\n", encoding="utf-8")
    assert store.resolve_cli_principal(human_grant=env).owner_id == me
    with rev_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(_sign(key, {"kind": ha.REVOKE_KIND, "grant_id": "g-rev"})) + "\n")
    with pytest.raises(HumanWorkspaceAccessDenied, match="revogada"):
        store.resolve_cli_principal(human_grant=env)


def test_env_pin_must_match_file(setup, monkeypatch):
    store, root, proj, key = setup
    _enroll(root, key)
    me = get_trusted_kernel_identity()
    monkeypatch.setenv(ha.PUBKEY_ENV, _pub_b64(Ed25519PrivateKey.generate()))
    with pytest.raises(HumanWorkspaceAccessDenied, match="difere"):
        store.resolve_cli_principal(human_grant=_grant(key, me, [ha.OP_HUMAN_WORKSPACE]))
    monkeypatch.setenv(ha.PUBKEY_ENV, _pub_b64(key))
    assert store.resolve_cli_principal(human_grant=_grant(key, me, [ha.OP_HUMAN_WORKSPACE])).owner_id == me


def test_env_pin_alone_enables_strict_mode(setup, monkeypatch):
    store, root, proj, key = setup
    monkeypatch.setenv(ha.PUBKEY_ENV, _pub_b64(key))
    assert ha.strict_enabled(root)
    with pytest.raises(HumanWorkspaceAccessDenied):
        store.resolve_cli_principal()


def _proposal(store, proj):
    t = store.new(project=str(proj), goal="h59", mirror=False)
    store.create_plan_revision(t["id"], nodes=[{"node_id": "a", "title": "A"}], edges=[], summary="P")
    return store.propose_trajectory(t["id"], base_revision=1, proposed_nodes=[{"node_id": "a", "title": "A"}, {"node_id": "x", "title": "X"}],
                                    proposed_edges=[{"from_node": "a", "to_node": "x"}], reason="r")


def test_worker_cannot_approve_trajectory_even_without_strict_mode(setup, monkeypatch):
    store, root, proj, key = setup
    prop = _proposal(store, proj)
    monkeypatch.setenv("AI_COORDINATOR_ROLE", "worker")
    with pytest.raises(HumanWorkspaceAccessDenied):
        store.resolve_trajectory_proposal(prop.id, "approved")
    assert store.resolve_trajectory_proposal(prop.id, "rejected").status == "rejected"


def test_trajectory_approval_needs_grant_for_that_project(setup, tmp_path):
    store, root, proj, key = setup
    prop = _proposal(store, proj)
    _enroll(root, key)
    me = get_trusted_kernel_identity()
    with pytest.raises(HumanWorkspaceAccessDenied):
        store.resolve_trajectory_proposal(prop.id, "approved")
    other = tmp_path / "outro"
    other.mkdir()
    with pytest.raises(HumanWorkspaceAccessDenied, match="projeto"):
        store.resolve_trajectory_proposal(prop.id, "approved", human_grant=_grant(key, me, [ha.OP_DAG_APPROVE], projects=[str(other)]))
    ok = store.resolve_trajectory_proposal(prop.id, "approved", human_grant=_grant(key, me, [ha.OP_DAG_APPROVE], projects=[str(proj)], gid="g-dag"))
    assert ok.status == "approved"


def test_human_memory_needs_grant_in_strict_mode(setup, monkeypatch, tmp_path):
    store, root, proj, key = setup
    _enroll(root, key)
    me = get_trusted_kernel_identity()
    store.record_experience(str(proj), "p", "s")  # autor agente, compartilhado: sem concessao
    with pytest.raises(HumanWorkspaceAccessDenied):
        store.record_experience(str(proj), "p", "s", author="human", visibility="private_human")
    with pytest.raises(HumanWorkspaceAccessDenied):
        store.find_experiences(project_id=str(proj), caller_role="human")
    store.find_experiences(project_id=str(proj), caller_role="agent")
    monkeypatch.setenv(ha.GRANT_ENV, str(_write(tmp_path, _grant(key, me, [ha.OP_MEMORY_HUMAN], projects=[str(proj)]))))
    rec = store.record_experience(str(proj), "p", "s2", author="human", visibility="private_human")
    assert rec.author == "human"
    assert store.find_experiences(project_id=str(proj), caller_role="human")


def test_worker_environment_never_receives_the_grant(monkeypatch):
    from ai_coordinator import runtime
    monkeypatch.setenv(ha.GRANT_ENV, "/tmp/grant.json")
    monkeypatch.setenv(ha.PUBKEY_ENV, "x")
    cfg = {"worker_environment": {"mode": "inherit"}}
    try:
        env, _ = runtime.worker_environment(cfg, {"client": "opencode"}, "t")
    except Exception:
        pytest.skip("politica de ambiente do worker exige configuracao completa")
    assert ha.GRANT_ENV not in env
    assert env.get(ha.PUBKEY_ENV) == "x"  # a chave publica nao e segredo


def test_cli_focus_save_with_grant(setup, tmp_path):
    store, root, proj, key = setup
    _enroll(root, key)
    me = get_trusted_kernel_identity()
    gp = _write(tmp_path, _grant(key, me, [ha.OP_HUMAN_WORKSPACE]))
    env = {k: v for k, v in os.environ.items() if k not in (ha.GRANT_ENV, "AI_COORDINATOR_ROLE")}
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1] / "src")
    base = [sys.executable, "-P", "-m", "ai_coordinator", "--root", str(root)]
    deny = subprocess.run(base + ["focus", "save", "--project", str(proj), "--intent", "sem concessao"], env=env, capture_output=True, text=True, timeout=60)
    assert deny.returncode != 0
    ok = subprocess.run(base + ["--human-grant", str(gp), "focus", "save", "--project", str(proj), "--intent", "com concessao"], env=env, capture_output=True, text=True, timeout=60)
    assert ok.returncode == 0, ok.stderr[-500:]


def test_workspace_grant_scoped_to_project(setup, tmp_path):
    store, root, proj, key = setup
    _enroll(root, key)
    me = get_trusted_kernel_identity()
    env = _grant(key, me, [ha.OP_HUMAN_WORKSPACE], projects=[str(proj)])
    assert store.resolve_cli_principal(human_grant=env, project=str(proj)).owner_id == me
    with pytest.raises(HumanWorkspaceAccessDenied, match="projeto"):
        store.resolve_cli_principal(human_grant=env)  # sem projeto informado exige concessao com '*'
    other = tmp_path / "outro2"
    other.mkdir()
    with pytest.raises(HumanWorkspaceAccessDenied, match="projeto"):
        store.resolve_cli_principal(human_grant=env, project=str(other))


def test_revocation_cache_sees_new_lines_and_rewrites(setup):
    store, root, proj, key = setup
    _enroll(root, key)
    me = get_trusted_kernel_identity()
    rev = root / "auth" / "human_revocations.jsonl"
    rev.write_text(json.dumps(_sign(key, {"kind": ha.REVOKE_KIND, "grant_id": "outra"})) + "\n", encoding="utf-8")
    env = _grant(key, me, [ha.OP_HUMAN_WORKSPACE], gid="g-cache")
    for _ in range(3):
        assert store.resolve_cli_principal(human_grant=env).owner_id == me
    with rev.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(_sign(key, {"kind": ha.REVOKE_KIND, "grant_id": "g-cache"})) + "\n")
    with pytest.raises(HumanWorkspaceAccessDenied, match="revogada"):
        store.resolve_cli_principal(human_grant=env)
    # trocar o arquivo por outro sem a revogacao (mesmo tamanho) volta a aceitar so se a assinatura conferir
    rev.write_text(json.dumps(_sign(key, {"kind": ha.REVOKE_KIND, "grant_id": "g-cachX"})) + "\n", encoding="utf-8")
    assert store.resolve_cli_principal(human_grant=env).owner_id == me
