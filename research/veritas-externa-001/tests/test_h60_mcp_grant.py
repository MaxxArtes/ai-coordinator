"""DUET-060: ferramentas MCP exigem concessao humana no modo estrito (D20-1)."""
import base64
import json
import time

import pytest

pytest.importorskip("mcp")
import anyio  # vem com o mcp; importar depois do skip
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization

from ai_coordinator import human_authority as ha
from ai_coordinator.mcp_server import create_server
from ai_coordinator.storage import get_trusted_kernel_identity


def _pub(key):
    return base64.b64encode(key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()


def _grant(key, ops, projects=("*",), gid="g", max_uses=None, owner=None):
    t = time.time()
    body = {"kind": ha.GRANT_KIND, "v": 1, "grant_id": gid, "owner": owner or get_trusted_kernel_identity(), "ops": list(ops),
            "projects": [str(p) for p in projects], "not_before": t - 1, "expires": t + 3600}
    if max_uses is not None:
        body["max_uses"] = max_uses
    return {"body": body, "sig": base64.b64encode(key.sign(ha.canon(body))).decode()}


def _call(server, name, args):
    try:
        res = anyio.run(server.call_tool, name, args)
    except Exception as exc:  # ToolError
        return False, str(exc), None
    text = "".join(getattr(c, "text", "") for c in (getattr(res, "content", None) or []))
    if getattr(res, "is_error", False) or getattr(res, "isError", False):
        return False, text, None
    data = getattr(res, "structured_content", None) or getattr(res, "structuredContent", None)
    return True, text, data


@pytest.fixture
def env(tmp_path, monkeypatch):
    for k in (ha.PUBKEY_ENV, ha.GRANT_ENV, "AI_COORDINATOR_ROLE"):
        monkeypatch.delenv(k, raising=False)
    home = tmp_path / "home"
    monkeypatch.setenv("AI_COORDINATOR_HOME", str(home))
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    key = Ed25519PrivateKey.generate()
    server = create_server()

    def enroll():
        (home / "auth").mkdir(parents=True, exist_ok=True)
        (home / "auth" / "human_ed25519.pub").write_text(_pub(key))

    def use(grant):
        p = tmp_path / f"g{time.time_ns()}.json"
        p.write_text(json.dumps(grant))
        monkeypatch.setenv(ha.GRANT_ENV, str(p))

    return server, key, a, b, enroll, use


def test_without_key_mcp_is_unchanged(env):
    server, key, a, b, enroll, use = env
    ok, text, data = _call(server, "create_task", {"project_path": str(a), "goal": "g"})
    assert ok, text
    ok, text, _ = _call(server, "resume_task", {"task_id": data["id"]})
    assert ok, text


def test_strict_mode_denies_without_grant(env):
    server, key, a, b, enroll, use = env
    enroll()
    ok, text, _ = _call(server, "create_task", {"project_path": str(a), "goal": "g"})
    assert not ok and "concessao" in text.lower()
    ok, text, _ = _call(server, "bootstrap_project", {"project_path": str(a)})
    assert not ok


def test_grant_scopes_projects_and_operations(env):
    server, key, a, b, enroll, use = env
    ok, _, other = _call(server, "create_task", {"project_path": str(b), "goal": "tarefa de outro projeto"})
    assert ok
    enroll()
    use(_grant(key, [ha.OP_MCP_READ, ha.OP_MCP_WRITE], projects=[a]))
    ok, text, mine = _call(server, "create_task", {"project_path": str(a), "goal": "g"})
    assert ok, text
    ok, text, _ = _call(server, "save_checkpoint", {"task_id": mine["id"], "revision": mine["revision"], "patch": {"summary": "s"}})
    assert ok, text
    ok, text, _ = _call(server, "create_task", {"project_path": str(b), "goal": "g"})
    assert not ok and "projeto" in text
    ok, text, _ = _call(server, "resume_task", {"task_id": other["id"]})
    assert not ok and "projeto" in text
    ok, text, _ = _call(server, "save_checkpoint", {"task_id": other["id"], "revision": other["revision"], "patch": {"summary": "x"}})
    assert not ok
    ok, text, _ = _call(server, "resume_task", {"task_id": "nao-existe"})
    assert not ok and "projeto" in text
    use(_grant(key, [ha.OP_MCP_READ], projects=[a]))
    ok, text, _ = _call(server, "create_task", {"project_path": str(a), "goal": "g"})
    assert not ok and "mcp_write" in text


def test_delegate_needs_its_own_op_and_respects_max_uses(env):
    server, key, a, b, enroll, use = env
    enroll()
    use(_grant(key, [ha.OP_MCP_READ, ha.OP_MCP_WRITE], projects=[a], gid="sem-delegar"))
    ok, _, t = _call(server, "create_task", {"project_path": str(a), "goal": "g"})
    assert ok
    args = {"task_id": t["id"], "category": "categoria-inexistente", "input_text": "x"}
    ok, text, _ = _call(server, "delegate_to_worker", args)
    assert not ok and "mcp_delegate" in text
    use(_grant(key, [ha.OP_MCP_DELEGATE], projects=[a], gid="d2", max_uses={ha.OP_MCP_DELEGATE: 2}))
    for _ in range(3):  # categoria inexistente nao gasta uso (D60-1)
        ok, text, _ = _call(server, "delegate_to_worker", args)
        assert not ok and "Categoria desconhecida" in text
    from ai_coordinator.api import Coordinator
    with Coordinator() as c:
        _ha_consume = ha.consume
        body = ha.load_grant()["body"]
        assert _ha_consume(c.store, body, ha.OP_MCP_DELEGATE) == 1
        assert _ha_consume(c.store, body, ha.OP_MCP_DELEGATE) == 0
        real_category = sorted(c.config["routes"])[0]
    # categoria real, mas a concessao ja esgotou: recusa antes de qualquer chamada externa
    ok, text, _ = _call(server, "delegate_to_worker", dict(args, category=real_category))
    assert not ok and "esgotou" in text


def test_grant_for_another_owner_is_refused(env):
    server, key, a, b, enroll, use = env
    enroll()
    use(_grant(key, [ha.OP_MCP_WRITE], owner="outra-pessoa"))
    ok, text, _ = _call(server, "create_task", {"project_path": str(a), "goal": "g"})
    assert not ok and "dono" in text
