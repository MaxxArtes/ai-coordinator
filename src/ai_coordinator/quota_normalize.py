"""Consultative normalization of the aviso-cota quota readings.

The installed aviso-cota adapters (statusline_cota.py and hook_aviso_cota.py for Claude Code,
codex_aviso_cota.py for Codex, quota_guard.py for AGY, quota-guard.ts for OpenCode) each write one
reading per harness and profile, ``leitura-<harness>-<profile>.json``, in the schema documented by
aviso_cota_comum.py. The shared AGY reading keeps only the best model group, so for AGY this module
also reads that adapter's own cache, ``agy-quota-cache-<profile>.json`` in the same directory, which
lists every bucket with its group.

Read only. Nothing here writes a file, calls a model or the network, or reads credentials. No
admission, routing, worker or launch code imports this module. Every result is advice.

One record per window. Field rules:

* ``used_percent``: the adapter's ``usado_pct`` when it is a number in 0..100, else None. AGY reports
  ``remaining_fraction``. Its adapter stores ``usado_pct = round(100 * (1 - rf), 1)``, and the cache
  path here applies the same conversion.
* ``remaining_percent``: ``100 - used_percent``, or None when used_percent is None. It never comes
  from any other field, so a reading cannot swap remaining and used.
* ``quota_limit``: None unless the window carries an absolute ``limite``/``quota_limit`` number. No
  current adapter reports one.
* ``quota_group``: the window id, prefixed with the provider group when the adapter gives one
  (``"Gemini Models/gemini-weekly"``).
* ``window_kind``: five_hour | weekly | daily | model_specific | other. It comes from the window id or
  the AGY bucket window. model_specific means a model-group window whose length is not known.
* ``freshness``: renewed when reset_at is not in the future (the numbers describe a window that has
  already ended). Otherwise fresh (age <= 15 min), aging (<= 6 h) or stale (older). It is unknown when
  the sample time is missing, invalid or in the future. 15 min and 6 h are the adapters' own
  AVISO_COTA_VELHO_MIN and AVISO_COTA_IDADE_MAX_H defaults. For status-line sources the sample time is
  the last render, so the age is taken from the last change of the numbers (see RENDER_TIME_SOURCES
  and ``freshness_basis``).
* ``confidence``: see SOURCE_CONFIDENCE.
* ``exhausted``: True while an ``esgotada`` marker is valid (until its ``ate``; without one, 24 h
  after ``em``, as in aviso_cota_comum.esgotada_valida), or when used_percent is 100 in a live window.
  A live window at 100% also exhausts the other windows of its pool (same reading and model group),
  with basis ``sibling_exhausted`` and ``exhausted_by`` naming that window: one exhausted window blocks
  every request of the pool, as aviso_cota_comum.avaliar judges a reading by its worst live window.
  None for a malformed marker or an unreadable reading. The marker text is not copied, because it may
  hold the last assistant message.
* ``shares_quota_with``: ``{other profile of the same harness: "shared" | "independent" |
  "unknown"}``. shared means the same account hash. independent means both hashes are known and
  differ. Anything else is unknown, never independent.
* ``superseded_by``: another profile has a newer sample of the same quota group, so the older record
  may describe a quota that has moved on. ``superseded_basis`` is ``same_account`` when both account
  hashes match (aviso_cota_comum.sucessores uses the same rule), or ``same_reset_unknown_account``
  when neither profile records an account and the window resets at the same time (within
  RESET_MATCH_S), which is evidence of one shared quota. Two independent accounts that started a
  window in the same two minutes also match; that only withholds confirmation, it never grants it.

Model names never define a quota. Records follow the windows and groups the adapter reports. Two
models share a record unless the adapter reports separate buckets for them. An exhaustion marker that
names one model applies to every window of its reading.
"""
from __future__ import annotations

from datetime import datetime, timezone
from math import isfinite
import json
import os
from pathlib import Path
import re
import time
from typing import Any, Iterable

FRESH_MAX_S = 15 * 60            # aviso_cota_comum AVISO_COTA_VELHO_MIN default
AGING_MAX_S = 6 * 3600           # aviso_cota_comum AVISO_COTA_IDADE_MAX_H default
FUTURE_TOLERANCE_S = 120         # clock skew allowed between the adapter and this reader
EXHAUSTED_DEFAULT_S = 24 * 3600  # esgotada_valida: a marker without "ate" lasts 24 h
RESET_MATCH_S = 120              # history points of the same window (aviso_cota_comum._ritmo)
MAX_FILE_BYTES = 4 * 1024 * 1024
MAX_HISTORY_POINTS = 1000

DEFAULT_RESERVE_PCT = 10.0
# PROPOSAL, not a measured value: the share of a window, in percentage points, that a coordinator
# needs after it decides to stop. That covers finishing the atomic operation in flight, writing the
# checkpoint, recording evidence, opening the handoff and shutting down safely. With the 10% reserve
# the default target is 85% used, so preparation starts before the 90% warning. Measure the real cost
# per harness before relying on it.
DEFAULT_PREPARE_COST_PCT = 5.0
# PROPOSAL: start preparing when the projection reaches the target within this many minutes. It
# matches the aviso-cota early warning (AVISO_COTA_MINUTOS default, 10 min).
PREPARE_LEAD_MINUTES = 10.0
PROJECTION_WINDOW_MINUTES = 10
MIN_PROJECTION_SPAN_S = 60       # aviso_cota_comum._ritmo needs at least 60 s between points
# Projection bases that measure no pace. Advice below the target then says the pace is unknown.
UNKNOWN_PACE_BASES = frozenset({"no_history", "insufficient_points", "stale_history"})

