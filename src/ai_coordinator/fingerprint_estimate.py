"""Deterministic consumption estimates from measured activity samples.

Consultative only: nothing here feeds admission, routing or limits. The output
says what past runs of an activity consumed on a host, how many runs back the
numbers and how far to trust them, so a person can read it.

Pure functions, no I/O, except the two explicit JSONL helpers ``load_jsonl``
and ``dump_jsonl``.

Input records
-------------
One dict per measured run (scripts/fingerprint_sample.py writes them):

  activity_class   str, required (e.g. "pytest_directed", "git_read",
                   "sqlite_query", "python_startup"); records without it are
                   unusable and skipped
  tool             str or None (None = unknown tool)
  stage            str, optional; reported, not part of the key
  host_key         str or None: CPU model + logical cores + RAM GiB + OS build
  version          str or None: git SHA or tool version; reported, not keyed
  observed_at      ISO 8601 with a UTC offset; naive or unparseable values
                   are left out of first/last observed (and counted)

Measured fields, each possibly None (= not measured):

  cpu_user_s, cpu_kernel_s   CPU seconds (Job lifetime totals)
  duration_s                 wall-clock seconds
  child_lifetime_s           root process create-to-exit seconds
  peak_job_memory_bytes      bytes (peak committed memory of the whole Job)
  total_processes            count (processes ever in the Job)
  read_bytes, write_bytes    bytes

plus one derived metric, ``cpu_s`` = cpu_user_s + cpu_kernel_s, known only
when both parts are known (rounded to 1e-7 s, the 100 ns accounting unit).

Statistics
----------
Per (activity_class, tool, host_key) and per metric:

  n_known     values that are finite numbers >= 0 (bools are not numbers;
              -0.0 is counted as 0.0)
  n_unknown   values missing or None: excluded from the statistics, counted
  n_invalid   values present but not a finite number >= 0 (an int too large
              for a float included): excluded, counted
  median      nearest-rank P50: sorted[ceil(n/2) - 1], so for an even count it
              is the lower middle value; never interpolated, always observed
  p90         nearest-rank P90: sorted[ceil(0.9 n) - 1]; for n < 10 it is the
              maximum
  min, max    over the known values
  confidence  tier of n_known (None when n_known is 0)

A metric with no known value has None for every statistic: unknown is never
reported as zero.

Confidence tiers (a proposal, not calibrated): "low" for n < 3, "medium" for
3 to 9, "high" for n >= 10. The group-level tier uses n (records); the
per-metric tier uses n_known.

Determinism: every result depends only on the multiset of records, never on
their order (values are sorted, ties in observed_at are broken by the string,
stage and version lists are sorted, groups are sorted by key).
"""
from __future__ import annotations

import datetime as dt
import json
import math
import os
from typing import Any, Iterable, Mapping, Optional, Sequence

SCHEMA = "fingerprint_estimate/1"

MEASURED_FIELDS: tuple[str, ...] = (
    "cpu_user_s",
    "cpu_kernel_s",
    "duration_s",
    "child_lifetime_s",
    "peak_job_memory_bytes",
    "total_processes",
    "read_bytes",
    "write_bytes",
)

DERIVED_CPU = "cpu_s"

METRICS: tuple[str, ...] = (
    "cpu_user_s",
    "cpu_kernel_s",
    DERIVED_CPU,
    "duration_s",
    "child_lifetime_s",
    "peak_job_memory_bytes",
    "total_processes",
    "read_bytes",
    "write_bytes",
)

METRIC_UNITS: dict[str, str] = {
    "cpu_user_s": "s",
    "cpu_kernel_s": "s",
    DERIVED_CPU: "s",
    "duration_s": "s",
    "child_lifetime_s": "s",
    "peak_job_memory_bytes": "bytes",
    "total_processes": "count",
    "read_bytes": "bytes",
    "write_bytes": "bytes",
}

PERCENTILE_METHOD = "nearest_rank"
CONFIDENCE_RULE = "proposal (uncalibrated): low n<3, medium 3-9, high n>=10"

BASIS_EXACT = "exact_key"
BASIS_BROADER = "fallback_broader_key"
BASIS_OTHER_HOST = "other_host"
BASIS_NO_SAMPLES = "no_samples"

