"""Testes reproduzíveis de DUET-017 (P-D17). Rodar com PYTHONPATH=<arvore com D-reconcile-v2>/src."""
import os, random, sys, tempfile
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
os.environ["AI_COORDINATOR_EXTERNAL_RECONCILE"] = "1"
import d17_reconcile_adversarial as d

def run(fn, *a, **k):
    with tempfile.TemporaryDirectory() as td:
        return fn(td, random.Random(7), *a, **k)

@pytest.mark.parametrize("variant,expect_bad", [("baseline", True), ("fixed", False)])
def test_lag_retry(variant, expect_bad):
    assert (run(d.s2_lag_retry, 30, variant, idem=False)["duplicate_effects"] > 0) == expect_bad

@pytest.mark.parametrize("variant,expect_bad", [("baseline", True), ("fixed", False)])
def test_crash_mid(variant, expect_bad):
    assert (run(d.s4_crash_mid, 20, variant)["duplicate_effects"] > 0) == expect_bad

@pytest.mark.parametrize("variant,expect_bad", [("baseline", True), ("fixed", False)])
def test_late_apply(variant, expect_bad):
    assert (run(d.s5_late_apply, 30, variant)["orphan_effects_ledger_says_compensated"] > 0) == expect_bad

@pytest.mark.parametrize("variant,expect_bad", [("baseline", True), ("fixed", False)])
def test_state_and_scope(variant, expect_bad):
    r = run(d.s6_state_and_scope, 30, variant)
    assert (r["confirm_regressions"] > 0) == expect_bad
    assert (r["cross_task_wrong_confirms"] > 0) == expect_bad
    assert r["intent_after_cancel"].startswith("refused") != expect_bad

def test_concurrent_fixed_no_duplicates():
    r = run(d.s3_concurrent, 40, "fixed", idem=False, procs=4, api=True)
    assert r["duplicate_effects"] == 0 and r["state_regressions"] == 0
    assert r["after_repass"] == {"compensated": 40}

def test_ack_loss_honest_destination():
    r = run(d.s1_ack_loss, 40, "fixed")
    assert r["wrong_applied"] == 0 and r["missed"] == 0