# Confidence by (harness, adapter "fonte"), from the installed adapters:
#   high    AGY "usage": quota_guard runs `agy -p /usage`, an active query the server answers.
#   medium  Claude "statusline": rate_limits relayed by the Claude Code status line. These are the
#           last server numbers one session saw; statusline_cota consolidates sessions.
#           Codex "rollout token_count": rate_limits copied from the session rollout files.
#           AGY "statusline": the quota field of the AGY status line (passive).
#   low     AGY "erro-429" (cache created by an error, without bucket numbers), every OpenCode
#           reading (quota-guard.ts counts OpenRouter :free requests locally; the reading has no
#           fonte), and any other or missing fonte.
# Two more rules apply in _confidence. A Claude reading without "conta" is low: statusline_cota and
# hook_aviso_cota only discard numbers left by another login when the account is known. A record
# that cannot be used (no sample time, sample time in the future, invalid or missing used percent,
# invalid file) is "none". The Codex and AGY adapters never record an account (each profile is its
# own login), so a missing account there keeps the source confidence and only makes profile
# relations unknown.
SOURCE_CONFIDENCE = {
    ("agy", "usage"): "high",
    ("agy", "statusline"): "medium",
    ("claude", "statusline"): "medium",
    ("codex", "rollout token_count"): "medium",
    ("agy", "erro-429"): "low",
}
ACCOUNT_TRACKING_HARNESSES = frozenset({"claude"})

# Sources whose sample time is the last status-line render, not the age of the numbers. statusline_cota
# rewrites observado_em on every refresh that does not lower the numbers (consolidar accepts a tie), so
# an idle session keeps a one-minute-old observado_em on numbers that may be hours old. quota_guard's
# statusline mode sets observed_at on every render too. For these, freshness comes from the last time
# the numbers changed in historico (freshness_basis "last_value_change"; a change in any window of the
# reading proves the client heard from the server then). When historico holds none of the current
# numbers their age is unknown: freshness keeps the render time (freshness_basis "render_time") and the
# confidence drops to low. historico keeps 30 min, so an unchanged run that fills it reads as aging.
RENDER_TIME_SOURCES = frozenset({("claude", "statusline"), ("agy", "statusline")})

# Windows that are a separate pool rather than a request limit of the plan. Claude's spend_limit is the
# extra-usage spending cap: reaching it ends extra usage, not plan usage, and an exhausted plan window
# may still be covered by extra usage. Exhaustion therefore never spreads to or from it.
SEPARATE_POOL_WINDOWS = frozenset({("claude", "spend_limit")})

# Keys the directory loader adds to a reading. They are removed from file content first, so a file
# cannot pose as invalid or inject an error text.
_LOADER_KEYS = ("_invalid", "_error", "_files")

_KIND_BY_ID = {"five_hour": "five_hour", "seven_day": "weekly", "w300": "five_hour",
               "w10080": "weekly", "w1440": "daily"}
_KIND_BY_BUCKET_WINDOW = {"5h": "five_hour", "weekly": "weekly", "daily": "daily", "day": "daily"}
_SAFE = re.compile(r"[^A-Za-z0-9_.-]")


# ------------------------------------------------------------------ small parsers

def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        value = float(value)
    except (OverflowError, ValueError):
        return None  # an integer too large for a float is out of range: unknown
    return value if isfinite(value) else None


def _epoch(value: Any) -> float | None:
    """Epoch seconds from a number or an ISO 8601 string (naive means UTC); None if invalid."""
    number = _number(value)
    if number is None and isinstance(value, str) and value.strip():
        text = value.strip()
        try:
            number = float(text)
        except ValueError:
            try:
                parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
            except ValueError:
                return None
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            number = parsed.timestamp()
        if not isfinite(number):
            return None
    if number is None or number <= 0:
        return None
    return number


def _now_epoch(now: Any) -> float:
    if isinstance(now, datetime):
        return (now if now.tzinfo else now.replace(tzinfo=timezone.utc)).timestamp()
    value = _epoch(now)
    if value is None:
        raise ValueError("now must be an epoch number or a datetime")
    return value


def _iso(epoch: float | None) -> str | None:
    if epoch is None:
        return None
    try:
        return datetime.fromtimestamp(epoch, timezone.utc).isoformat(timespec="seconds")
    except (OverflowError, OSError, ValueError):
        return None


def _text(value: Any) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def _safe(text: str) -> str:
    return _SAFE.sub("_", text or "padrao")


# ------------------------------------------------------------------ classification

def _window_kind(window_id: str | None, bucket_window: str | None, group: str | None) -> str:
    if bucket_window and bucket_window.lower() in _KIND_BY_BUCKET_WINDOW:
        return _KIND_BY_BUCKET_WINDOW[bucket_window.lower()]
    low = (window_id or "").lower()
    if low in _KIND_BY_ID:
        return _KIND_BY_ID[low]
    if re.search(r"(^|[-_])5h$", low):
        return "five_hour"
    if low.startswith("seven_day") or re.search(r"(^|[-_])(weekly|7d|semanal)$", low):
        return "weekly"
    if re.search(r"(^|[-_])(daily|day|dia|diaria|1d)$", low):
        return "daily"
    if group:
        return "model_specific"
    return "other"