_UNKNOWN = object()
_INVALID = object()
_UTF8_BOM = b"\xef\xbb\xbf"


# ---------------------------------------------------------------------------
# Small pure helpers
# ---------------------------------------------------------------------------

def nearest_rank(values: Sequence[Any], percentile: int) -> Any:
    """Nearest-rank percentile of ``values``; None for an empty sequence.

    The result is sorted(values)[rank - 1] with rank = ceil(percentile * n / 100)
    computed in integer arithmetic (no float rounding at the boundaries).
    ``percentile`` is an integer in 1..100.
    """
    if isinstance(percentile, bool) or not isinstance(percentile, int) or not 1 <= percentile <= 100:
        raise ValueError("percentile must be an integer in 1..100")
    if not values:
        return None
    ordered = sorted(values)
    rank = -(-percentile * len(ordered) // 100)  # ceil without floats
    return ordered[max(1, rank) - 1]


def confidence_tier(n: int) -> str:
    """Confidence label for ``n`` samples (proposal; see CONFIDENCE_RULE)."""
    if n < 3:
        return "low"
    if n < 10:
        return "medium"
    return "high"


def _classify(value: Any) -> Any:
    """Return the usable number, or the _UNKNOWN / _INVALID sentinel.

    An int too large for a float (JSON allows thousands of digits) is invalid,
    not an error, and -0.0 becomes 0.0 so the output never depends on which
    zero came first.
    """
    if value is None:
        return _UNKNOWN
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return _INVALID
    try:
        as_float = float(value)
    except OverflowError:
        return _INVALID
    if not math.isfinite(as_float) or as_float < 0:
        return _INVALID
    if isinstance(value, float) and value == 0:
        return 0.0
    return value


def _metric_value(record: Mapping[str, Any], metric: str) -> Any:
    if metric == DERIVED_CPU:
        user = _classify(record.get("cpu_user_s"))
        kernel = _classify(record.get("cpu_kernel_s"))
        if user is _INVALID or kernel is _INVALID:
            return _INVALID
        if user is _UNKNOWN or kernel is _UNKNOWN:
            return _UNKNOWN
        total = _classify(user + kernel)  # two huge floats can add up to infinity
        return _INVALID if total is _INVALID else round(total, 7)
    return _classify(record.get(metric))


def _instant(value: Any) -> Optional[dt.datetime]:
    """Parse an ISO 8601 timestamp that carries a UTC offset; else None."""
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = dt.datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed


def _sort_key(value: Optional[str]) -> tuple[bool, str]:
    return (value is None, value or "")


def _text_or_none(value: Any) -> Optional[str]:
    if isinstance(value, str) and value:
        return value
    return None


def is_usable(record: Any) -> bool:
    """A record is usable when it is a dict with a non-empty str activity_class."""
    return isinstance(record, Mapping) and _text_or_none(record.get("activity_class")) is not None


def record_key(record: Mapping[str, Any]) -> tuple[str, Optional[str], Optional[str]]:
    """(activity_class, tool, host_key); a missing or non-str tool/host_key is None."""
    return (
        record["activity_class"],
        _text_or_none(record.get("tool")),
        _text_or_none(record.get("host_key")),
    )


def _group_sort_key(key: tuple[str, Optional[str], Optional[str]]) -> tuple:
    return tuple(_sort_key(part) for part in key)


# ---------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------

def metric_stats(records: Sequence[Mapping[str, Any]], metric: str) -> dict[str, Any]:
    """Statistics of one metric over ``records``; unknown values are counted, never zero."""
    known: list[Any] = []
    n_unknown = 0
    n_invalid = 0
    for record in records:
        value = _metric_value(record, metric)
        if value is _UNKNOWN:
            n_unknown += 1
        elif value is _INVALID:
            n_invalid += 1
        else:
            known.append(value)
    # Equal int and float values (1 == 1.0) sort by type too, so input order never shows.
    known.sort(key=lambda number: (number, isinstance(number, float)))
    return {
        "unit": METRIC_UNITS[metric],
        "n_known": len(known),
        "n_unknown": n_unknown,
        "n_invalid": n_invalid,
        "median": nearest_rank(known, 50),
        "p90": nearest_rank(known, 90),
        "min": known[0] if known else None,
        "max": known[-1] if known else None,
        "confidence": confidence_tier(len(known)) if known else None,
    }


def summarize_records(records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Summary of a set of usable records (no key fields; see summarize)."""
    instants: list[tuple[dt.datetime, str]] = []
    n_observed_unknown = 0
    stages: set[str] = set()
    versions: set[str] = set()
    for record in records:
        raw = record.get("observed_at")
        parsed = _instant(raw)
        if parsed is None:
            n_observed_unknown += 1
        else:
            instants.append((parsed, raw))
        stage = _text_or_none(record.get("stage"))
        if stage is not None:
            stages.add(stage)
        version = _text_or_none(record.get("version"))
        if version is not None:
            versions.add(version)
    instants.sort()
    n = len(records)
    return {
        "n": n,
        "confidence": confidence_tier(n),
        "confidence_rule": CONFIDENCE_RULE,
        "provenance": "measured",
        "percentile_method": PERCENTILE_METHOD,
        "first_observed": instants[0][1] if instants else None,
        "last_observed": instants[-1][1] if instants else None,
        "n_observed_at_unknown": n_observed_unknown,
        "stages": sorted(stages),
        "versions": sorted(versions),
        "metrics": {metric: metric_stats(records, metric) for metric in METRICS},
    }


def unusable_count(samples: Iterable[Any]) -> int:
    """How many samples summarize/estimate skip (not a dict or no activity_class)."""
    return sum(1 for record in samples if not is_usable(record))


def summarize(samples: Iterable[Any]) -> list[dict[str, Any]]:
    """One summary per (activity_class, tool, host_key), sorted by key.

    Unusable records are skipped (see unusable_count).
    """
    groups: dict[tuple[str, Optional[str], Optional[str]], list[Mapping[str, Any]]] = {}
    for record in samples:
        if is_usable(record):
            groups.setdefault(record_key(record), []).append(record)
    result = []
    for key in sorted(groups, key=_group_sort_key):
        activity_class, tool, host_key = key
        summary = {"activity_class": activity_class, "tool": tool, "host_key": host_key}
        summary.update(summarize_records(groups[key]))
        result.append(summary)
    return result


# ---------------------------------------------------------------------------
# Estimate with explicit fallback
# ---------------------------------------------------------------------------

def _pick_other_host(records: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    """Records of the single other host with most samples (ties: smallest key; None last)."""
    by_host: dict[Optional[str], list[Mapping[str, Any]]] = {}
    for record in records:
        by_host.setdefault(_text_or_none(record.get("host_key")), []).append(record)
    best = min(by_host, key=lambda host: (-len(by_host[host]), _sort_key(host)))
    return by_host[best]


def _empty_metrics() -> dict[str, Any]:
    return {metric: metric_stats([], metric) for metric in METRICS}


def estimate(
    samples: Iterable[Any],
    activity_class: str,
    tool: Optional[str] = None,
    host_key: Optional[str] = None,
) -> dict[str, Any]:
    """Estimate the consumption of ``activity_class`` from the most specific data.

    Search order (the first step with at least one record wins):

      1. exact_key            same activity_class, tool and host_key. A tool or
                              host_key passed as None is not constrained, so
                              its records are pooled (listed in used_tools /
                              used_host_keys).
      2. fallback_broader_key same host_key, any tool (only when tool was given)
      3. other_host           same tool, a different host_key (only when
                              host_key was given)
      4. other_host           any tool, a different host_key (tool and host_key
                              both given); "dropped" lists both dimensions

    For other_host the records come from ONE other host: the one with most
    samples (ties: smallest host_key; an unknown host_key goes last), so
    hardware is never mixed. When nothing matches, the basis is "no_samples",
    provenance "unknown" and every statistic is None (never zero).

    provenance is "measured" for exact_key, "estimated" when a broader key or
    another host stands in for the request, "unknown" for no_samples.
    """
    usable = [record for record in samples if is_usable(record)]
    same_class = [record for record in usable if record["activity_class"] == activity_class]

    def tool_ok(record: Mapping[str, Any]) -> bool:
        return tool is None or _text_or_none(record.get("tool")) == tool

    def host_ok(record: Mapping[str, Any]) -> bool:
        return host_key is None or _text_or_none(record.get("host_key")) == host_key

    selected: list[Mapping[str, Any]] = []
    basis = BASIS_NO_SAMPLES
    dropped: list[str] = []

    exact = [record for record in same_class if tool_ok(record) and host_ok(record)]
    if exact:
        selected, basis = exact, BASIS_EXACT
    elif tool is not None and (broader := [r for r in same_class if host_ok(r)]):
        selected, basis, dropped = broader, BASIS_BROADER, ["tool"]
    elif host_key is not None:
        other_hosts = [r for r in same_class if not host_ok(r)]
        same_tool_elsewhere = [r for r in other_hosts if tool_ok(r)]
        if same_tool_elsewhere:
            selected, basis, dropped = _pick_other_host(same_tool_elsewhere), BASIS_OTHER_HOST, ["host_key"]
        elif tool is not None and other_hosts:
            selected, basis, dropped = _pick_other_host(other_hosts), BASIS_OTHER_HOST, ["tool", "host_key"]

    result: dict[str, Any] = {
        "schema": SCHEMA,
        "activity_class": activity_class,
        "tool": tool,
        "host_key": host_key,
        "basis": basis,
        "dropped": dropped,
    }
    if not selected:
        result.update(
            provenance="unknown",
            used_tools=[],
            used_host_keys=[],
            n=0,
            confidence=None,
            confidence_rule=CONFIDENCE_RULE,
            percentile_method=PERCENTILE_METHOD,
            first_observed=None,
            last_observed=None,
            n_observed_at_unknown=0,
            stages=[],
            versions=[],
            metrics=_empty_metrics(),
        )
        return result

    summary = summarize_records(selected)
    used_tools = sorted({_text_or_none(r.get("tool")) for r in selected}, key=_sort_key)
    used_hosts = sorted({_text_or_none(r.get("host_key")) for r in selected}, key=_sort_key)
    result.update(
        provenance="measured" if basis == BASIS_EXACT else "estimated",
        used_tools=used_tools,
        used_host_keys=used_hosts,
    )
    summary.pop("provenance")
    result.update(summary)
    return result


# ---------------------------------------------------------------------------
# Explicit JSONL I/O
# ---------------------------------------------------------------------------

def load_jsonl(path: str | os.PathLike[str]) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Read one JSON object per line. Corrupt lines are counted and skipped.

    A line is corrupt when it is not UTF-8, not JSON, or not a JSON object.
    Blank lines are counted separately. A UTF-8 byte order mark at the start
    of the file (Windows PowerShell 5.1 writes one) is ignored. Returns
    (records, stats) with stats keys lines, records, blank, corrupt. A missing
    file raises OSError.
    """
    records: list[dict[str, Any]] = []
    stats = {"lines": 0, "records": 0, "blank": 0, "corrupt": 0}
    with open(path, "rb") as handle:
        for raw in handle:
            if stats["lines"] == 0 and raw.startswith(_UTF8_BOM):
                raw = raw[len(_UTF8_BOM):]
            stats["lines"] += 1
            line = raw.strip()
            if not line:
                stats["blank"] += 1
                continue
            try:
                obj = json.loads(line.decode("utf-8"))
            except (UnicodeDecodeError, ValueError, RecursionError):
                stats["corrupt"] += 1
                continue
            if not isinstance(obj, dict):
                stats["corrupt"] += 1
                continue
            records.append(obj)
    stats["records"] = len(records)
    return records, stats


def dump_jsonl(path: str | os.PathLike[str], records: Iterable[Mapping[str, Any]], *, append: bool = True) -> int:
    """Write records as UTF-8 JSON lines (sorted keys, LF endings). Returns the count.

    Every record is encoded to bytes before the file is opened, so a record
    that cannot be encoded (NaN, infinity, a non-JSON type, a lone surrogate)
    raises without a partial write.
    """
    lines = [
        (json.dumps(dict(record), sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")
        for record in records
    ]
    with open(path, "ab" if append else "wb") as handle:
        handle.write(b"".join(lines))
    return len(lines)
