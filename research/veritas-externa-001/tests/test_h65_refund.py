"""DUET-065: delegacao que falha antes de qualquer tentativa de worker devolve o uso da concessao (D65-1, P-H65)."""
import base64
import json
import time

import pytest

pytest.importorskip("mcp")
import anyio  # vem com o mcp; importar depois do skip
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization

from ai_coordinator import human_authority as ha
from ai_coordinator import mcp_server
from ai_coordinator.api import Coordinator
from ai_coordinator.mcp_server import create_server
from ai_coordinator.storage import get_trusted_kernel_identity

ALL_CLIENTS = ["agy", "opencode", "codex", "claude"]


def _pub(key):
    return base64.b64encode(key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()


def _grant(key, projects, uses, gid="g65"):
    t = time.time()
    body = {"kind": ha.GRANT_KIND, "v": 1, "grant_id": gid, "owner": get_trusted_kernel_identity(),
            "ops": [ha.OP_MCP_READ, ha.OP_MCP_WRITE, ha.OP_MCP_DELEGATE], "projects": [str(p) for p in projects],
            "not_before": t - 1, "expires": t + 3600, "max_uses": {ha.OP_MCP_DELEGATE: uses}}
    return {"body": body, "sig": base64.b64encode(key.sign(ha.canon(body))).decode()}


def _call(server, name, args):
    try:
        res = anyio.run(server.call_tool, name, args)
    except Exception as exc:
        return False, str(exc), None
    text = "".join(getattr(c, "text", "") for c in (getattr(res, "content", None) or []))
    if getattr(res, "is_error", False) or getattr(res, "isError", False):
        return False, text, None
    return True, text, getattr(res, "structured_content", None) or getattr(res, "structuredContent", None)


@pytest.fixture
def setup(tmp_path, monkeypatch):
    for k in (ha.PUBKEY_ENV, ha.GRANT_ENV, "AI_COORDINATOR_ROLE"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("PATH", "/nonexistent")  # nenhum cliente de worker alcancavel
    home = tmp_path / "home"
    monkeypatch.setenv("AI_COORDINATOR_HOME", str(home))
    a = tmp_path / "a"
    a.mkdir()
    key = Ed25519PrivateKey.generate()
    server = create_server()
    ok, _, task = _call(server, "create_task", {"project_path": str(a), "goal": "g"})
    assert ok
    (home / "auth").mkdir(parents=True, exist_ok=True)
    (home / "auth" / "human_ed25519.pub").write_text(_pub(key))

    def use(uses):
        p = tmp_path / f"g{time.time_ns()}.json"
        p.write_text(json.dumps(_grant(key, [a], uses)))
        monkeypatch.setenv(ha.GRANT_ENV, str(p))

    return server, task["id"], use


def _used():
    with Coordinator() as c:
        row = c.store.db.execute("SELECT n FROM human_grant_uses WHERE op=?", (ha.OP_MCP_DELEGATE,)).fetchone()
    return row[0] if row else 0


def _fake_attempt(self, task_id, category, *a, **k):
    run_id, _folder, _remaining = self.store.reserve(task_id, category, "p", 10)
    self.store.begin_worker_attempt(run_id, client="claude", model="m", attempts=json.dumps([{"client": "claude"}]))
    return run_id


@pytest.mark.parametrize("args", [
    {"input_text": "   "},
    {"input_text": "x" * 200_000},
    {"input_text": "ola", "exclude_clients": ALL_CLIENTS},
])
def test_failure_before_any_attempt_does_not_spend(setup, args):
    server, tid, use = setup
    use(1)
    for _ in range(3):
        _call(server, "delegate_to_worker", dict(args, task_id=tid, category="triage"))
    assert _used() == 0


def test_attempt_then_error_keeps_the_use(setup, monkeypatch):
    server, tid, use = setup
    use(1)

    def boom(self, task_id, category, *a, **k):
        _fake_attempt(self, task_id, category)
        raise RuntimeError("worker caiu")

    monkeypatch.setattr(Coordinator, "delegate", boom)
    ok, text, _ = _call(server, "delegate_to_worker", {"task_id": tid, "category": "triage", "input_text": "ola"})
    assert not ok
    assert _used() == 1
    ok, text, _ = _call(server, "delegate_to_worker", {"task_id": tid, "category": "triage", "input_text": "ola"})
    assert not ok and "esgotou" in text


def test_attempt_then_success_keeps_the_use(setup, monkeypatch):
    server, tid, use = setup
    use(2)

    def fine(self, task_id, category, *a, **k):
        return {"task_id": task_id, "run_id": _fake_attempt(self, task_id, category), "status": "complete", "attempts": [{}]}

    monkeypatch.setattr(Coordinator, "delegate", fine)
    ok, _, _ = _call(server, "delegate_to_worker", {"task_id": tid, "category": "triage", "input_text": "ola"})
    assert ok and _used() == 1


def test_unreadable_attempt_record_counts_as_attempt(setup, monkeypatch):
    server, tid, use = setup
    use(1)

    def garbled(self, task_id, category, *a, **k):
        run_id = _fake_attempt(self, task_id, category)
        with self.store.transaction():
            self.store.db.execute("UPDATE runs SET attempts='nao-e-json' WHERE id=?", (run_id,))
        raise RuntimeError("falhou")

    monkeypatch.setattr(Coordinator, "delegate", garbled)
    _call(server, "delegate_to_worker", {"task_id": tid, "category": "triage", "input_text": "ola"})
    assert _used() == 1


def test_refund_never_goes_below_zero_and_ignores_grants_without_limit(setup):
    _server, _tid, use = setup
    use(1)
    body = ha.load_grant()["body"]
    with Coordinator() as c:
        assert ha.consume(c.store, body, ha.OP_MCP_DELEGATE) == 0

        def n():
            return c.store.db.execute("SELECT n FROM human_grant_uses WHERE grant_id=?", (body["grant_id"],)).fetchone()[0]

        ha.refund(c.store, dict(body, max_uses={}), ha.OP_MCP_DELEGATE)  # sem limite para a operacao: nada a devolver
        assert n() == 1
        ha.refund(c.store, body, ha.OP_MCP_DELEGATE)
        ha.refund(c.store, body, ha.OP_MCP_DELEGATE)
        assert n() == 0


def test_without_key_nothing_is_counted(tmp_path, monkeypatch):
    for k in (ha.PUBKEY_ENV, ha.GRANT_ENV, "AI_COORDINATOR_ROLE"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("AI_COORDINATOR_HOME", str(tmp_path / "home"))
    (tmp_path / "a").mkdir()
    server = create_server()
    ok, _, t = _call(server, "create_task", {"project_path": str(tmp_path / "a"), "goal": "g"})
    assert ok
    ok, text, _ = _call(server, "delegate_to_worker", {"task_id": t["id"], "category": "triage", "input_text": "   "})
    assert not ok and "Entrada" in text
    with Coordinator() as c:
        assert c.store.db.execute("SELECT name FROM sqlite_master WHERE name='human_grant_uses'").fetchone() is None