def _freshness(sampled: float | None, reset: float | None, t: float,
               values_since: float | None = None) -> str:
    """Freshness of one window. ``values_since``, when known, dates the numbers instead of ``sampled``."""
    if sampled is None or sampled - t > FUTURE_TOLERANCE_S:
        return "unknown"
    if reset is not None and reset <= t:
        return "renewed"
    dated = sampled if values_since is None else min(sampled, values_since)
    age = max(0.0, t - dated)
    if age <= FRESH_MAX_S:
        return "fresh"
    if age <= AGING_MAX_S:
        return "aging"
    return "stale"


def _same_reset(point_reset: float | None, reset: float | None) -> bool:
    if reset is None:
        return point_reset is None
    return point_reset is not None and abs(point_reset - reset) <= RESET_MATCH_S


def _values_since(windows: Any, history: list[tuple[float, str, float, float | None]],
                  sampled: float | None) -> float | None:
    """When the reading's current numbers were first seen, from its historico; None without evidence.

    Per window, it walks the history back from the newest point while the numbers (used percent and
    reset) equal the current ones. The oldest point of that unchanged run dates the window; if even the
    newest point differs, the numbers changed at the sample itself. A run that reaches the oldest
    retained point is only a lower bound on the age. The reading takes the most recent date over its
    windows, since a change in any window proves the client heard from the server then.
    """
    if sampled is None or not isinstance(windows, list):
        return None
    points = [p for p in history if p[0] <= sampled + FUTURE_TOLERANCE_S]
    latest = None
    for window in windows:
        if not isinstance(window, dict):
            continue
        window_id, used = _text(window.get("id")), _number(window.get("usado_pct"))
        reset = _epoch(window.get("reset_epoch"))
        mine = sorted((p for p in points if p[1] == window_id), key=lambda p: p[0], reverse=True)
        if window_id is None or used is None or not 0.0 <= used <= 100.0 or not mine:
            continue
        since = sampled
        for when, _, value, point_reset in mine:
            if value != used or not _same_reset(point_reset, reset):
                break
            since = min(when, sampled)
        latest = since if latest is None else max(latest, since)
    return latest


def _confidence(harness: str | None, source: str | None, account: str | None,
                usable: bool, age_unverified: bool = False) -> str:
    if not usable:
        return "none"
    level = SOURCE_CONFIDENCE.get((harness or "", source or ""), "low")
    if harness in ACCOUNT_TRACKING_HARNESSES and account is None:
        level = "low"
    if age_unverified:
        level = "low"  # a status-line render time without history does not date the numbers
    return level


def _exhaustion(marker: Any, t: float) -> dict:
    """Marker state: exhausted True/False/None (malformed), until, basis, model."""
    out = {"exhausted": False, "exhausted_until": None, "exhausted_basis": None, "exhausted_model": None}
    if marker is None:
        return out
    if not isinstance(marker, dict):
        return {**out, "exhausted": None, "exhausted_basis": "malformed_marker"}
    out["exhausted_model"] = _text(marker.get("modelo"))
    since = _epoch(marker.get("em"))
    until = _epoch(marker.get("ate"))
    if since is None:
        return {**out, "exhausted": None, "exhausted_until": _iso(until), "exhausted_basis": "malformed_marker"}
    if until is not None:
        if until > t:
            return {**out, "exhausted": True, "exhausted_until": _iso(until), "exhausted_basis": "marker"}
        return out
    if t - since < EXHAUSTED_DEFAULT_S:
        return {**out, "exhausted": True, "exhausted_until": _iso(since + EXHAUSTED_DEFAULT_S),
                "exhausted_basis": "marker_without_until_24h"}
    return out


def _relations(harness: str | None, profile: str, account: str | None,
               peers: Iterable[Any] | None) -> dict:
    out: dict[str, str] = {}
    for peer in peers or ():
        if not isinstance(peer, dict) or _text(peer.get("harness")) != harness:
            continue
        other = _text(peer.get("perfil")) or "padrao"
        if other == profile:
            continue
        other_account = _text(peer.get("conta"))
        if account and other_account:
            relation = "shared" if account == other_account else "independent"
        else:
            relation = "unknown"
        if out.get(other) not in (None, relation):
            relation = "unknown"  # two readings of one profile disagree about the account
        out[other] = relation
    return dict(sorted(out.items()))


# ------------------------------------------------------------------ normalization

def _blank(harness: str | None, profile: str | None) -> dict:
    return {
        "harness": harness, "profile": profile, "account_hash": None, "window_id": None,
        "quota_group": None, "model_group": None, "window_kind": "other", "label": None,
        "used_percent": None, "remaining_percent": None, "quota_limit": None,
        "sampled_at": None, "sampled_epoch": None, "age_seconds": None,
        "values_since": None, "values_since_epoch": None, "freshness_basis": None,
        "reset_at": None, "reset_epoch": None, "source": None,
        "freshness": "unknown", "confidence": "none",
        "exhausted": None, "exhausted_until": None, "exhausted_basis": None, "exhausted_model": None,
        "exhausted_by": None,
        "shares_quota_with": {}, "superseded_by": None, "superseded_basis": None, "files": [], "error": None,
    }


