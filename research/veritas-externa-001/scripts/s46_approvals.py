"""DUET-046 (material privado): aprovação humana no broker e tamanho das requisições.
A) aprovar e repetir a chamada conclui a operação? B) parâmetros grandes guardados antes do limite de
tamanho; C) arquivo de requisição grande (esparso) lido inteiro pela caixa de correio, mesmo com token
inválido. C roda num processo filho para medir o pico de memória. Uso: TREE OUT.json [C_MiB]"""
import json, os, resource, subprocess, sys, tempfile, tracemalloc
from pathlib import Path
tree, out = sys.argv[1], sys.argv[2]
c_mib = int(sys.argv[3]) if len(sys.argv) > 3 else 256
if os.environ.get("S46_CHILD"):
    sys.path.insert(0, os.path.join(tree, "src"))
    from ai_coordinator.storage import Store
    base = Path(tempfile.mkdtemp(prefix="s46c_")); coord, sbox = base / "coord", base / "sbox"
    coord.mkdir(); (sbox / ".broker" / "requests").mkdir(parents=True); (sbox / ".broker" / "responses").mkdir()
    broker = Store(root=coord).tool_broker
    hwm = lambda: int([l for l in open("/proc/self/status") if l.startswith("VmHWM")][0].split()[1])
    before = hwm()
    p = sbox / ".broker" / "requests" / "big.json"
    with open(p, "wb") as f:  # sparse: no disk cost for the worker
        f.write(b'{"token": "x", "pad": "'); f.truncate(c_mib * 1024 * 1024)
    disk_kib = os.stat(p).st_blocks // 2
    try:
        r = broker.process_mailbox(sbox, os.getpid()); outcome = [x.get("error", x.get("status")) for x in r]
    except BaseException as e:
        outcome = type(e).__name__
    after = hwm()
    print(json.dumps({"file_mib": c_mib, "disk_kib": disk_kib, "peak_rss_growth_mib": round((after - before) / 1024, 1), "outcome": outcome}))
    sys.exit(0)
sys.path.insert(0, os.path.join(tree, "src"))
from ai_coordinator.storage import Store
from ai_coordinator import tool_broker as TB
res = {"tree": tree}
base = Path(tempfile.mkdtemp(prefix="s46_")); coord, proj = base / "coord", base / "proj"
coord.mkdir(); proj.mkdir()
store = Store(root=coord, supervisor_key="s46_supervisor_key_0123456789"); broker = store.tool_broker
tok = broker.token_manager.issue_token(task_id="t", run_id="r", worker_pid=os.getpid(), project_root=proj,
                                       allowed_tools=["mutate_checkpoint"], max_calls=50, ttl_seconds=900)
# A) approval cycle
cycles = []
params = {"checkpoint": "c1", "change": "x"}
for i in range(10):
    try:
        broker.execute(tok, "mutate_checkpoint", params, caller_pid=os.getpid()); cycles.append("completed"); continue
    except TB.ToolApprovalRequired as e:
        aid = e.approval_id
    ok = broker.approve_request(aid, "s46_supervisor_key_0123456789")
    try:
        r = broker.execute(tok, "mutate_checkpoint", params, caller_pid=os.getpid())
        cycles.append("completed_after_approval")
    except TB.ToolApprovalRequired as e2:
        cycles.append("new_approval_requested" if e2.approval_id != aid else "same_id")
    except Exception as e3:
        cycles.append("after_approval:" + type(e3).__name__)
