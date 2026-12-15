"""Testes do harness de tokens (sem modelo). Uso: ALPHA2_SRC=<src> python3 -m pytest tests/test_token_harness.py"""
import argparse
import json
import os
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "harness"))
import token_harness as H  # noqa: E402

SRC = os.environ.get("ALPHA2_SRC")
pytestmark = pytest.mark.skipif(not SRC or not Path(SRC, "ai_coordinator").exists(), reason="ALPHA2_SRC ausente")


@pytest.fixture(scope="module")
def corpus():
    return H.load_corpus(SRC)


def ns(**kw):
    base = dict(confirm_veritas_idle=True, veritas_lock=None, ignore_process=list(H.BUSY_PATTERNS) + ["claude"],
                max_runs=5, selftest=False)
    base.update(kw)
    return argparse.Namespace(**base)


def test_battery_is_deterministic_and_repeats_facts(corpus):
    a, b = H.build_battery(corpus, 3), H.build_battery(corpus, 3)
    assert a == b
    seen, repeats = set(), 0
    for t in a:
        repeats += sum(1 for f in t["facts"] if f in seen)
        seen.update(t["facts"])
    assert repeats >= 1 and any(t["mutation"] for t in a)


def test_grade_accepts_oracle_and_rejects_wrong(corpus):
    facts = [f for f in corpus.facts if f.kind in ("sig", "const")][:4]
    good = {f"f{f.fid}": corpus.value(f) for f in facts}
    assert H.grade(corpus, facts, good)["accuracy"] == 1.0
    bad = dict(good, **{f"f{facts[0].fid}": "nada"})
    assert H.grade(corpus, facts, bad)["correct"] == 3


def test_parse_answers_last_json_line():
    txt = 'pensando...\n{"answers": {"f1": "a,b"}}\n'
    assert H.parse_answers(txt) == {"f1": "a,b"}
    assert H.parse_answers("sem json") == {}


def test_usage_sums_model_usage_and_counts_requests():
    ev = [(0, {"type": "system", "subtype": "init", "apiKeySource": "none"}),
          (1, {"type": "assistant", "message": {"id": "a", "usage": {"input_tokens": 1}, "content": []}}),
          (2, {"type": "assistant", "message": {"id": "b", "usage": {"input_tokens": 1}, "content": []}}),
          (3, {"type": "result", "modelUsage": {"m": {"inputTokens": 5, "cacheCreationInputTokens": 7,
                                                      "cacheReadInputTokens": 11, "outputTokens": 13}}})]
    u = H.usage_of(ev)
    assert (u["total"], u["uncached"], u["requests"], u["usage_source"]) == (36, 25, 2, "real")


def test_preflight_refuses_paid_env_and_missing_confirmation(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    probs = H.preflight(ns(confirm_veritas_idle=False))
    assert any("ANTHROPIC_API_KEY" in p for p in probs) and any("VERITAS" in p for p in probs)


def test_preflight_refuses_veritas_lock(tmp_path, monkeypatch):
    for k in H.PAID_ENV:
        monkeypatch.delenv(k, raising=False)
    lock = tmp_path / "v.lock"
    lock.write_text("1")
    assert any("trava da VERITAS" in p for p in H.preflight(ns(veritas_lock=str(lock))))


def test_guard_stops_on_non_subscription_and_quota(tmp_path, monkeypatch):
    monkeypatch.setattr(H, "OWN_LOCK", str(tmp_path / "own.lock"))
    with H.Guard(ns()) as g:
        with pytest.raises(StopIteration):
            g.after({"api_key_source": "ANTHROPIC_API_KEY", "result_text": "", "is_error": False,
                     "rate_limit_events": []}, {"stderr_tail": ""})
        with pytest.raises(StopIteration):
            g.after({"api_key_source": "none", "result_text": "", "is_error": False, "rate_limit_events": []},
                    {"stderr_tail": "Claude usage limit reached"})
        g.done = 5
        with pytest.raises(StopIteration):
            g.before()
    assert not (tmp_path / "own.lock").exists()


def test_child_env_strips_paid_routes(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://x")
    env = H.child_env()
    assert "ANTHROPIC_API_KEY" not in env and "ANTHROPIC_BASE_URL" not in env


def test_fast_memory_invalidated_by_source_change(corpus, tmp_path):
    ws = H.make_workspace(Path(SRC), tmp_path / "ws", [])
    f = next(x for x in corpus.facts if x.kind == "const")
    m = H.FastMemory()
    m.put(ws, f, "v")
    assert m.get(ws, f) == "v"
    with (ws / f.file).open("a") as fh:
        fh.write("\n# muda\n")
    assert m.get(ws, f) is None


def test_full_map_is_counted_in_coord_prompt(corpus):
    assert len(H.full_map(corpus).encode()) > 50_000
    facts = corpus.facts[:2]
    assert len(H.selective_map(corpus, facts).encode()) < 2_000


def test_no_execute_sends_nothing(tmp_path):
    with pytest.raises(SystemExit):
        H.main(["run", "--src", SRC, "--out", str(tmp_path)])
    assert not (tmp_path / "results.jsonl").exists()
