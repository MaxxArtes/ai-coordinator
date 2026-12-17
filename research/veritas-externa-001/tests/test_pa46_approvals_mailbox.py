"""P-A46 (material privado, não publicar): aprovação humana que de fato libera uma execução,
limites das aprovações pendentes e da leitura da caixa de correio. PYTHONPATH=<arvore>/src."""
import json, os, time
from pathlib import Path
import pytest
from ai_coordinator.storage import Store
from ai_coordinator import tool_broker as TB

KEY = "pa46_supervisor_key_0123456789"

@pytest.fixture
def env(tmp_path):
    coord, proj, sbox = tmp_path / "coord", tmp_path / "proj", tmp_path / "sbox"
    for d in (coord, proj, sbox): d.mkdir()
    broker = Store(root=coord, supervisor_key=KEY).tool_broker
    calls = []
    broker.registry.register(TB.ToolDefinition(
        name="guarded", description="t", handler=lambda ctx, p: calls.append(p) or {"done": True},
        policy_mode=TB.ToolPolicyMode.REQUIRES_APPROVAL, is_mutation=True))
    def token(task="t", run="r", tools=("guarded",), max_calls=500):
        return broker.token_manager.issue_token(task_id=task, run_id=run, worker_pid=os.getpid(), project_root=proj,
                                                allowed_tools=list(tools), max_calls=max_calls, ttl_seconds=900)
    return broker, token, calls, sbox

def ask(broker, tok, params):
    with pytest.raises(TB.ToolApprovalRequired) as e:
        broker.execute(tok, "guarded", params, caller_pid=os.getpid())
    return e.value.approval_id

def test_approved_call_executes_once(env):
    broker, token, calls, _ = env
    tok = token()
    aid = ask(broker, tok, {"x": 1})
    assert broker.approve_request(aid, KEY)
    assert broker.execute(tok, "guarded", {"x": 1}, caller_pid=os.getpid())
    assert calls == [{"x": 1}]
    ask(broker, tok, {"x": 1})  # replay needs a new approval
    assert calls == [{"x": 1}]

def test_approval_bound_to_parameters(env):
    broker, token, calls, _ = env
    tok = token()
    broker.approve_request(ask(broker, tok, {"x": 1}), KEY)
    ask(broker, tok, {"x": 2})
    assert calls == []

def test_approval_bound_to_run(env):
    broker, token, calls, _ = env
    broker.approve_request(ask(broker, token(run="r1"), {"x": 1}), KEY)
    ask(broker, token(run="r2"), {"x": 1})
    assert calls == []

def test_wrong_key_does_not_approve(env):
    broker, token, calls, _ = env
    tok = token(); aid = ask(broker, tok, {"x": 1})
    with pytest.raises(TB.ToolAccessDeniedError):
        broker.approve_request(aid, "wrong")
    ask(broker, tok, {"x": 1})
    assert calls == []

def test_approve_twice_and_unknown(env):
    broker, token, _, _ = env
    aid = ask(broker, token(), {"x": 1})
    assert broker.approve_request(aid, KEY) is True
    assert broker.approve_request(aid, KEY) is False
    assert broker.approve_request("0" * 16, KEY) is False

def test_expired_approval_is_not_used(env, monkeypatch):
    broker, token, calls, _ = env
    tok = token(); aid = ask(broker, tok, {"x": 1})
    broker.approve_request(aid, KEY)
    real = time.monotonic
    monkeypatch.setattr(TB.time, "monotonic", lambda: real() + TB.APPROVAL_TTL_SECONDS + 1)
    ask(broker, tok, {"x": 1})
    assert calls == []
    assert aid not in broker.pending_approvals

def test_pending_approvals_bounded_per_task(env):
    broker, token, _, _ = env
    tok = token()
    for i in range(TB.APPROVAL_PENDING_MAX_PER_TASK):
        ask(broker, tok, {"n": i})
    with pytest.raises(TB.BrokerRateLimitExceededError):
        broker.execute(tok, "guarded", {"n": "extra"}, caller_pid=os.getpid())
    other = token(task="t2")
    ask(broker, other, {"n": 0})  # another task is not blocked

def test_oversized_parameters_are_not_stored(env):
    broker, token, _, _ = env
    tok = token()
    with pytest.raises(TB.BrokerRateLimitExceededError):
        broker.execute(tok, "guarded", {"blob": "A" * 200_000}, caller_pid=os.getpid())
    assert all(len(json.dumps(a["parameters"])) < 100_000 for a in broker.pending_approvals.values())
    assert not broker.pending_approvals

def test_mailbox_refuses_large_request_without_reading_it(env):
    broker, token, _, sbox = env
    req = sbox / ".broker" / "requests"; req.mkdir(parents=True); (sbox / ".broker" / "responses").mkdir()
    with open(req / "big.json", "wb") as f:
        f.write(b'{"token": "x", "pad": "'); f.truncate(64 * 1024 * 1024)
    hwm = lambda: int([l for l in open("/proc/self/status") if l.startswith("VmHWM")][0].split()[1])
    before = hwm()
    out = broker.process_mailbox(sbox, os.getpid())
    assert [o.get("error") for o in out] == ["MailboxRequestTooLargeError"]
    assert hwm() - before < 16 * 1024  # KiB
    assert not (req / "big.json").exists()

def test_mailbox_normal_request_still_works(env):
    broker, token, _, sbox = env
    req = sbox / ".broker" / "requests"; req.mkdir(parents=True); (sbox / ".broker" / "responses").mkdir()
    tok = token(tools=("echo_payload",))
    (req / "a.json").write_text(json.dumps({"token": tok, "tool": "echo_payload", "parameters": {"payload": "oi"}, "caller_pid": os.getpid()}))
    out = broker.process_mailbox(sbox, os.getpid())
    assert out and out[0]["status"] == "success"
