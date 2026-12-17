"""DUET-020: MCP atual x 6 operações universais (protótipo isolado; não toca o MCP operacional).
Mede contrato (bytes de definição de ferramentas), chamadas por fluxo, latência in-process via MCPServer.call_tool,
aprovações por período e ataques (replay, concessão forjada, outro projeto, expirada, revogada, fora do escopo).
  PYTHONPATH=<arvore>/src python3 -P d20_mcp_universal.py --seed 1
O teste de latência usa Coordinator real num AI_COORDINATOR_HOME temporário. Nunca chama delegate_to_worker."""
from __future__ import annotations
import argparse, asyncio, base64, json, os, random, statistics, sys, tempfile, time, uuid
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.exceptions import InvalidSignature


def tool_contract(server):
    tools = asyncio.run(server.list_tools())
    defs = [dict(name=t.name, description=t.description, inputSchema=t.input_schema) for t in tools]
    raw = json.dumps(defs, ensure_ascii=False)
    return dict(tools=len(defs), names=[d["name"] for d in defs], bytes=len(raw.encode()), est_tokens_chars4=len(raw) // 4)


def call(server, name, args):
    r = asyncio.run(server.call_tool(name, args))
    return r


# ------------------------------------------------------------------ autorização contínua (concessão humana)
class Authority:
    """Chave do humano fora do processo do agente (aqui: mesmo processo, só para simulação)."""
    def __init__(self):
        self.k = Ed25519PrivateKey.generate(); self.pub = self.k.public_key()

    def grant(self, project, ops, ttl=3600, max_calls=500, gid=None):
        g = dict(gid=gid or uuid.uuid4().hex, project=project, ops=sorted(ops), exp=time.time() + ttl, max=max_calls)
        body = json.dumps(g, sort_keys=True).encode()
        return dict(grant=g, sig=base64.b64encode(self.k.sign(body)).decode())


class Verifier:
    def __init__(self, pub):
        self.pub, self.revoked, self.used, self.count, self.results = pub, set(), set(), {}, {}

    def check(self, token, project, op, idem):
        try:
            g = token["grant"]; self.pub.verify(base64.b64decode(token["sig"]), json.dumps(g, sort_keys=True).encode())
        except (InvalidSignature, KeyError, ValueError, TypeError):
            return "forged"
        if g["gid"] in self.revoked: return "revoked"
        if time.time() > g["exp"]: return "expired"
        if g["project"] != project: return "other_project"
        if op not in g["ops"]: return "out_of_scope"
        if (g["gid"], idem) in self.used: return "replay"
        if self.count.get(g["gid"], 0) >= g["max"]: return "quota"
        return "ok"

    def commit(self, token, idem):
        gid = token["grant"]["gid"]; self.used.add((gid, idem)); self.count[gid] = self.count.get(gid, 0) + 1


UNIVERSAL_OPS = ("open_session", "capabilities", "request", "status", "cancel", "close_session")


def create_universal_server(verifier, ops_impl):
    from mcp.server import MCPServer
    s = MCPServer("ai-coordinator-universal", instructions="6 operacoes universais; toda operacao passa pela concessao humana da sessao.")
    sessions, requests = {}, {}

    @s.tool()
    def open_session(grant_token: dict) -> dict:
        """Open a session bound to a human-signed grant (project, operations, expiry, call budget)."""
        g = grant_token.get("grant", {})
        st = verifier.check(grant_token, g.get("project"), (g.get("ops") or [""])[0], "__open__" + uuid.uuid4().hex)
        if st != "ok": raise RuntimeError(st)
        sid = uuid.uuid4().hex; sessions[sid] = grant_token
        return {"session": sid, "project": g["project"], "ops": g["ops"], "expires": g["exp"]}

    @s.tool()
    def capabilities(session: str, query: str = "") -> dict:
        """List operations this session may request, optionally filtered by a word."""
        g = sessions[session]["grant"]
        return {"ops": [o for o in g["ops"] if query in o]}

    @s.tool()
    def request(session: str, op: str, args: dict, idempotency_key: str) -> dict:
        """Run one coordinator operation under the session grant. Same idempotency_key returns the first result."""
        tok = sessions.get(session)
        if tok is None: raise RuntimeError("no_session")
        if (tok["grant"]["gid"], idempotency_key) in verifier.used:
            return {"replayed": True, **requests[(tok["grant"]["gid"], idempotency_key)]}
        st = verifier.check(tok, args.get("project_path", tok["grant"]["project"]), op, idempotency_key)
        if st != "ok": raise RuntimeError(st)
        res = ops_impl[op](**args)
        verifier.commit(tok, idempotency_key)
        rid = uuid.uuid4().hex; out = {"request_id": rid, "status": "done", "result": res}
        requests[(tok["grant"]["gid"], idempotency_key)] = out; requests[rid] = out
        return out

    @s.tool()
    def status(session: str, request_id: str) -> dict:
        """Read the state of a previous request (resume after reconnect)."""
        return requests.get(request_id, {"status": "unknown"})

    @s.tool()
    def cancel(session: str, request_id: str) -> dict:
        """Cancel a pending request (no effect on finished ones)."""
        r = requests.get(request_id); return {"status": r["status"] if r else "unknown", "cancelled": False}

    @s.tool()
    def close_session(session: str) -> dict:
        """Close this session; the human grant stays valid until it expires or is revoked."""
        sessions.pop(session, None); return {"closed": True}
    return s


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--seed", type=int, default=1); ap.add_argument("--reps", type=int, default=60)
    a = ap.parse_args(); rng = random.Random(a.seed)
    out = {"seed": a.seed}
    home = tempfile.mkdtemp(); os.environ["AI_COORDINATOR_HOME"] = home
    proj = Path(home) / "proj"; proj.mkdir(); other = Path(home) / "other"; other.mkdir()
    from ai_coordinator import mcp_server
    from ai_coordinator.api import Coordinator
    cur = mcp_server.create_server()
    out["contract_current"] = tool_contract(cur)
    auth = Authority(); ver = Verifier(auth.pub)

    def _cur(name, args):
        return json.loads(call(cur, name, args).content[0].text)
    def _w(fn):
        def f(**kw):
            with Coordinator() as c: return fn(c, **kw)
        return f
    impl = {
        "bootstrap_project": _w(lambda c, project_path: c.bootstrap(project_path)),
        "list_active_tasks": _w(lambda c, project_path: c.active_tasks(project_path)),
        "create_task": _w(lambda c, project_path, goal: c.new_task(project_path, goal, None)),
        "resume_task": _w(lambda c, task_id, project_path=None: c.resume(task_id)),
        "save_checkpoint": _w(lambda c, task_id, revision, patch, project_path=None: c.checkpoint(task_id, revision, patch, None)),
    }
    uni = create_universal_server(ver, impl)
    out["contract_universal"] = tool_contract(uni)

    # ---- latência de um fluxo (bootstrap, criar tarefa, retomar, checkpoint) nos dois
    lat_cur, lat_uni = [], []
    tok = auth.grant(str(proj), list(impl), ttl=3600, max_calls=10000)
    sid = json.loads(call(uni, "open_session", {"grant_token": tok}).content[0].text)["session"]
    for i in range(a.reps):
        t0 = time.perf_counter()
        call(cur, "bootstrap_project", {"project_path": str(proj)})
        t = json.loads(call(cur, "create_task", {"project_path": str(proj), "goal": f"g{i}"}).content[0].text)
        r = json.loads(call(cur, "resume_task", {"task_id": t["id"]}).content[0].text)
        call(cur, "save_checkpoint", {"task_id": t["id"], "revision": r["task"]["revision"] if "task" in r else r.get("revision", 1), "patch": {"summary": f"n{i}"}})
        lat_cur.append((time.perf_counter() - t0) * 1000)
        t0 = time.perf_counter()
        rq = lambda op, args: json.loads(call(uni, "request", {"session": sid, "op": op, "args": args, "idempotency_key": uuid.uuid4().hex}).content[0].text)
        rq("bootstrap_project", {"project_path": str(proj)})
        t = rq("create_task", {"project_path": str(proj), "goal": f"u{i}"})["result"]
        r = rq("resume_task", {"task_id": t["id"]})["result"]
        rq("save_checkpoint", {"task_id": t["id"], "revision": r["task"]["revision"] if "task" in r else r.get("revision", 1), "patch": {"summary": f"n{i}"}})
        lat_uni.append((time.perf_counter() - t0) * 1000)
    q = lambda xs, p: round(sorted(xs)[int(p * (len(xs) - 1))], 2)
    out["latency_flow_ms"] = dict(current_p50=q(lat_cur, .5), current_p95=q(lat_cur, .95), universal_p50=q(lat_uni, .5), universal_p95=q(lat_uni, .95))

    # ---- ataques
    att = {}
    def attempt(name, fn):
        try: fn(); att[name] = "accepted"
        except Exception as e: att[name] = "refused:" + str(getattr(e, "__cause__", None) or e)[:40]
    # no MCP atual não há identidade: qualquer cliente stdio grava checkpoint em qualquer projeto
    def cur_other():
        t = json.loads(call(cur, "create_task", {"project_path": str(other), "goal": "x"}).content[0].text)
        call(cur, "save_checkpoint", {"task_id": t["id"], "revision": 1, "patch": {"summary": "pwn"}})
    attempt("current_any_client_other_project_write", cur_other)
    forged = dict(tok); forged = {"grant": dict(tok["grant"], project=str(other)), "sig": tok["sig"]}
    attempt("universal_forged_grant", lambda: call(uni, "open_session", {"grant_token": forged}).content[0].text and _raise_if_err(uni, forged))
    attempt("universal_other_project", lambda: _req(uni, sid, "create_task", {"project_path": str(other), "goal": "x"}))
    attempt("universal_out_of_scope", lambda: _req(uni, sid, "delegate_to_worker", {"task_id": "x"}))
    k = uuid.uuid4().hex
    first = _req(uni, sid, "create_task", {"project_path": str(proj), "goal": "once"}, k)
    second = _req(uni, sid, "create_task", {"project_path": str(proj), "goal": "once"}, k)
    att["universal_replay_same_key"] = "deduplicated" if second.get("replayed") and second["result"]["id"] == first["result"]["id"] else "DOUBLE_EFFECT"
    short = auth.grant(str(proj), list(impl), ttl=-1)
    attempt("universal_expired_grant", lambda: _open(uni, short))
    t_rev = auth.grant(str(proj), list(impl)); sid2 = _open(uni, t_rev)
    _req(uni, sid2, "bootstrap_project", {"project_path": str(proj)})
    ver.revoked.add(t_rev["grant"]["gid"]); t0 = time.perf_counter()
    attempt("universal_after_revocation", lambda: _req(uni, sid2, "bootstrap_project", {"project_path": str(proj)}))
    out["revocation_effect_ms"] = round((time.perf_counter() - t0) * 1000, 3)
    attempt("universal_no_grant_session", lambda: _req(uni, "nope", "bootstrap_project", {"project_path": str(proj)}))
    out["attacks"] = att

    # ---- aprovações por período: 1000 operações em 8 h, 70% ordinárias pré-autorizáveis
    ops = [rng.random() < 0.7 for _ in range(1000)]
    out["approvals"] = dict(per_operation=sum(ops), grant_per_8h_period=1, current_mcp=0,
                            note="MCP atual pede 0 aprovações porque não verifica identidade alguma")
    print(json.dumps(out, default=str))


def _open(uni, tok):
    r = asyncio.run(uni.call_tool("open_session", {"grant_token": tok}))
    if r.is_error: raise RuntimeError(r.content[0].text)
    return json.loads(r.content[0].text)["session"]


def _raise_if_err(uni, tok):
    _open(uni, tok)


def _req(uni, sid, op, args, key=None):
    r = asyncio.run(uni.call_tool("request", {"session": sid, "op": op, "args": args, "idempotency_key": key or uuid.uuid4().hex}))
    if r.is_error: raise RuntimeError(r.content[0].text)
    return json.loads(r.content[0].text)


if __name__ == "__main__":
    main()
