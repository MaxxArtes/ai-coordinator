"""Quota reading normalization, reserve projection and the read-only `quota status` CLI.

Every fixture is synthetic and lives under tmp_path. The live aviso-cota state directory is never
read: an autouse fixture points AVISO_COTA_DIR at an empty decoy directory.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys
import time

import pytest

from ai_coordinator import cli
from ai_coordinator import quota_normalize as qn

NOW = 1796200000.0
SRC = Path(__file__).resolve().parents[1] / "src" / "ai_coordinator"


@pytest.fixture(autouse=True)
def _decoy_state_dir(tmp_path, monkeypatch):
    decoy = tmp_path / "decoy-state-dir"
    decoy.mkdir()
    monkeypatch.setenv("AVISO_COTA_DIR", str(decoy))
    return decoy


def write(directory: Path, name: str, data) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
    return path


def claude(profile="carvalima", conta="1559a1a356", observed=NOW - 60, five=33.0, week=21.0,
           five_reset=NOW + 5400, week_reset=NOW + 500000, historico=None, esgotada=None):
    if historico is None:  # statusline_cota always appends the current numbers at observado_em
        historico = [[observed, "five_hour", five, five_reset], [observed, "seven_day", week, week_reset]]
    return {"harness": "claude", "perfil": profile, "observado_em": observed, "fonte": "statusline",
            "conta": conta, "userprofile": "C:\\synthetic\\.env-" + profile, "appdata": "C:\\synthetic",
            "versao_cliente": "2.1.0", "session_id": "00000000-0000-0000-0000-000000000000",
            "janelas": [{"id": "five_hour", "rotulo": "janela de 5 h", "usado_pct": five, "reset_epoch": five_reset},
                        {"id": "seven_day", "rotulo": "janela semanal", "usado_pct": week, "reset_epoch": week_reset}],
            "historico": historico, "esgotada": esgotada,
            "sessoes": {"s1": {"bruto": {"five_hour": [five, five_reset]}, "visto": observed}}}


def codex(profile="padrao", observed=NOW - 120, w300=14.0, w10080=2.0, esgotada=None, historico=None):
    return {"harness": "codex", "perfil": profile, "observado_em": observed, "fonte": "rollout token_count",
            "janelas": [{"id": "w300", "rotulo": "janela de 5 h", "usado_pct": w300, "reset_epoch": int(NOW + 7000)},
                        {"id": "w10080", "rotulo": "janela semanal", "usado_pct": w10080, "reset_epoch": int(NOW + 590000)}],
            "historico": historico or [], "esgotada": esgotada}


def agy_leitura(profile="padrao", observed=NOW - 100, esgotada=None):
    return {"harness": "agy", "perfil": profile, "observado_em": observed, "fonte": "usage",
            "janelas": [{"id": "gemini-5h", "rotulo": "janela de 5 h do balde gemini-5h", "usado_pct": 95.3,
                         "reset_epoch": NOW + 3000},
                        {"id": "gemini-weekly", "rotulo": "janela semanal do balde gemini-weekly", "usado_pct": 34.2,
                         "reset_epoch": NOW + 500000}],
            "esgotada": esgotada, "userprofile": "C:\\synthetic", "appdata": "C:\\synthetic",
            "nota": "grupos: Gemini Models 95,3%, Claude and GPT models 100%"}


def iso(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, timezone.utc).isoformat(timespec="seconds")


def agy_cache(observed=NOW - 100, esgotada=None, historico=None):
    return {"observed_at": observed, "source": "usage",
            "buckets": {
                "gemini-weekly": {"group": "Gemini Models", "window": "weekly", "remaining_fraction": 0.658,
                                  "reset_time": iso(NOW + 500000), "disabled": False},
                "gemini-5h": {"group": "Gemini Models", "window": "5h", "remaining_fraction": 0.25,
                              "reset_time": iso(NOW + 3000), "disabled": False},
                "3p-weekly": {"group": "Claude and GPT models", "window": "weekly", "remaining_fraction": 0,
                              "reset_time": iso(NOW + 130000), "disabled": False},
                "3p-5h": {"group": "Claude and GPT models", "window": "5h", "remaining_fraction": 1,
                          "reset_time": None, "disabled": True}},
            "esgotada": esgotada, "historico": historico or []}


def opencode(observed=NOW - 300):
    return {"harness": "opencode", "perfil": "padrao", "observado_em": observed,
            "janelas": [{"id": "openrouter-free-dia", "rotulo": "cota diaria OpenRouter :free", "usado_pct": 72,
                         "reset_epoch": NOW + 30000}],
            "esgotada": None, "nota": "contagem local do OpenRouter :free; OpenCode Zen sem medidor"}


def by_group(records, harness=None, profile=None):
    return {r["quota_group"]: r for r in records
            if (harness is None or r["harness"] == harness) and (profile is None or r["profile"] == profile)}


def rising(window="five_hour", reset=NOW + 5400, start=70.0, per_min=1.0, n=10, end=NOW):
    return [[end - 60 * (n - 1 - i), window, start + per_min * i, reset] for i in range(n)]


# ------------------------------------------------------------------ normalize: harness fixtures

def test_claude_five_hour_and_weekly_windows_are_separate_records():
    records = qn.normalize(claude(), NOW)
    assert [r["window_kind"] for r in records] == ["five_hour", "weekly"]
    five, week = records
    assert (five["harness"], five["profile"], five["account_hash"]) == ("claude", "carvalima", "1559a1a356")
    assert (five["used_percent"], five["remaining_percent"]) == (33.0, 67.0)
    assert (week["used_percent"], week["remaining_percent"]) == (21.0, 79.0)
    assert five["quota_group"] == "five_hour" and five["model_group"] is None
    assert five["source"] == "statusline" and five["confidence"] == "medium"
    assert five["freshness"] == "fresh" and five["quota_limit"] is None
    assert five["sampled_at"] == iso(NOW - 60) and five["sampled_at"].endswith("+00:00")
    assert five["reset_at"] == iso(NOW + 5400)
    assert datetime.fromisoformat(five["reset_at"]).timestamp() == NOW + 5400
    assert five["exhausted"] is False and five["error"] is None
    assert all(qn.capacity_confirmed(r) for r in records)


def test_codex_w300_w10080_map_to_five_hour_and_weekly_with_medium_confidence():
    records = qn.normalize(codex(), NOW)
    assert {r["quota_group"]: r["window_kind"] for r in records} == {"w300": "five_hour", "w10080": "weekly"}
    assert all(r["source"] == "rollout token_count" and r["confidence"] == "medium" for r in records)
    # The Codex adapter never records an account: confidence keeps the source level.
    assert all(r["account_hash"] is None for r in records)
    assert all(qn.capacity_confirmed(r) for r in records)


def test_agy_cache_gives_every_bucket_with_its_model_group(tmp_path):
    d = tmp_path / "cota"
    write(d, "leitura-agy-padrao.json", agy_leitura())
    write(d, "agy-quota-cache-padrao.json", agy_cache())
    records = by_group(qn.read_readings(d, NOW))
    assert set(records) == {"Gemini Models/gemini-weekly", "Gemini Models/gemini-5h",
                            "Claude and GPT models/3p-weekly"}  # disabled 3p-5h is skipped, like the adapter
    weekly = records["Gemini Models/gemini-weekly"]
    assert (weekly["window_id"], weekly["model_group"], weekly["window_kind"]) == ("gemini-weekly", "Gemini Models", "weekly")
    assert weekly["used_percent"] == pytest.approx(34.2) and weekly["remaining_percent"] == pytest.approx(65.8)
    assert weekly["source"] == "usage" and weekly["confidence"] == "high"
    assert weekly["files"] == ["leitura-agy-padrao.json", "agy-quota-cache-padrao.json"]
    assert records["Gemini Models/gemini-5h"]["window_kind"] == "five_hour"
    assert records["Gemini Models/gemini-5h"]["used_percent"] == 75.0
    assert qn.capacity_confirmed(weekly)
    exhausted = records["Claude and GPT models/3p-weekly"]
    assert exhausted["used_percent"] == 100.0 and exhausted["remaining_percent"] == 0.0
    assert exhausted["exhausted"] is True and exhausted["exhausted_basis"] == "used_100"
    assert exhausted["exhausted_until"] == iso(NOW + 130000)
    assert not qn.capacity_confirmed(exhausted)


def test_agy_exhaustion_marker_naming_one_model_applies_to_every_group(tmp_path):
    d = tmp_path / "cota"
    marker = {"em": NOW - 600, "ate": NOW + 86400, "texto": "RESOURCE_EXHAUSTED private detail",
              "modelo": "gemini-4-synthetic"}
    write(d, "leitura-agy-padrao.json", agy_leitura())
    write(d, "agy-quota-cache-padrao.json", agy_cache(esgotada=marker))
    records = qn.read_readings(d, NOW)
    assert records and all(r["exhausted"] is True for r in records)
    assert {r["exhausted_model"] for r in records} == {"gemini-4-synthetic"}
    assert all(not qn.capacity_confirmed(r) for r in records)
    assert "private detail" not in json.dumps(records)


def test_agy_shared_reading_without_cache_keeps_ids_and_no_group(tmp_path):
    d = tmp_path / "cota"
    write(d, "leitura-agy-carvalima.json", agy_leitura("carvalima"))
    records = by_group(qn.read_readings(d, NOW))
    assert set(records) == {"gemini-5h", "gemini-weekly"}
    assert all(r["model_group"] is None and r["confidence"] == "high" for r in records.values())
    assert records["gemini-5h"]["window_kind"] == "five_hour"


def test_agy_cache_alone_is_read(tmp_path):
    d = tmp_path / "cota"
    write(d, "agy-quota-cache-max.json", agy_cache())
    records = qn.read_readings(d, NOW)
    assert {r["profile"] for r in records} == {"max"} and len(records) == 3


def test_opencode_daily_local_count_is_low_confidence():
    (record,) = qn.normalize(opencode(), NOW)
    assert record["window_kind"] == "daily" and record["quota_group"] == "openrouter-free-dia"
    assert record["used_percent"] == 72.0 and record["remaining_percent"] == 28.0
    assert record["source"] is None and record["confidence"] == "low"
    assert record["freshness"] == "fresh"
    assert not qn.capacity_confirmed(record)


def test_claude_reading_without_account_is_low_confidence():
    records = qn.normalize(claude(conta=None), NOW)
    assert all(r["account_hash"] is None and r["confidence"] == "low" for r in records)
    assert not any(qn.capacity_confirmed(r) for r in records)


@pytest.mark.parametrize("window_id, bucket_window, group, kind", [
    ("five_hour", None, None, "five_hour"), ("seven_day", None, None, "weekly"),
    ("w300", None, None, "five_hour"), ("w10080", None, None, "weekly"), ("w1440", None, None, "daily"),
    ("w43200", None, None, "other"), ("spend_limit", None, None, "other"),
    ("gemini-weekly", "weekly", "Gemini Models", "weekly"), ("3p-5h", "5h", "Claude and GPT models", "five_hour"),
    ("gemini-argon", None, "Gemini Models", "model_specific"), ("openrouter-free-dia", None, None, "daily"),
])
def test_window_kind(window_id, bucket_window, group, kind):
    assert qn._window_kind(window_id, bucket_window, group) == kind


# ------------------------------------------------------------------ freshness

@pytest.mark.parametrize("age, expected", [
    (0, "fresh"), (900, "fresh"), (901, "aging"), (6 * 3600, "aging"), (6 * 3600 + 1, "stale"),
])
def test_freshness_thresholds(age, expected):
    records = qn.normalize(claude(observed=NOW - age, five_reset=NOW + 99999, week_reset=NOW + 999999), NOW)
    assert {r["freshness"] for r in records} == {expected}
    assert all(qn.capacity_confirmed(r) is (expected == "fresh") for r in records)


def test_renewed_window_no_longer_describes_the_current_window():
    five, week = qn.normalize(claude(five=97.0, five_reset=NOW - 1), NOW)
    assert five["freshness"] == "renewed" and five["used_percent"] == 97.0
    assert five["exhausted"] is False  # a past window says nothing about the current one
    assert not qn.capacity_confirmed(five)
    assert week["freshness"] == "fresh"


def test_stale_reading_is_never_confirmed_capacity():
    records = qn.normalize(claude(observed=NOW - 7 * 3600, five=5.0, five_reset=NOW + 9000), NOW)
    assert {r["freshness"] for r in records} == {"stale"}
    assert not any(qn.capacity_confirmed(r) for r in records)


def test_sample_time_in_the_future_is_unknown():
    records = qn.normalize(claude(observed=NOW + 3600), NOW)
    assert all(r["freshness"] == "unknown" and r["confidence"] == "none" for r in records)
    assert all("future" in r["error"] for r in records)


# ------------------------------------------------------------------ used / remaining

def test_remaining_is_always_100_minus_used_and_never_read_from_other_fields():
    reading = claude()
    reading["janelas"][0].update({"restante_pct": 90, "remaining_percent": 5, "remaining_fraction": 0.9})
    reading["janelas"][1] = {"id": "seven_day", "remaining_percent": 80, "reset_epoch": NOW + 500000}
    five, week = qn.normalize(reading, NOW)
    assert (five["used_percent"], five["remaining_percent"]) == (33.0, 67.0)
    assert (week["used_percent"], week["remaining_percent"]) == (None, None)
    assert week["confidence"] == "none" and "missing usado_pct" in week["error"]


@pytest.mark.parametrize("value", [130.0, -1.0, True, "33", float("nan")])
def test_invalid_used_percent_is_unknown(value):
    reading = claude()
    reading["janelas"][0]["usado_pct"] = value
    five = qn.normalize(reading, NOW)[0]
    assert five["used_percent"] is None and five["remaining_percent"] is None
    assert five["confidence"] == "none" and five["error"]
    assert not qn.capacity_confirmed(five)


def test_remaining_matches_used_for_every_record_in_a_mixed_directory(tmp_path):
    d = tmp_path / "cota"
    write(d, "leitura-claude-carvalima.json", claude())
    write(d, "leitura-codex-padrao.json", codex())
    write(d, "leitura-agy-padrao.json", agy_leitura())
    write(d, "agy-quota-cache-padrao.json", agy_cache())
    write(d, "leitura-opencode-padrao.json", opencode())
    records = qn.read_readings(d, NOW)
    assert len(records) == 2 + 2 + 3 + 1
    for r in records:
        assert r["used_percent"] is not None
        assert r["remaining_percent"] == pytest.approx(100.0 - r["used_percent"])


def test_absolute_limit_is_only_passed_through_when_present():
    reading = codex()
    reading["janelas"][0]["limite"] = 5000
    w300, w10080 = qn.normalize(reading, NOW)
    assert w300["quota_limit"] == 5000.0 and w10080["quota_limit"] is None


# ------------------------------------------------------------------ exhaustion

def test_marker_without_until_lasts_24_hours():
    marker = {"em": NOW - 3600, "ate": None, "texto": "rate_limit_reached_type=primary"}
    records = qn.normalize(codex(esgotada=marker), NOW)
    assert all(r["exhausted"] is True and r["exhausted_basis"] == "marker_without_until_24h" for r in records)
    assert records[0]["exhausted_until"] == iso(NOW - 3600 + 24 * 3600)
    old = qn.normalize(codex(esgotada={"em": NOW - 25 * 3600, "ate": None}), NOW)
    assert all(r["exhausted"] is False for r in old)


def test_expired_marker_and_malformed_marker():
    expired = qn.normalize(codex(esgotada={"em": NOW - 7200, "ate": NOW - 60}), NOW)
    assert all(r["exhausted"] is False and qn.capacity_confirmed(r) for r in expired)
    for bad in ({"ate": NOW + 600}, "esgotada", 1):
        records = qn.normalize(codex(esgotada=bad), NOW)
        assert all(r["exhausted"] is None and r["exhausted_basis"] == "malformed_marker" for r in records)
        assert not any(qn.capacity_confirmed(r) for r in records)


def test_reading_without_windows_still_reports_the_exhaustion_marker():
    reading = {"harness": "claude", "perfil": "max", "observado_em": NOW - 30, "conta": "abc",
               "janelas": [], "esgotada": {"em": NOW - 30, "ate": NOW + 3600, "texto": "hit your limit"}}
    (record,) = qn.normalize(reading, NOW)
    assert record["exhausted"] is True and record["exhausted_until"] == iso(NOW + 3600)
    assert record["used_percent"] is None and record["confidence"] == "none"
    assert "no windows" in record["error"] and "hit your limit" not in json.dumps(record)
    assert not qn.capacity_confirmed(record)


# ------------------------------------------------------------------ profiles and accounts

def test_same_account_profiles_share_and_older_reading_is_superseded(tmp_path):
    d = tmp_path / "cota"
    write(d, "leitura-claude-carvalima.json", claude("carvalima", conta="aaaa", observed=NOW - 300, five=40.0))
    write(d, "leitura-claude-max.json", claude("max", conta="aaaa", observed=NOW - 30, five=55.0))
    records = qn.read_readings(d, NOW)
    old = by_group(records, "claude", "carvalima")
    new = by_group(records, "claude", "max")
    assert old["five_hour"]["shares_quota_with"] == {"max": "shared"}
    assert new["five_hour"]["shares_quota_with"] == {"carvalima": "shared"}
    assert old["five_hour"]["superseded_by"] == "max" and new["five_hour"]["superseded_by"] is None
    assert old["five_hour"]["superseded_basis"] == "same_account"
    assert not qn.capacity_confirmed(old["five_hour"]) and qn.capacity_confirmed(new["five_hour"])


def test_different_accounts_are_independent_and_unknown_account_is_unknown(tmp_path):
    d = tmp_path / "cota"
    write(d, "leitura-claude-carvalima.json", claude("carvalima", conta="aaaa"))
    write(d, "leitura-claude-max.json", claude("max", conta="bbbb"))
    write(d, "leitura-claude-terceiro.json", claude("terceiro", conta=None))
    records = qn.read_readings(d, NOW)
    rel = {r["profile"]: r["shares_quota_with"] for r in records if r["quota_group"] == "five_hour"}
    assert rel["carvalima"] == {"max": "independent", "terceiro": "unknown"}
    assert rel["max"] == {"carvalima": "independent", "terceiro": "unknown"}
    assert rel["terceiro"] == {"carvalima": "unknown", "max": "unknown"}
    assert all(r["superseded_by"] is None for r in records)


def test_profiles_of_harnesses_without_account_are_unknown_never_independent(tmp_path):
    d = tmp_path / "cota"
    write(d, "leitura-agy-padrao.json", agy_leitura("padrao"))
    write(d, "leitura-agy-carvalima.json", agy_leitura("carvalima"))
    write(d, "leitura-codex-padrao.json", codex())
    records = qn.read_readings(d, NOW)
    agy = {r["profile"]: r["shares_quota_with"] for r in records if r["harness"] == "agy"}
    assert agy == {"padrao": {"carvalima": "unknown"}, "carvalima": {"padrao": "unknown"}}
    assert all(r["shares_quota_with"] == {} for r in records if r["harness"] == "codex")
    assert "independent" not in json.dumps([r["shares_quota_with"] for r in records])


# ------------------------------------------------------------------ invalid files and missing fields

def test_corrupt_and_non_object_files_become_unknown_records(tmp_path):
    d = tmp_path / "cota"
    write(d, "leitura-codex-padrao.json", "{not json")
    write(d, "leitura-claude-max.json", "[1, 2]")
    write(d, "leitura-opencode-padrao.json", "")
    write(d, "leitura-claude-carvalima.json", claude())
    records = qn.read_readings(d, NOW)
    bad = [r for r in records if r["error"]]
    assert {(r["harness"], r["profile"]) for r in bad} == {("codex", "padrao"), ("claude", "max"), ("opencode", "padrao")}
    for r in bad:
        assert r["freshness"] == "unknown" and r["confidence"] == "none" and r["used_percent"] is None
        assert not qn.capacity_confirmed(r)
    assert "invalid JSON" in by_group(bad, "codex")[None]["error"]
    # A profile whose file is unreadable is still a peer of unknown relation.
    good = by_group(records, "claude", "carvalima")["five_hour"]
    assert good["shares_quota_with"] == {"max": "unknown"} and qn.capacity_confirmed(good)


def test_corrupt_agy_cache_falls_back_to_the_shared_reading(tmp_path):
    d = tmp_path / "cota"
    write(d, "leitura-agy-padrao.json", agy_leitura())
    write(d, "agy-quota-cache-padrao.json", "{broken")
    records = qn.read_readings(d, NOW)
    errors = [r for r in records if r["error"]]
    assert len(errors) == 1 and errors[0]["files"] == ["agy-quota-cache-padrao.json"]
    assert {r["quota_group"] for r in records if not r["error"]} == {"gemini-5h", "gemini-weekly"}


def test_missing_directory_and_unrelated_files(tmp_path):
    assert qn.read_readings(tmp_path / "absent", NOW) == []
    d = tmp_path / "cota"
    write(d, "avisos.json", {"x": 1})
    write(d, ".tmp-abc.json", claude())
    write(d, "agy-conv-1.json", {"stop_continues": 0})
    write(d, "leitura-claude-carvalima.json.bak-20261113", claude())
    assert qn.read_readings(d, NOW) == []
    report = qn.status_report(tmp_path / "absent", NOW)
    assert report["records"] == [] and report["directory_error"].startswith("directory unreadable")


def test_missing_fields():
    no_time = claude()
    del no_time["observado_em"]
    assert all(r["freshness"] == "unknown" and r["confidence"] == "none" for r in qn.normalize(no_time, NOW))
    no_harness = claude()
    del no_harness["harness"]
    (record,) = qn.normalize(no_harness, NOW)
    assert record["error"] == "reading has no harness" and record["confidence"] == "none"
    no_reset = codex()
    del no_reset["janelas"][0]["reset_epoch"]
    w300 = qn.normalize(no_reset, NOW)[0]
    assert w300["reset_at"] is None and w300["freshness"] == "fresh" and qn.capacity_confirmed(w300)
    bad_reset = codex()
    bad_reset["janelas"][0]["reset_epoch"] = "soon"
    w300 = qn.normalize(bad_reset, NOW)[0]
    assert w300["reset_at"] is None and w300["confidence"] == "none" and "invalid reset_epoch" in w300["error"]
    assert not qn.capacity_confirmed(w300)
    no_id = codex()
    del no_id["janelas"][1]["id"]
    w = qn.normalize(no_id, NOW)[1]
    assert w["quota_group"] is None and w["confidence"] == "none" and "no id" in w["error"]
    assert qn.normalize("not a dict", NOW)[0]["confidence"] == "none"
    odd = codex()
    odd["janelas"].append("garbage")
    assert qn.normalize(odd, NOW)[-1]["error"] == "window is not a JSON object"


def test_file_name_that_contradicts_the_content_is_not_confirmed(tmp_path):
    d = tmp_path / "cota"
    write(d, "leitura-claude-max.json", claude("carvalima"))
    records = qn.read_readings(d, NOW)
    assert all(r["confidence"] == "none" and "file name says" in r["error"] for r in records)
    assert not any(qn.capacity_confirmed(r) for r in records)


# ------------------------------------------------------------------ projection

def test_projection_rising_history():
    proj = qn.project_reserve_eta(rising(), NOW, reserve_pct=10.0, prepare_cost_pct=5.0,
                                  window_id="five_hour", reset_epoch=NOW + 5400)
    assert proj["basis"] == "projected" and proj["target_used_pct"] == 85.0
    assert proj["slope_pct_per_min"] == pytest.approx(1.0)
    assert proj["points"] == 10 and proj["last_used_pct"] == 79.0
    assert proj["minutes_to_target"] == pytest.approx(6.0)
    assert proj["eta_at"] == iso(NOW + 360)


def test_projection_counts_from_now_not_from_the_last_point():
    history = rising(end=NOW - 120)
    proj = qn.project_reserve_eta(history, NOW, window_id="five_hour", reset_epoch=NOW + 5400)
    assert proj["eta_at"] == iso(NOW - 120 + 360) and proj["minutes_to_target"] == pytest.approx(4.0)


def test_projection_default_target_uses_the_proposed_prepare_cost():
    proj = qn.project_reserve_eta(rising(), NOW, window_id="five_hour", reset_epoch=NOW + 5400)
    assert proj["target_used_pct"] == 100.0 - qn.DEFAULT_RESERVE_PCT - qn.DEFAULT_PREPARE_COST_PCT
    assert proj["target_used_pct"] < 90.0  # preparation starts before the 90% warning


@pytest.mark.parametrize("values", [[70.0] * 10, [80.0 - i for i in range(10)]])
def test_projection_flat_or_decreasing(values):
    history = [[NOW - 60 * (9 - i), "five_hour", v, NOW + 5400] for i, v in enumerate(values)]
    proj = qn.project_reserve_eta(history, NOW, window_id="five_hour", reset_epoch=NOW + 5400)
    assert proj["basis"] == "flat_or_decreasing" and proj["eta_at"] is None and proj["minutes_to_target"] is None
    assert proj["slope_pct_per_min"] <= 0


@pytest.mark.parametrize("history", [
    [],
    [[NOW - 10, "five_hour", 50.0, NOW + 5400]],
    [[NOW - 40, "five_hour", 50.0, NOW + 5400], [NOW - 10, "five_hour", 52.0, NOW + 5400]],
])
def test_projection_too_few_points(history):
    proj = qn.project_reserve_eta(history, NOW, window_id="five_hour", reset_epoch=NOW + 5400)
    assert proj["basis"] in ("insufficient_points", "no_history") and proj["eta_at"] is None
    assert proj["minutes_to_target"] is None


def test_projection_renewed_window():
    proj = qn.project_reserve_eta(rising(reset=NOW - 5), NOW, window_id="five_hour")
    assert proj["basis"] == "renewed" and proj["eta_at"] is None


def test_projection_uses_only_the_same_window_and_reset():
    old_window = [[NOW - 60 * (9 - i), "five_hour", 90.0 + i, NOW - 4000] for i in range(10)]
    other_id = rising(window="seven_day", start=10.0, per_min=5.0, reset=NOW + 500000)
    flat_now = [[NOW - 60 * (9 - i), "five_hour", 20.0, NOW + 5400] for i in range(10)]
    proj = qn.project_reserve_eta(old_window + other_id + flat_now, NOW, window_id="five_hour",
                                  reset_epoch=NOW + 5400)
    assert proj["basis"] == "flat_or_decreasing" and proj["points"] == 10


def test_projection_ignores_points_outside_the_window_and_in_the_future():
    steep_old = [[NOW - 1800 + 60 * i, "five_hour", 10.0 + 4 * i, NOW + 5400] for i in range(10)]
    flat_recent = [[NOW - 60 * (9 - i), "five_hour", 60.0, NOW + 5400] for i in range(10)]
    future = [[NOW + 600, "five_hour", 99.0, NOW + 5400]]
    proj = qn.project_reserve_eta(steep_old + flat_recent + future, NOW, window_id="five_hour",
                                  reset_epoch=NOW + 5400)
    assert proj["basis"] == "flat_or_decreasing" and proj["points"] == 10


def test_projection_at_or_above_target_and_reset_before_target():
    above = qn.project_reserve_eta(rising(start=80.0), NOW, window_id="five_hour", reset_epoch=NOW + 5400)
    assert above["basis"] == "at_or_above_target" and above["minutes_to_target"] == 0.0
    slow = qn.project_reserve_eta(rising(start=70.0, per_min=0.1, reset=NOW + 3600), NOW,
                                  window_id="five_hour", reset_epoch=NOW + 3600)
    assert slow["basis"] == "reset_before_target" and slow["eta_at"] is None
    assert slow["slope_pct_per_min"] == pytest.approx(0.1)


def test_projection_picks_latest_window_and_reset_when_not_given_and_is_deterministic():
    history = rising()
    snapshot = json.dumps(history)
    first = qn.project_reserve_eta(history, NOW)
    assert first == qn.project_reserve_eta(history, NOW)
    assert json.dumps(history) == snapshot
    assert first["window_id"] == "five_hour" and first["basis"] == "projected"


def test_projection_invalid_target():
    assert qn.project_reserve_eta(rising(), NOW, reserve_pct=60, prepare_cost_pct=50)["basis"] == "invalid_target"


# ------------------------------------------------------------------ should_prepare_pause

def fresh_five(used, history=None):
    reading = claude(five=used, historico=history)
    return qn.normalize(reading, NOW)[0], history or []


def test_prepare_when_used_reaches_target_before_90():
    record, history = fresh_five(86.0)
    advice = qn.should_prepare_pause(record, history, NOW)
    assert advice["prepare"] is True and advice["rule"] == "at_or_above_target"
    assert advice["target_used_pct"] == 85.0


def test_prepare_when_eta_is_within_lead():
    record, history = fresh_five(79.0, rising())
    advice = qn.should_prepare_pause(record, history, NOW)
    assert advice["prepare"] is True and advice["rule"] == "eta_within_lead"
    assert advice["projection"]["minutes_to_target"] == pytest.approx(6.0)


def test_no_preparation_when_far_from_target():
    record, history = fresh_five(30.0, rising(start=21.0, per_min=1.0))
    advice = qn.should_prepare_pause(record, history, NOW)
    assert advice["prepare"] is False and advice["rule"] == "below_target"
    assert "projected" in advice["reason"]


def test_unconfirmed_reading_prepares_only_for_costly_work_and_says_unknown():
    stale = qn.normalize(claude(observed=NOW - 7 * 3600, five=20.0, five_reset=NOW + 9000), NOW)[0]
    costly = qn.should_prepare_pause(stale, [], NOW, costly_work=True)
    cheap = qn.should_prepare_pause(stale, [], NOW, costly_work=False)
    assert costly["prepare"] is True and costly["reason"].startswith("unknown")
    assert cheap["prepare"] is False and cheap["reason"].startswith("unknown")
    assert "stale" in costly["reason"]


@pytest.mark.parametrize("record", [
    {},
    qn.error_record("unreadable or invalid JSON (JSONDecodeError)", "codex", "padrao"),
    qn.normalize(opencode(), NOW)[0],
])
def test_unknown_data_is_never_answered_silently(record):
    advice = qn.should_prepare_pause(record, [], NOW)
    assert advice["reason"].startswith("unknown") and advice["prepare"] is True


def test_exhausted_and_renewed_records():
    exhausted = qn.normalize(codex(esgotada={"em": NOW - 60, "ate": NOW + 600}), NOW)[0]
    assert qn.should_prepare_pause(exhausted, [], NOW)["rule"] == "exhausted"
    renewed = qn.normalize(claude(five=97.0, five_reset=NOW - 1), NOW)[0]
    advice = qn.should_prepare_pause(renewed, [], NOW, costly_work=False)
    assert advice["prepare"] is False and advice["reason"].startswith("unknown")


def test_old_reading_above_target_still_prepares():
    aging = qn.normalize(claude(observed=NOW - 3600, five=92.0), NOW)[0]
    advice = qn.should_prepare_pause(aging, [], NOW, costly_work=False)
    assert advice["prepare"] is True and "aging" in advice["reason"]


# ------------------------------------------------------------------ CLI

def snapshot(root: Path) -> dict:
    out = {}
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).as_posix()
        if path.is_dir():
            out[rel] = "dir"
        else:
            st = path.stat()
            out[rel] = (st.st_size, st.st_mtime_ns, hashlib.sha256(path.read_bytes()).hexdigest())
    return out


def live_fixtures(d: Path) -> float:
    now = time.time()
    hist = [[now - 60 * (9 - i), "five_hour", 75.0 + i, now + 5400] for i in range(10)]
    write(d, "leitura-claude-carvalima.json", claude(observed=now - 30, five=84.0, five_reset=now + 5400,
                                                     week_reset=now + 500000, historico=hist))
    write(d, "leitura-codex-padrao.json", "{corrupt")
    agy = agy_leitura(observed=now - 30)
    write(d, "leitura-agy-padrao.json", agy)
    cache = agy_cache(observed=now - 30)
    for bucket in cache["buckets"].values():
        if bucket["reset_time"]:
            bucket["reset_time"] = iso(now + 100000)
    write(d, "agy-quota-cache-padrao.json", cache)
    return now


def test_cli_quota_status_json_reports_records_capacity_and_projection(tmp_path, monkeypatch, capsys):
    d = tmp_path / "cota"
    live_fixtures(d)
    root = tmp_path / "coordinator-root"
    monkeypatch.setattr(sys, "argv", ["ai-coordinator", "--root", str(root), "quota", "status",
                                      "--dir", str(d), "--json"])
    assert cli.main() == 0
    report = json.loads(capsys.readouterr().out)
    assert report["advisory_only"] is True and report["directory"] == str(d)
    assert report["prepare_cost_pct"] == qn.DEFAULT_PREPARE_COST_PCT
    assert report["prepare_cost_pct_status"] == "proposal, not measured"
    rows = {(r["harness"], r["quota_group"]): r for r in report["records"]}
    five = rows[("claude", "five_hour")]
    assert five["capacity_confirmed"] is True and five["remaining_percent"] == 16.0
    assert five["projection"]["basis"] == "projected" and five["projection"]["points"] == 10
    assert five["prepare"]["prepare"] is True  # 84% rising 1%/min reaches 85% within the lead
    bad = rows[("codex", None)]
    assert bad["capacity_confirmed"] is False and bad["freshness"] == "unknown" and bad["error"]
    assert rows[("agy", "Claude and GPT models/3p-weekly")]["exhausted"] is True
    assert rows[("agy", "Gemini Models/gemini-weekly")]["capacity_confirmed"] is True
    assert not root.exists()


def test_cli_quota_status_writes_nothing(tmp_path, monkeypatch, capsys, _decoy_state_dir):
    d = tmp_path / "cota"
    live_fixtures(d)
    before = snapshot(tmp_path)
    for extra in (["--json"], []):
        monkeypatch.setattr(sys, "argv", ["ai-coordinator", "--root", str(tmp_path / "root"), "quota", "status",
                                          "--dir", str(d), *extra])
        assert cli.main() == 0
    text = capsys.readouterr().out
    assert snapshot(tmp_path) == before
    assert list(_decoy_state_dir.iterdir()) == []
    assert "advisory only" in text and "capacity confirmed" in text and "capacity NOT confirmed" in text


def test_default_readings_dir(monkeypatch, tmp_path):
    monkeypatch.setenv("AVISO_COTA_DIR", str(tmp_path / "override"))
    assert qn.default_readings_dir() == str(tmp_path / "override")
    monkeypatch.delenv("AVISO_COTA_DIR")
    profile_home = tmp_path / "home" / ".env-carvalima"
    monkeypatch.setenv("USERPROFILE", str(profile_home))
    monkeypatch.setenv("HOME", str(profile_home))
    expected = tmp_path / "home" / ".local" / "share" / "ai-coordinator-runtime" / "state" / "cota"
    assert Path(qn.default_readings_dir()) == expected
    plain_home = tmp_path / "home"
    monkeypatch.setenv("USERPROFILE", str(plain_home))
    monkeypatch.setenv("HOME", str(plain_home))
    assert Path(qn.default_readings_dir()) == expected


def test_quota_module_stays_out_of_admission_routing_workers_and_launch():
    importers = sorted(p.name for p in SRC.rglob("*.py")
                       if p.name not in ("quota_normalize.py", "cli.py") and "quota_normalize" in p.read_text(encoding="utf-8"))
    assert importers == []
    source = (SRC / "quota_normalize.py").read_text(encoding="utf-8")
    for forbidden in ("open(", "write_text", "write_bytes", "subprocess", "urllib", "socket", "sqlite3"):
        if forbidden == "open(":
            assert source.count("open(") == source.count(".open(encoding=\"utf-8\")")
        else:
            assert forbidden not in source


# ------------------------------------------------------------------ review follow-up: pool exhaustion

def test_window_at_100_exhausts_the_other_windows_of_its_pool():
    five, week = qn.normalize(claude(five=20.0, week=100.0), NOW)
    assert week["exhausted"] is True and week["exhausted_basis"] == "used_100"
    assert five["exhausted"] is True and five["exhausted_basis"] == "sibling_exhausted"
    assert five["exhausted_by"] == "seven_day" and five["exhausted_until"] == iso(NOW + 500000)
    assert five["used_percent"] == 20.0 and not qn.capacity_confirmed(five)
    advice = qn.should_prepare_pause(five, [], NOW, costly_work=False)
    assert advice["prepare"] is True and advice["rule"] == "exhausted" and "seven_day" in advice["reason"]
    w300, w10080 = qn.normalize(codex(w300=12.0, w10080=100.0), NOW)
    assert w300["exhausted_basis"] == "sibling_exhausted" and w300["exhausted_by"] == "w10080"
    assert not qn.capacity_confirmed(w300)


def test_renewed_window_at_100_does_not_spread():
    five, week = qn.normalize(claude(five=20.0, week=100.0, week_reset=NOW - 1), NOW)
    assert week["freshness"] == "renewed" and week["exhausted"] is False
    assert five["exhausted"] is False and qn.capacity_confirmed(five)


def test_claude_spend_limit_is_a_separate_pool():
    reading = claude(five=30.0)
    reading["janelas"].append({"id": "spend_limit", "rotulo": "limite de gasto", "usado_pct": 100.0,
                               "reset_epoch": NOW + 900000})
    five, week, spend = qn.normalize(reading, NOW)
    assert spend["exhausted"] is True and spend["exhausted_basis"] == "used_100"
    assert five["exhausted"] is False and week["exhausted"] is False and qn.capacity_confirmed(five)
    reading = claude(five=100.0)
    reading["janelas"].append({"id": "spend_limit", "usado_pct": 40.0, "reset_epoch": NOW + 900000})
    five, week, spend = qn.normalize(reading, NOW)
    assert week["exhausted_basis"] == "sibling_exhausted" and spend["exhausted"] is False


def test_agy_bucket_at_100_exhausts_only_its_model_group(tmp_path):
    d = tmp_path / "cota"
    cache = agy_cache()
    cache["buckets"]["3p-5h"].update({"disabled": False, "remaining_fraction": 0.9, "reset_time": iso(NOW + 9000)})
    write(d, "agy-quota-cache-padrao.json", cache)
    records = by_group(qn.read_readings(d, NOW))
    sibling = records["Claude and GPT models/3p-5h"]
    assert sibling["used_percent"] == 10.0 and sibling["exhausted"] is True
    assert sibling["exhausted_basis"] == "sibling_exhausted"
    assert sibling["exhausted_by"] == "Claude and GPT models/3p-weekly"
    assert sibling["exhausted_until"] == iso(NOW + 130000) and not qn.capacity_confirmed(sibling)
    gemini = records["Gemini Models/gemini-weekly"]
    assert gemini["exhausted"] is False and qn.capacity_confirmed(gemini)


# ------------------------------------------------------------------ review follow-up: status-line age

def flat_history(observed, minutes, five=46.0, week=23.0, five_reset=NOW + 9000, week_reset=NOW + 200000):
    out = []
    for k in range(minutes - 1, -1, -1):  # one tick per minute, oldest first, as anexar_historico writes
        out.append([observed - 60 * k, "five_hour", five, five_reset])
        out.append([observed - 60 * k, "seven_day", week, week_reset])
    return out


def test_status_line_render_time_does_not_date_unchanged_numbers():
    hist = flat_history(NOW - 20, 30)
    five, week = qn.normalize(claude(observed=NOW - 20, five=46.0, week=23.0, five_reset=NOW + 9000,
                                     week_reset=NOW + 200000, historico=hist), NOW)
    assert five["age_seconds"] == 20.0 and five["freshness_basis"] == "last_value_change"
    assert five["values_since"] == iso(NOW - 20 - 29 * 60)
    assert five["freshness"] == "aging" and week["freshness"] == "aging"
    assert not qn.capacity_confirmed(five)
    advice = qn.should_prepare_pause(five, hist, NOW)
    assert advice["prepare"] is True and advice["rule"] == "unknown_costly" and "freshness aging" in advice["reason"]


def test_a_change_in_any_window_dates_the_whole_reading():
    hist = flat_history(NOW - 20, 30)
    for point in hist[-6:]:  # the last three ticks
        if point[1] == "seven_day":
            point[2] = 24.0
    five, week = qn.normalize(claude(observed=NOW - 20, five=46.0, week=24.0, five_reset=NOW + 9000,
                                     week_reset=NOW + 200000, historico=hist), NOW)
    assert five["values_since"] == iso(NOW - 20 - 2 * 60)
    assert five["freshness"] == "fresh" and qn.capacity_confirmed(five) and qn.capacity_confirmed(week)


def test_status_line_reading_without_history_has_unverified_age():
    records = qn.normalize(claude(historico=[]), NOW)
    assert all(r["freshness_basis"] == "render_time" and r["values_since"] is None for r in records)
    assert all(r["freshness"] == "fresh" and r["confidence"] == "low" for r in records)
    assert not any(qn.capacity_confirmed(r) for r in records)
    reason = qn.should_prepare_pause(records[0], [], NOW)["reason"]
    assert reason.startswith("unknown") and "age of the numbers unknown" in reason
    assert {r["freshness_basis"] for r in qn.normalize(codex(), NOW)} == {"sample_time"}


def test_agy_status_line_cache_is_dated_by_its_history(tmp_path):
    d = tmp_path / "cota"
    cache = agy_cache(observed=NOW - 10)
    cache["source"] = "statusline"
    write(d, "agy-quota-cache-padrao.json", cache)
    assert {r["freshness_basis"] for r in qn.read_readings(d, NOW)} == {"render_time"}
    cache["historico"] = [[NOW - 10 - 60 * k, "gemini-5h", 75.0, NOW + 3000] for k in range(29, -1, -1)]
    write(d, "agy-quota-cache-padrao.json", cache)
    five = by_group(qn.read_readings(d, NOW))["Gemini Models/gemini-5h"]
    assert five["freshness_basis"] == "last_value_change" and five["freshness"] == "aging"
    assert five["confidence"] == "medium" and not qn.capacity_confirmed(five)


# ------------------------------------------------------------------ review follow-up: projection anchor

def test_fresh_reading_twelve_minutes_old_keeps_its_pace():
    hist = rising(start=71.0, end=NOW - 720)  # 71..80 %, NOW-1260..NOW-720
    record = qn.normalize(claude(observed=NOW - 720, five=80.0, historico=hist), NOW)[0]
    assert record["freshness"] == "fresh" and qn.capacity_confirmed(record)
    advice = qn.should_prepare_pause(record, qn._history(hist), NOW)
    projection = advice["projection"]
    assert projection["basis"] == "projected" and projection["points"] == 10
    assert projection["minutes_to_target"] == 0.0  # at 1 %/min it crossed 85 % about 7 min ago
    assert datetime.fromisoformat(projection["eta_at"]).timestamp() < NOW
    assert advice["prepare"] is True and advice["rule"] == "eta_within_lead"


def test_projection_from_history_older_than_the_fresh_limit_is_stale():
    hist = [[NOW - 3000, "five_hour", 10.0, NOW + 5400], [NOW - 2400, "five_hour", 50.0, NOW + 5400]]
    proj = qn.project_reserve_eta(hist, NOW, window_id="five_hour", reset_epoch=NOW + 5400)
    assert proj["basis"] == "stale_history" and proj["eta_at"] is None and proj["minutes_to_target"] is None
    above = [[NOW - 3000, "five_hour", 80.0, NOW + 5400], [NOW - 2400, "five_hour", 90.0, NOW + 5400]]
    proj = qn.project_reserve_eta(above, NOW, window_id="five_hour", reset_epoch=NOW + 5400)
    assert proj["basis"] == "at_or_above_target" and proj["minutes_to_target"] == 0.0


def test_confirmed_capacity_without_a_pace_says_the_pace_is_unknown():
    record, history = fresh_five(80.0)
    advice = qn.should_prepare_pause(record, history, NOW)
    assert advice["prepare"] is False and advice["rule"] == "below_target"
    assert "pace unknown (projection no_history)" in advice["reason"]


# ------------------------------------------------------------------ review follow-up: unknown accounts

def test_profiles_without_account_that_reset_together_supersede_the_older_sample(tmp_path):
    d = tmp_path / "cota"
    old, new = agy_cache(observed=NOW - 600), agy_cache(observed=NOW - 30)
    old["buckets"]["gemini-5h"]["remaining_fraction"] = 0.80
    new["buckets"]["gemini-5h"]["remaining_fraction"] = 0.20
    write(d, "agy-quota-cache-padrao.json", old)
    write(d, "agy-quota-cache-carvalima.json", new)
    records = qn.read_readings(d, NOW)
    g5 = "Gemini Models/gemini-5h"
    padrao, carvalima = by_group(records, "agy", "padrao")[g5], by_group(records, "agy", "carvalima")[g5]
    assert padrao["superseded_by"] == "carvalima" and padrao["superseded_basis"] == "same_reset_unknown_account"
    assert padrao["shares_quota_with"] == {"carvalima": "unknown"}  # evidence, not proof
    assert not qn.capacity_confirmed(padrao)
    assert carvalima["superseded_by"] is None and qn.capacity_confirmed(carvalima)
    reason = qn.should_prepare_pause(padrao, [], NOW)["reason"]
    assert reason.startswith("unknown") and "superseded by profile carvalima (same reset, account unknown)" in reason


def test_profiles_without_account_and_different_resets_stay_apart(tmp_path):
    d = tmp_path / "cota"
    old, new = agy_cache(observed=NOW - 600), agy_cache(observed=NOW - 30)
    for bucket in new["buckets"].values():
        if bucket["reset_time"]:
            bucket["reset_time"] = iso(datetime.fromisoformat(bucket["reset_time"]).timestamp() + 600)
    write(d, "agy-quota-cache-padrao.json", old)
    write(d, "agy-quota-cache-carvalima.json", new)
    assert all(r["superseded_by"] is None for r in qn.read_readings(d, NOW))


def test_codex_profiles_with_the_same_reset_supersede_the_older_sample(tmp_path):
    d = tmp_path / "cota"
    write(d, "leitura-codex-padrao.json", codex("padrao", observed=NOW - 300))
    write(d, "leitura-codex-max.json", codex("max", observed=NOW - 60))
    records = qn.read_readings(d, NOW)
    assert {r["superseded_by"] for r in records if r["profile"] == "padrao"} == {"max"}
    assert all(r["superseded_by"] is None and qn.capacity_confirmed(r) for r in records if r["profile"] == "max")


# ------------------------------------------------------------------ review follow-up: robustness

def test_unreadable_record_reason_does_not_invent_a_malformed_marker():
    record = qn.error_record("unreadable or invalid JSON (JSONDecodeError)", "codex", "padrao")
    reason = qn.should_prepare_pause(record, [], NOW)["reason"]
    assert "marker malformed" not in reason and "exhaustion unknown" in reason
    malformed = qn.normalize(codex(esgotada={"ate": NOW + 600}), NOW)[0]
    assert "exhaustion marker malformed" in qn.should_prepare_pause(malformed, [], NOW)["reason"]


def test_reading_file_cannot_pose_as_loader_metadata(tmp_path):
    d = tmp_path / "cota"
    forged = claude()
    forged["_invalid"] = True
    write(d, "leitura-claude-carvalima.json", forged)
    injected = codex()
    injected.update({"_error": "INJECTED TEXT", "_files": ["elsewhere.json"]})
    write(d, "leitura-codex-padrao.json", injected)
    records = qn.read_readings(d, NOW)
    assert len(qn.status_report(d, NOW)["records"]) == len(records) == 4
    assert all(r["error"] is None for r in records) and "INJECTED" not in json.dumps(records)
    assert {tuple(r["files"]) for r in records if r["harness"] == "codex"} == {("leitura-codex-padrao.json",)}


@pytest.mark.parametrize("field", ["usado_pct", "observado_em", "reset_epoch", "historico", "esgotada"])
def test_integers_too_large_for_a_float_are_unknown_not_a_crash(tmp_path, field):
    huge = 10 ** 400
    reading = codex()
    if field == "usado_pct":
        reading["janelas"][0]["usado_pct"] = huge
    elif field == "observado_em":
        reading["observado_em"] = huge
    elif field == "reset_epoch":
        reading["janelas"][0]["reset_epoch"] = huge
    elif field == "historico":
        reading["historico"] = [[huge, "w300", 10.0, huge], [NOW - 60, "w300", huge, NOW + 7000]]
    else:
        reading["esgotada"] = {"em": huge, "ate": huge}
    d = tmp_path / "cota"
    write(d, "leitura-codex-padrao.json", reading)
    rows = qn.status_report(d, NOW)["records"]
    assert len(rows) == 2
    w300 = rows[0]
    expected_error = {"usado_pct": "invalid usado_pct", "observado_em": "observado_em",
                      "reset_epoch": "invalid reset_epoch"}.get(field)
    if expected_error:
        assert expected_error in w300["error"] and not w300["capacity_confirmed"]
    elif field == "esgotada":
        assert w300["exhausted_basis"] == "malformed_marker" and not w300["capacity_confirmed"]
    else:
        assert w300["projection"]["basis"] == "no_history" and w300["capacity_confirmed"]


# ------------------------------------------------------------------ test gaps: per-window advice, costly unknowns

def test_interleaved_two_window_history_keeps_each_projection_on_its_own_window(tmp_path):
    d = tmp_path / "cota"
    hist = []
    for i in range(10):  # anexar_historico writes every window of a tick at the same time, five_hour first
        when = NOW - 30 - 60 * (9 - i)
        hist.append([when, "five_hour", 75.0 + i, NOW + 5400])
        hist.append([when, "seven_day", 21.0, NOW + 500000])
    write(d, "leitura-claude-carvalima.json", claude(observed=NOW - 30, five=84.0, week=21.0, historico=hist))
    rows = {r["quota_group"]: r for r in qn.status_report(d, NOW)["records"]}
    five, week = rows["five_hour"], rows["seven_day"]
    assert five["projection"]["window_id"] == "five_hour" and five["projection"]["basis"] == "projected"
    assert five["prepare"]["rule"] == "eta_within_lead" and five["prepare"]["prepare"] is True
    assert week["projection"]["window_id"] == "seven_day" and week["projection"]["basis"] == "flat_or_decreasing"
    assert week["prepare"]["rule"] == "below_target" and week["prepare"]["prepare"] is False


def test_renewed_window_prepares_for_costly_work_and_says_unknown():
    renewed = qn.normalize(claude(five=97.0, five_reset=NOW - 1), NOW)[0]
    advice = qn.should_prepare_pause(renewed, [], NOW, costly_work=True)
    assert advice["prepare"] is True and advice["rule"] == "unknown_renewed"
    assert advice["reason"].startswith("unknown")


def test_unknown_rows_prepare_by_default_in_the_report_and_the_cli(tmp_path, monkeypatch, capsys):
    d = tmp_path / "cota"
    live_fixtures(d)
    default = {(r["harness"], r["quota_group"]): r for r in qn.status_report(d)["records"]}
    assert default[("codex", None)]["prepare"]["rule"] == "unknown_costly"
    monkeypatch.setattr(sys, "argv", ["ai-coordinator", "--root", str(tmp_path / "root"), "quota", "status",
                                      "--dir", str(d), "--json"])
    assert cli.main() == 0
    rows = {(r["harness"], r["quota_group"]): r for r in json.loads(capsys.readouterr().out)["records"]}
    bad = rows[("codex", None)]
    assert bad["prepare"]["prepare"] is True and bad["prepare"]["rule"] == "unknown_costly"


def test_renewed_window_at_100_is_not_exhausted():
    five, week = qn.normalize(claude(five=100.0, five_reset=NOW - 1), NOW)
    assert five["freshness"] == "renewed" and five["exhausted"] is False and five["exhausted_until"] is None
    assert week["exhausted"] is False
    advice = qn.should_prepare_pause(five, [], NOW, costly_work=False)
    assert advice["prepare"] is False and advice["rule"] == "unknown_renewed"