def error_record(error: str, harness: str | None = None, profile: str | None = None,
                 files: list[str] | None = None) -> dict:
    """Record for a file or reading that cannot be used: unknown freshness, no confidence."""
    record = _blank(harness, profile)
    record["files"] = list(files or [])
    record["error"] = error
    return record


def normalize(reading: Any, now: Any, peers: Iterable[Any] | None = None) -> list[dict]:
    """One normalized record per window of one aviso-cota reading. Never raises on a bad reading.

    ``now`` is an epoch number or a datetime. ``peers`` are the other raw readings (same
    directory). They only feed shares_quota_with.
    """
    t = _now_epoch(now)
    if not isinstance(reading, dict):
        return [error_record("reading is not a JSON object")]
    harness = _text(reading.get("harness"))
    profile = _text(reading.get("perfil")) or "padrao"
    raw_files = reading.get("_files")
    files = [f for f in raw_files if isinstance(f, str)] if isinstance(raw_files, list) else []
    if harness is None:
        return [error_record("reading has no harness", None, profile, files)]
    account = _text(reading.get("conta"))
    source = _text(reading.get("fonte"))
    sampled = _epoch(reading.get("observado_em"))
    reading_errors = []
    if sampled is None:
        reading_errors.append("missing or invalid observado_em")
    elif sampled - t > FUTURE_TOLERANCE_S:
        reading_errors.append("observado_em is in the future")
    if isinstance(reading.get("_error"), str):
        reading_errors.append(reading["_error"])
    marker = _exhaustion(reading.get("esgotada"), t)
    relations = _relations(harness, profile, account, peers)
    windows = reading.get("janelas")
    values_since, freshness_basis = None, "sample_time"
    if (harness, source) in RENDER_TIME_SOURCES:
        values_since = _values_since(windows, _history(reading.get("historico")), sampled)
        freshness_basis = "render_time" if values_since is None else "last_value_change"

    def base() -> dict:
        record = _blank(harness, profile)
        record.update({"account_hash": account, "source": source, "files": list(files),
                       "sampled_at": _iso(sampled), "sampled_epoch": sampled,
                       "age_seconds": None if sampled is None else round(max(0.0, t - sampled), 1),
                       "values_since": _iso(values_since), "values_since_epoch": values_since,
                       "freshness_basis": freshness_basis,
                       "shares_quota_with": dict(relations), **marker})
        return record

    if not isinstance(windows, list) or not windows:
        record = base()
        record["freshness"] = _freshness(sampled, None, t, values_since)
        record["error"] = "; ".join(reading_errors + ["reading has no windows"])
        return [record]

    records = []
    for window in windows:
        record = base()
        errors = list(reading_errors)
        if not isinstance(window, dict):
            record["error"] = "; ".join(errors + ["window is not a JSON object"])
            records.append(record)
            continue
        window_id = _text(window.get("id"))
        group = _text(window.get("grupo"))
        reset = _epoch(window.get("reset_epoch"))
        raw_used = window.get("usado_pct")
        used = _number(raw_used)
        if used is None:
            numeric = isinstance(raw_used, (int, float)) and not isinstance(raw_used, bool)
            errors.append("missing usado_pct" if raw_used is None
                          else "invalid usado_pct" if numeric else "non-numeric usado_pct")
        elif not 0.0 <= used <= 100.0:
            errors.append(f"usado_pct out of range: {used:g}")
            used = None
        if window_id is None:
            errors.append("window has no id")
        if reset is None and window.get("reset_epoch") is not None:
            errors.append("invalid reset_epoch")  # renewal can no longer be detected
        limit = _number(window.get("limite"))
        if limit is None:
            limit = _number(window.get("quota_limit"))
        freshness = _freshness(sampled, reset, t, values_since)
        record.update({
            "window_id": window_id,
            "quota_group": (f"{group}/{window_id}" if group and window_id else window_id),
            "model_group": group,
            "window_kind": _window_kind(window_id, _text(window.get("janela")), group),
            "label": _text(window.get("rotulo")),
            "used_percent": used,
            "remaining_percent": None if used is None else round(100.0 - used, 6),
            "quota_limit": limit if limit is not None and limit > 0 else None,
            "reset_at": _iso(reset), "reset_epoch": reset,
            "freshness": freshness,
        })
        record["confidence"] = _confidence(harness, source, account, not errors and freshness != "unknown",
                                           age_unverified=freshness_basis == "render_time")
        if used is not None and used >= 100.0 and freshness != "renewed" and record["exhausted"] is not True:
            record.update({"exhausted": True, "exhausted_until": _iso(reset), "exhausted_basis": "used_100"})
        record["error"] = "; ".join(errors) or None
        records.append(record)
    _spread_exhaustion(harness, records)
    return records


def _spread_exhaustion(harness: str | None, records: list[dict]) -> None:
    """A live window at 100% blocks every request of its pool: the other windows of the same reading and
    model group become exhausted too (basis sibling_exhausted), until the blocking window that resets
    last. SEPARATE_POOL_WINDOWS neither spread nor receive it."""
    blockers = [r for r in records if r["exhausted_basis"] == "used_100"
                and (harness, r["window_id"]) not in SEPARATE_POOL_WINDOWS]
    for record in records:
        if record["exhausted"] is True or (harness, record["window_id"]) in SEPARATE_POOL_WINDOWS:
            continue
        mine = [b for b in blockers if b["model_group"] == record["model_group"]]
        if not mine:
            continue
        # An unknown reset may last longest, so it wins.
        last = max(mine, key=lambda b: float("inf") if b["reset_epoch"] is None else b["reset_epoch"])
        record.update({"exhausted": True, "exhausted_until": last["exhausted_until"],
                       "exhausted_basis": "sibling_exhausted", "exhausted_by": last["quota_group"]})


