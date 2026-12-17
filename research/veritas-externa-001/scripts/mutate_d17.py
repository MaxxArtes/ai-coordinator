"""Mutation testing da correção P-D17: cada mutante deve fazer reaparecer duplicação/regressão."""
import json, os, re, subprocess, sys, tempfile, shutil
from pathlib import Path
SRC = Path(__file__).resolve().parent / "d17_reconcile_adversarial.py"
MUT = {
 "M1_no_lease": ('if row and row[2] > now and row[0] != owner:', 'if False:'),
 "M2_no_sent_marker": ('if sent is None or (time.time() - sent) > max(dest.lag * 3, 0.5):', 'if True:'),
 "M3_no_check_before_act": ('    if not dest.is_comp(k):\n        if sent', '    if True:\n        if sent'),
 "M4_no_confirm_guard": ('if st not in (ResourceState.INTENT_RECORDED, ResourceState.UNCERTAIN, ResourceState.APPLIED):', 'if False:'),
 "M5_no_key_scope": ('scope = (lambda t, k: f"{t}:{k}") if variant != "baseline" else (lambda t, k: k)', 'scope = (lambda t, k: k)'),
}
base = SRC.read_text()
env = dict(os.environ, AI_COORDINATOR_EXTERNAL_RECONCILE="1")
res = {}
for name, (a, b) in MUT.items():
    assert base.count(a) >= 1, name
    td = tempfile.mkdtemp(); p = Path(td) / "d17.py"; p.write_text(base.replace(a, b, 1))
    out = subprocess.run([sys.executable, "-P", str(p), "--seed", "1", "--n", "60", "--variant", "fixed"],
                         capture_output=True, text=True, env=env, timeout=600).stdout
    d = json.loads(out)
    bad = (d["S2_lag_nonidem"]["duplicate_effects"] + d["S3c_concurrent_4proc_nonidem"]["duplicate_effects"]
           + d["S4_crash_mid"]["duplicate_effects"] + d["S4b_crash_mid_slow_restart"]["duplicate_effects"] + d["S3b_concurrent_storeapi_nonidem"]["duplicate_effects"] + d["S3_concurrent_nonidem"]["duplicate_effects"] + d["S6_state_scope"]["confirm_regressions"]
           + d["S6_state_scope"]["cross_task_wrong_confirms"] + d["S3_concurrent_nonidem"]["state_regressions"])
    res[name] = dict(killed=bad > 0, signal=bad)
    shutil.rmtree(td)
print(json.dumps(res, indent=1))