res["A_cycles"] = {k: cycles.count(k) for k in set(cycles)}
st = [v["status"] for v in broker.pending_approvals.values()]
res["A_pending_entries"] = {"total": len(st), "approved": st.count("approved"), "pending": st.count("pending")}
res["A_reapprove_same_id"] = broker.approve_request(aid, "s46_supervisor_key_0123456789")
res["A_approve_unknown"] = broker.approve_request("0" * 16, "s46_supervisor_key_0123456789")
res["A_entries_have_expiry"] = any(k in v for v in broker.pending_approvals.values() for k in ("expires_at", "ttl"))
# A2) a guarded tool with a real handler: does approval ever lead to execution? replay, other params, other run
TB_ = TB
calls = []
broker.registry.register(TB_.ToolDefinition(name="s46_guarded", description="teste", handler=lambda ctx, p: calls.append(p) or {"done": True},
                                             policy_mode=TB_.ToolPolicyMode.REQUIRES_APPROVAL, is_mutation=True))
def attempt(tk, prm):
    try:
        broker.execute(tk, "s46_guarded", prm, caller_pid=os.getpid()); return "executed"
    except TB.ToolApprovalRequired as e:
        return ("approval_required", e.approval_id)
    except Exception as e:
        return type(e).__name__
tokg = broker.token_manager.issue_token(task_id="tg", run_id="rg", worker_pid=os.getpid(), project_root=proj,
                                        allowed_tools=["s46_guarded"], max_calls=200, ttl_seconds=900)
tokg_other_run = broker.token_manager.issue_token(task_id="tg", run_id="rg2", worker_pid=os.getpid(), project_root=proj,
                                                  allowed_tools=["s46_guarded"], max_calls=200, ttl_seconds=900)
g = {}
r1 = attempt(tokg, {"x": 1}); broker.approve_request(r1[1], "s46_supervisor_key_0123456789")
g["other_params_after_approval"] = attempt(tokg, {"x": 2}) if True else None
g["other_run_after_approval"] = attempt(tokg_other_run, {"x": 1})
g["same_call_after_approval"] = attempt(tokg, {"x": 1})
g["replay_same_call"] = attempt(tokg, {"x": 1})
g = {k: (v if isinstance(v, str) else v[0]) for k, v in g.items()}
g["handler_ran_times"] = len(calls)
flood = [attempt(tokg, {"n": i}) for i in range(60)]
g["flood_60_distinct_calls"] = {k: sum(1 for f in flood if (f if isinstance(f, str) else f[0]) == k) for k in {(f if isinstance(f, str) else f[0]) for f in flood}}
g["pending_after_flood"] = sum(1 for a in broker.pending_approvals.values() if a["task_id"] == "tg" and a["status"] == "pending")
res["A2_guarded_tool"] = g
# B) large parameters stored before the size check (default max_payload_bytes 65536)
tok2 = broker.token_manager.issue_token(task_id="t2", run_id="r2", worker_pid=os.getpid(), project_root=proj,
                                        allowed_tools=["mutate_checkpoint"], max_calls=50, ttl_seconds=900)
big = {"blob": "A" * (8 * 1024 * 1024)}
tracemalloc.start(); s0 = tracemalloc.take_snapshot()
n_req = 0; n_other = {}
for i in range(50):
    try:
        broker.execute(tok2, "mutate_checkpoint", {"blob": big["blob"] + str(i)}, caller_pid=os.getpid())
    except TB.ToolApprovalRequired:
        n_req += 1
    except Exception as e:
        n_other[type(e).__name__] = n_other.get(type(e).__name__, 0) + 1
cur, peak = tracemalloc.get_traced_memory(); tracemalloc.stop()
res["B_large_params"] = {"payload_mib_each": 8, "calls": 50, "approval_requests_stored": n_req, "other": n_other,
                         "retained_mib": round(cur / 2**20, 1), "limit_bytes": 65536}
# C) mailbox reads the whole request file
r = subprocess.run([sys.executable, __file__, tree, out, str(c_mib)], env={**os.environ, "S46_CHILD": "1"},
                   capture_output=True, text=True, timeout=110)
res["C_mailbox_big_request"] = json.loads(r.stdout.strip().splitlines()[-1]) if r.returncode == 0 and r.stdout.strip() else {"rc": r.returncode, "err": r.stderr[-400:]}
print(json.dumps(res, indent=1))
json.dump(res, open(out, "w"), indent=1)