def capacity_confirmed(record: Any) -> bool:
    """True only for a fresh, usable, high/medium confidence record that is not exhausted.

    Anything old, renewed, unknown, contradictory (malformed marker, superseded by a newer sample of
    the same quota) or exhausted, directly or through another window of its pool, is False.
    """
    if not isinstance(record, dict):
        return False
    return (record.get("freshness") == "fresh"
            and _number(record.get("used_percent")) is not None
            and record.get("confidence") in ("high", "medium")
            and record.get("exhausted") is False
            and not record.get("superseded_by")
            and not record.get("error"))


# ------------------------------------------------------------------ directory reading

def _read_json(path: Path) -> tuple[Any, str | None]:
    try:
        if path.stat().st_size > MAX_FILE_BYTES:
            return None, "file too large"
        with path.open(encoding="utf-8") as handle:
            return json.load(handle), None
    except (OSError, ValueError, RecursionError) as exc:
        return None, f"unreadable or invalid JSON ({exc.__class__.__name__})"


def _history(raw: Any) -> list[tuple[float, str, float, float | None]]:
    points = []
    for item in raw if isinstance(raw, list) else ():
        if not isinstance(item, (list, tuple)) or len(item) < 3:
            continue
        when, window_id, used = _epoch(item[0]), _text(item[1]), _number(item[2])
        if when is None or window_id is None or used is None or not 0.0 <= used <= 100.0:
            continue
        points.append((when, window_id, used, _epoch(item[3]) if len(item) > 3 else None))
    return points[-MAX_HISTORY_POINTS:]


def _reading_from_agy_cache(cache: dict, leitura: dict | None, profile: str, files: list[str]) -> dict:
    """AGY reading built from quota_guard's cache, which keeps every bucket with its group."""
    windows = []
    for bucket_id, bucket in sorted(cache["buckets"].items()):
        if not isinstance(bucket, dict) or bucket.get("disabled"):
            continue  # quota_guard.janelas_de skips disabled buckets too
        fraction = _number(bucket.get("remaining_fraction"))
        used = round(100 * (1 - fraction), 1) if fraction is not None and 0.0 <= fraction <= 1.0 else None
        windows.append({"id": bucket_id, "grupo": bucket.get("group"), "janela": bucket.get("window"),
                        "rotulo": f"{bucket.get('window') or '?'} bucket {bucket_id}",
                        "usado_pct": used, "reset_epoch": bucket.get("reset_time")})
    # The 429 hook writes the marker to both files; keep the most recent one either file holds.
    markers = [m for m in (cache.get("esgotada"), (leitura or {}).get("esgotada")) if m is not None]
    marker = max(markers, key=lambda m: (_epoch(m.get("em")) or 0.0) if isinstance(m, dict) else 0.0,
                 default=None)
    reading = {"harness": "agy", "perfil": _text((leitura or {}).get("perfil")) or profile,
               "observado_em": cache.get("observed_at"), "fonte": cache.get("source"), "conta": None,
               "janelas": windows, "historico": cache.get("historico"), "esgotada": marker, "_files": files}
    if leitura and isinstance(leitura.get("_error"), str):
        reading["_error"] = leitura["_error"]
    return reading


def _load(directory: str | os.PathLike[str]) -> tuple[list[dict], str | None]:
    """Raw readings (dicts, possibly with _error/_files) found in directory; never raises."""
    base = Path(directory)
    try:
        names = sorted(os.listdir(base))
    except OSError as exc:
        return [], f"directory unreadable ({exc.__class__.__name__})"
    caches = {name[len("agy-quota-cache-"):-len(".json")]: name for name in names
              if name.startswith("agy-quota-cache-") and name.endswith(".json")}
    readings: list[dict] = []
    seen_agy: set[str] = set()
    for name in names:
        if not (name.startswith("leitura-") and name.endswith(".json")):
            continue
        harness, _, profile = name[len("leitura-"):-len(".json")].partition("-")
        harness, profile = harness or None, profile or None
        data, error = _read_json(base / name)
        if error or not isinstance(data, dict):
            readings.append({"_error": error or "reading is not a JSON object", "_files": [name],
                             "harness": harness, "perfil": profile, "_invalid": True})
            continue
        data = {key: value for key, value in data.items() if key not in _LOADER_KEYS}
        named_h, named_p = _text(data.get("harness")), _text(data.get("perfil")) or "padrao"
        if harness and named_h and (harness != _safe(named_h) or (profile and profile != _safe(named_p))):
            data = dict(data, _error=f"file name says {harness}/{profile} but content says {named_h}/{named_p}")
        data = dict(data, _files=[name])
        if harness == "agy" and profile in caches:
            seen_agy.add(profile)
            cache, cache_error = _read_json(base / caches[profile])
            if cache_error or not isinstance(cache, dict):
                readings.append({"_error": cache_error or "cache is not a JSON object", "harness": "agy",
                                 "perfil": profile, "_files": [caches[profile]], "_invalid": True})
            elif isinstance(cache.get("buckets"), dict) and cache["buckets"]:
                data = _reading_from_agy_cache(cache, data, profile, [name, caches[profile]])
        readings.append(data)
    for profile, name in caches.items():
        if profile in seen_agy:
            continue
        cache, cache_error = _read_json(base / name)
        if cache_error or not isinstance(cache, dict):
            readings.append({"_error": cache_error or "cache is not a JSON object", "harness": "agy",
                             "perfil": profile, "_files": [name], "_invalid": True})
        elif isinstance(cache.get("buckets"), dict) and cache["buckets"]:
            readings.append(_reading_from_agy_cache(cache, None, profile, [name]))
    return readings, None


def _records(readings: list[dict], t: float) -> list[tuple[dict, list]]:
    peers = [{"harness": r.get("harness"), "perfil": r.get("perfil"), "conta": r.get("conta")} for r in readings]
    out: list[tuple[dict, list]] = []
    for reading in readings:
        if reading.get("_invalid"):
            out.append((error_record(reading.get("_error") or "invalid reading", reading.get("harness"),
                                     reading.get("perfil"), reading.get("_files")), []))
            continue
        others = [p for p, r in zip(peers, readings) if r is not reading]
        history = _history(reading.get("historico"))
        for record in normalize(reading, t, others):
            out.append((record, history))
    _mark_superseded([record for record, _ in out])
    return out


def _usable_sample(record: dict) -> bool:
    return (record["quota_group"] is not None and record["sampled_epoch"] is not None
            and record["used_percent"] is not None and record["confidence"] != "none")


def _mark_superseded(records: list[dict]) -> None:
    newest: dict[tuple, dict] = {}
    for record in records:
        if record["account_hash"] is None or not _usable_sample(record):
            continue
        key = (record["harness"], record["account_hash"], record["quota_group"])
        best = newest.get(key)
        if best is None or record["sampled_epoch"] > best["sampled_epoch"]:
            newest[key] = record
    for record in records:
        if record["account_hash"] is None or record["quota_group"] is None:
            continue
        best = newest.get((record["harness"], record["account_hash"], record["quota_group"]))
        if (best is not None and best is not record and best["profile"] != record["profile"]
                and (record["sampled_epoch"] is None or best["sampled_epoch"] > record["sampled_epoch"])):
            record.update({"superseded_by": best["profile"], "superseded_basis": "same_account"})
    # Without account hashes, the same quota group resetting at the same time in two profiles of one
    # harness is the evidence left that they draw on one quota. The newer sample then wins.
    unknown = [r for r in records if r["account_hash"] is None and r["reset_epoch"] is not None
               and _usable_sample(r)]
    for record in records:
        if (record["superseded_by"] or record["account_hash"] is not None or record["quota_group"] is None
                or record["reset_epoch"] is None):
            continue
        newer = [o for o in unknown
                 if o["harness"] == record["harness"] and o["profile"] != record["profile"]
                 and o["quota_group"] == record["quota_group"]
                 and abs(o["reset_epoch"] - record["reset_epoch"]) <= RESET_MATCH_S
                 and (record["sampled_epoch"] is None or o["sampled_epoch"] > record["sampled_epoch"])]
        if newer:
            best = max(newer, key=lambda o: o["sampled_epoch"])
            record.update({"superseded_by": best["profile"], "superseded_basis": "same_reset_unknown_account"})


def read_readings(directory: str | os.PathLike[str], now: Any = None) -> list[dict]:
    """Normalized records for every reading in ``directory``. Never raises; never writes.

    An unreadable or invalid file becomes a record with freshness "unknown", confidence "none" and an
    error. A missing directory gives an empty list.
    """
    t = time.time() if now is None else _now_epoch(now)
    readings, _ = _load(directory)
    return [record for record, _ in _records(readings, t)]


# ------------------------------------------------------------------ projection

def project_reserve_eta(history: Any, now: Any, reserve_pct: float = DEFAULT_RESERVE_PCT,
                        prepare_cost_pct: float = DEFAULT_PREPARE_COST_PCT,
                        window_minutes: float = PROJECTION_WINDOW_MINUTES, *,
                        window_id: str | None = None, reset_epoch: Any = None) -> dict:
    """When one window reaches ``100 - reserve_pct - prepare_cost_pct`` used at its recent pace.

    Pure and deterministic. It uses the reading's ``historico`` points ``[t, window_id, used_pct,
    reset]`` of one window and one reset only (the latest point's when not given), fits a
    least-squares line to the points of the ``window_minutes`` that end at the latest point (as
    aviso_cota_comum._ritmo does), extends it from the latest point and counts minutes_to_target from
    ``now`` (0 when the projected crossing is already past). When it cannot project, eta_at and
    minutes_to_target are None and ``basis`` says why: no_history, renewed, insufficient_points,
    stale_history (the latest point is older than FRESH_MAX_S, so its pace says nothing about now),
    flat_or_decreasing, reset_before_target or invalid_target.
    """
    t = _now_epoch(now)
    target = 100.0 - float(reserve_pct) - float(prepare_cost_pct)
    reset = _epoch(reset_epoch)
    out = {"target_used_pct": round(target, 3), "eta_at": None, "minutes_to_target": None,
           "slope_pct_per_min": None, "points": 0, "basis": None, "window_id": window_id,
           "reset_at": _iso(reset), "last_used_pct": None}
    if not 0.0 < target <= 100.0:
        return {**out, "basis": "invalid_target"}
    points = [p for p in _history(history) if p[0] <= t + FUTURE_TOLERANCE_S]
    if window_id is None and points:
        window_id = max(points, key=lambda p: p[0])[1]
        out["window_id"] = window_id
    same_id = [p for p in points if p[1] == window_id]
    if not same_id:
        return {**out, "basis": "no_history"}
    if reset is None and reset_epoch is None:
        reset = max(same_id, key=lambda p: p[0])[3]
        out["reset_at"] = _iso(reset)
    if reset is not None and reset <= t:
        return {**out, "basis": "renewed"}

    same = sorted((p for p in same_id if _same_reset(p[3], reset)), key=lambda p: p[0])
    if not same:
        return {**out, "basis": "insufficient_points"}
    last_t, last_used = same[-1][0], same[-1][2]
    # The window ends at the latest point, not at now: a reading a few minutes old keeps its pace.
    recent = [p for p in same if last_t - p[0] <= window_minutes * 60]
    out["points"] = len(recent)
    out["last_used_pct"] = last_used
    if last_used >= target:
        # Usage within one window and reset does not go down, so an old point at the target still holds.
        return {**out, "basis": "at_or_above_target", "eta_at": _iso(last_t), "minutes_to_target": 0.0}
    if t - last_t > FRESH_MAX_S:
        return {**out, "basis": "stale_history"}
    if len(recent) < 2 or recent[-1][0] - recent[0][0] < MIN_PROJECTION_SPAN_S:
        return {**out, "basis": "insufficient_points"}
    t0 = recent[0][0]
    xs = [p[0] - t0 for p in recent]
    ys = [p[2] for p in recent]
    mean_x, mean_y = sum(xs) / len(xs), sum(ys) / len(ys)
    var_x = sum((x - mean_x) ** 2 for x in xs)
    slope_s = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys)) / var_x
    out["slope_pct_per_min"] = round(slope_s * 60, 4)
    if slope_s * 60 <= 1e-9:
        return {**out, "basis": "flat_or_decreasing"}
    eta = last_t + (target - last_used) / slope_s
    if reset is not None and eta >= reset:
        return {**out, "basis": "reset_before_target"}
    return {**out, "basis": "projected", "eta_at": _iso(eta),
            "minutes_to_target": round(max(0.0, (eta - t) / 60), 1)}


def should_prepare_pause(record: Any, history: Any, now: Any, *, costly_work: bool = True,
                         reserve_pct: float = DEFAULT_RESERVE_PCT,
                         prepare_cost_pct: float = DEFAULT_PREPARE_COST_PCT,
                         lead_minutes: float = PREPARE_LEAD_MINUTES) -> dict:
    """Advice on whether to start preparing a pause (finish, checkpoint, evidence, handoff, stop).

    Rules, in order:
      1. exhausted: prepare.
      2. renewed window: unknown. The old numbers no longer describe the window.
      3. used_percent >= target (100 - reserve - prepare cost): prepare, even from an older reading.
      4. not confirmed capacity (see capacity_confirmed): unknown. Prepare when the work is costly,
         because nothing proves there is room to finish it. Do not prepare when it is cheap.
      5. projected to reach the target within lead_minutes: prepare.
      6. otherwise: no. The reason carries the projection basis, and says "pace unknown" when the
         projection measured no pace (UNKNOWN_PACE_BASES).
    Unknown data is never answered silently: those reasons start with "unknown".
    """
    t = _now_epoch(now)
    target = round(100.0 - float(reserve_pct) - float(prepare_cost_pct), 3)
    rec = record if isinstance(record, dict) else {}
    # A record without a window id must not borrow another window's history.
    projection = project_reserve_eta(history if rec.get("window_id") else [], t, reserve_pct,
                                     prepare_cost_pct, window_id=rec.get("window_id"),
                                     reset_epoch=rec.get("reset_epoch"))
    used = _number(rec.get("used_percent"))

    def answer(prepare: bool, rule: str, reason: str) -> dict:
        return {"prepare": prepare, "rule": rule, "reason": reason, "target_used_pct": target,
                "projection": projection}

    if rec.get("exhausted") is True:
        until = rec.get("exhausted_until")
        by = f" (window {rec['exhausted_by']} of the same pool is at 100%)" if rec.get("exhausted_by") else ""
        return answer(True, "exhausted", "quota exhausted" + (f" until {until}" if until else "") + by)
    if rec.get("freshness") == "renewed":
        return answer(bool(costly_work), "unknown_renewed",
                      "unknown: the window renewed after this reading; current usage not measured"
                      + ("; costly work, prepare" if costly_work else "; cheap work, no preparation"))
    if used is not None and used >= target:
        note = "" if capacity_confirmed(rec) else f" (reading {rec.get('freshness')}, {rec.get('confidence')} confidence)"
        return answer(True, "at_or_above_target", f"used {used:g}% >= target {target:g}%{note}")
    if not capacity_confirmed(rec):
        why = []
        if used is None:
            why.append("used percent unknown")
        if rec.get("freshness") != "fresh":
            why.append(f"freshness {rec.get('freshness')}")
        if rec.get("confidence") not in ("high", "medium"):
            why.append(f"confidence {rec.get('confidence')}")
        if rec.get("freshness_basis") == "render_time":
            why.append("age of the numbers unknown (status-line render time, no history)")
        if rec.get("exhausted_basis") == "malformed_marker":
            why.append("exhaustion marker malformed")
        elif rec.get("exhausted") is None:
            why.append("exhaustion unknown")
        if rec.get("superseded_by"):
            why.append(f"superseded by profile {rec['superseded_by']}"
                       + (" (same reset, account unknown)"
                          if rec.get("superseded_basis") == "same_reset_unknown_account" else ""))
        if rec.get("error"):
            why.append(f"error: {rec['error']}")
        detail = ", ".join(why) or "capacity not confirmed"
        return answer(bool(costly_work), "unknown_costly" if costly_work else "unknown_cheap",
                      f"unknown: {detail}" + ("; costly work, prepare" if costly_work else "; cheap work, no preparation"))
    minutes = projection["minutes_to_target"]
    if projection["basis"] == "projected" and minutes is not None and minutes <= lead_minutes:
        return answer(True, "eta_within_lead",
                      f"projected to reach {target:g}% in {minutes:g} min (lead {lead_minutes:g} min)")
    if projection["basis"] in UNKNOWN_PACE_BASES:
        return answer(False, "below_target",
                      f"used {used:g}% < target {target:g}%; pace unknown (projection {projection['basis']})")
    return answer(False, "below_target",
                  f"used {used:g}% < target {target:g}%; projection {projection['basis']}"
                  + (f", {minutes:g} min to target" if minutes is not None else ""))


# ------------------------------------------------------------------ status report (CLI)

def default_readings_dir() -> str:
    """aviso-cota state dir: AVISO_COTA_DIR, else <home>/.local/share/ai-coordinator-runtime/state/cota.

    Profile homes live at ``<home>/.env-<profile>`` (aviso_cota_comum.perfil_do_ambiente). Inside one
    of them, the parent is the real home.
    """
    configured = os.environ.get("AVISO_COTA_DIR")
    if configured:
        return configured
    home = Path(os.path.expanduser("~"))
    if home.name.lower().startswith(".env-"):
        home = home.parent
    return str(home / ".local" / "share" / "ai-coordinator-runtime" / "state" / "cota")


def status_report(directory: str | os.PathLike[str], now: Any = None, *, costly_work: bool = True,
                  reserve_pct: float = DEFAULT_RESERVE_PCT,
                  prepare_cost_pct: float = DEFAULT_PREPARE_COST_PCT) -> dict:
    """Records with capacity_confirmed, the reserve projection and the preparation advice. Read only."""
    t = time.time() if now is None else _now_epoch(now)
    readings, directory_error = _load(directory)
    rows = []
    for record, history in _records(readings, t):
        advice = should_prepare_pause(record, history, t, costly_work=costly_work,
                                      reserve_pct=reserve_pct, prepare_cost_pct=prepare_cost_pct)
        rows.append({**record, "capacity_confirmed": capacity_confirmed(record),
                     "projection": advice.pop("projection"), "prepare": advice})
    return {
        "directory": str(directory), "directory_error": directory_error, "generated_at": _iso(t),
        "advisory_only": True, "reserve_pct": reserve_pct, "prepare_cost_pct": prepare_cost_pct,
        "prepare_cost_pct_status": "proposal, not measured", "lead_minutes": PREPARE_LEAD_MINUTES,
        "target_used_pct": round(100.0 - reserve_pct - prepare_cost_pct, 3), "records": rows,
    }


def format_status(report: dict) -> str:
    lines = [f"quota readings in {report['directory']} (advisory only; gates nothing)",
             f"target {report['target_used_pct']:g}% used = 100 - reserve {report['reserve_pct']:g}%"
             f" - prepare cost {report['prepare_cost_pct']:g}% ({report['prepare_cost_pct_status']})"]
    if report.get("directory_error"):
        lines.append(f"directory: {report['directory_error']}")
    if not report["records"]:
        lines.append("no readings")
    for row in report["records"]:
        who = f"{row['harness'] or '?'}/{row['profile'] or '?'}"
        used = "?" if row["used_percent"] is None else f"{row['used_percent']:g}%"
        left = "?" if row["remaining_percent"] is None else f"{row['remaining_percent']:g}%"
        parts = [f"{who} {row['quota_group'] or '-'} [{row['window_kind']}]",
                 f"used {used} remaining {left}", f"{row['freshness']}/{row['confidence']}",
                 f"reset {row['reset_at'] or '?'}",
                 "capacity confirmed" if row["capacity_confirmed"] else "capacity NOT confirmed"]
        if row["exhausted"]:
            parts.append(f"exhausted until {row['exhausted_until'] or '?'}"
                         + (f" (by {row['exhausted_by']})" if row.get("exhausted_by") else ""))
        projection = row["projection"]
        parts.append(f"eta {projection['basis']}" + (f" {projection['minutes_to_target']:g} min"
                                                     if projection["minutes_to_target"] is not None else ""))
        parts.append(("prepare: yes" if row["prepare"]["prepare"] else "prepare: no") + f" ({row['prepare']['reason']})")
        if row["error"]:
            parts.append(f"error: {row['error']}")
        lines.append(" | ".join(parts))
    return "\n".join(lines)
