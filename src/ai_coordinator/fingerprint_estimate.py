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
  exit_code        int or None; timed_out  bool. Together they give the run's
                   outcome (see Outcomes).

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

Confidence tiers (a proposal, not calibrated): "low" for n < 5, "medium" for
5 to 9, "high" for n >= 10. The group-level tier uses n (records in the
statistics; None when n is 0); the per-metric tier uses n_known.

Outcomes
--------
Each run is "ok" (exit_code 0, not timed out), "failed" (an int exit_code
other than 0), "timed_out" (timed_out is true, whatever the exit code) or
"unknown" (no usable exit_code and not timed out, e.g. hand-made records).
By default failed and timed-out runs are left out of the statistics, because
a run cut off by a timeout or ended by an error does not show what the
activity consumes, and they are counted under "excluded". ``outcomes``
counts the runs that are in the statistics. ``include_unsuccessful=True``
keeps every run in the statistics; their outcomes then show in
``outcomes`` (and a timed-out value is only a lower bound).

Determinism: every result depends only on the multiset of records, never on
their order (values are sorted, ties in observed_at are broken by the string,
stage and version lists are sorted, groups are sorted by key).
"""
from __future__ import annotations

import datetime as dt
import json
import math
import os
from typing import Any, Callable, Iterable, Mapping, Optional, Sequence

SCHEMA = "fingerprint_estimate/2"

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
CONFIDENCE_RULE = "proposal (uncalibrated): low n<5, medium 5-9, high n>=10"

OUTCOME_OK = "ok"
OUTCOME_FAILED = "failed"
OUTCOME_TIMED_OUT = "timed_out"
OUTCOME_UNKNOWN = "unknown"
OUTCOMES: tuple[str, ...] = (OUTCOME_OK, OUTCOME_UNKNOWN, OUTCOME_FAILED, OUTCOME_TIMED_OUT)
UNSUCCESSFUL: tuple[str, ...] = (OUTCOME_FAILED, OUTCOME_TIMED_OUT)
EXCLUSION_RULE = (
    "runs with timed_out=true or a non-zero exit_code are left out of the statistics and counted in "
    "'excluded' unless include_unsuccessful; runs without an exit_code are kept as outcome 'unknown'"
)

BASIS_EXACT = "exact_key"
BASIS_POOLED = "pooled_key"
BASIS_BROADER = "fallback_broader_key"
BASIS_OTHER_HOST = "other_host"
BASIS_NO_SAMPLES = "no_samples"


class _AnyValue:
    """Type of ANY: the estimate() default that leaves tool or host_key unconstrained."""

    _instance: Optional["_AnyValue"] = None

    def __new__(cls) -> "_AnyValue":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __repr__(self) -> str:
        return "ANY"


ANY = _AnyValue()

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
    if n < 5:
        return "low"
    if n < 10:
        return "medium"
    return "high"


def run_outcome(record: Mapping[str, Any]) -> str:
    """Return "ok", "failed", "timed_out" or "unknown" (see Outcomes in the module docstring)."""
    if record.get("timed_out") is True:
        return OUTCOME_TIMED_OUT
    code = record.get("exit_code")
    if isinstance(code, bool) or not isinstance(code, int):
        return OUTCOME_UNKNOWN
    return OUTCOME_OK if code == 0 else OUTCOME_FAILED


def split_by_outcome(
    records: Iterable[Mapping[str, Any]], *, include_unsuccessful: bool = False
) -> tuple[list[Mapping[str, Any]], list[Mapping[str, Any]]]:
    """(kept, excluded): failed and timed-out runs are excluded unless include_unsuccessful."""
    kept: list[Mapping[str, Any]] = []
    excluded: list[Mapping[str, Any]] = []
    for record in records:
        if not include_unsuccessful and run_outcome(record) in UNSUCCESSFUL:
            excluded.append(record)
        else:
            kept.append(record)
    return kept, excluded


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


def _outcome_counts(records: Iterable[Mapping[str, Any]], names: Sequence[str]) -> dict[str, int]:
    counts = {name: 0 for name in names}
    for record in records:
        outcome = run_outcome(record)
        if outcome in counts:
            counts[outcome] += 1
    return counts


def summarize_records(
    records: Sequence[Mapping[str, Any]],
    excluded: Sequence[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """Summary of usable records (no key fields; see summarize).

    ``records`` are the runs in the statistics; ``excluded`` are runs left out
    of them (see split_by_outcome) and are only counted. With no record in the
    statistics, confidence is None and provenance "unknown".
    """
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
        "confidence": confidence_tier(n) if n else None,
        "confidence_rule": CONFIDENCE_RULE,
        "provenance": "measured" if n else "unknown",
        "percentile_method": PERCENTILE_METHOD,
        "first_observed": instants[0][1] if instants else None,
        "last_observed": instants[-1][1] if instants else None,
        "n_observed_at_unknown": n_observed_unknown,
        "stages": sorted(stages),
        "versions": sorted(versions),
        "outcomes": _outcome_counts(records, OUTCOMES),
        "excluded": _outcome_counts(excluded, UNSUCCESSFUL),
        "exclusion_rule": EXCLUSION_RULE,
        "metrics": {metric: metric_stats(records, metric) for metric in METRICS},
    }


def unusable_count(samples: Iterable[Any]) -> int:
    """How many samples summarize/estimate skip (not a dict or no activity_class)."""
    return sum(1 for record in samples if not is_usable(record))


def summarize(samples: Iterable[Any], *, include_unsuccessful: bool = False) -> list[dict[str, Any]]:
    """One summary per (activity_class, tool, host_key), sorted by key.

    Unusable records are skipped (see unusable_count). A missing tool or
    host_key is its own key (None = unknown). Failed and timed-out runs are
    left out of the statistics and counted under "excluded" unless
    include_unsuccessful; a key whose runs were all excluded still appears,
    with n = 0 and every statistic None.
    """
    groups: dict[tuple[str, Optional[str], Optional[str]], list[Mapping[str, Any]]] = {}
    for record in samples:
        if is_usable(record):
            groups.setdefault(record_key(record), []).append(record)
    result = []
    for key in sorted(groups, key=_group_sort_key):
        activity_class, tool, host_key = key
        kept, excluded = split_by_outcome(groups[key], include_unsuccessful=include_unsuccessful)
        summary = {
            "activity_class": activity_class,
            "tool": tool,
            "host_key": host_key,
            "include_unsuccessful": include_unsuccessful,
        }
        summary.update(summarize_records(kept, excluded))
        result.append(summary)
    return result


# ---------------------------------------------------------------------------
# Estimate with explicit fallback
# ---------------------------------------------------------------------------

def _host_of(record: Mapping[str, Any]) -> Optional[str]:
    return _text_or_none(record.get("host_key"))


def _tool_of(record: Mapping[str, Any]) -> Optional[str]:
    return _text_or_none(record.get("tool"))


def _pick_other_host(records: Sequence[Mapping[str, Any]]) -> Optional[str]:
    """The single other host with most samples (ties: smallest key; None last)."""
    counts: dict[Optional[str], int] = {}
    for record in records:
        host = _host_of(record)
        counts[host] = counts.get(host, 0) + 1
    return min(counts, key=lambda host: (-counts[host], _sort_key(host)))


def _query_value(value: Any, name: str) -> Any:
    """ANY stays ANY; a str is matched exactly ("" means unknown, as in record_key); None = unknown."""
    if value is ANY or value is None:
        return value
    if not isinstance(value, str):
        raise TypeError(f"{name} must be a str, None (unknown) or ANY, not {type(value).__name__}")
    return _text_or_none(value)


def estimate(
    samples: Iterable[Any],
    activity_class: str,
    tool: Any = ANY,
    host_key: Any = ANY,
    *,
    include_unsuccessful: bool = False,
) -> dict[str, Any]:
    """Estimate the consumption of ``activity_class`` from the most specific data.

    ``tool`` and ``host_key`` take a str (matched exactly), None (matches the
    records whose value is unknown, the same group summarize reports as None)
    or ANY, the default, which leaves the dimension unconstrained.

    Search order over the runs kept by split_by_outcome (the first step with
    at least one record wins):

      1. exact_key            same activity_class, tool and host_key. When an
         or pooled_key        ANY dimension spans more than one value in the
                              selected records, the basis is pooled_key and
                              "pooled" names the dimension (e.g. several hosts
                              mixed): that is an estimate, not a measurement
                              of one key.
      2. fallback_broader_key same host_key, any tool (only when tool is not ANY)
      3. other_host           same tool, a different host_key (only when
                              host_key is not ANY; with host_key None, every
                              known host is a different host)
      4. other_host           any tool, a different host_key (neither is ANY);
                              "dropped" lists both dimensions

    For other_host the records come from ONE other host: the one with most
    kept samples (ties: smallest host_key; an unknown host_key goes last), so
    hardware is never mixed. When nothing matches, the basis is "no_samples",
    provenance "unknown" and every statistic is None (never zero).

    provenance is "measured" for exact_key, "estimated" for pooled_key, a
    broader key or another host, "unknown" for no_samples. "excluded" counts
    the failed and timed-out runs that matched the chosen step (for
    no_samples, the exact key) but were left out of the statistics.
    """
    tool = _query_value(tool, "tool")
    host_key = _query_value(host_key, "host_key")
    same_class = [r for r in samples if is_usable(r) and r["activity_class"] == activity_class]
    kept, excluded = split_by_outcome(same_class, include_unsuccessful=include_unsuccessful)

    def tool_ok(record: Mapping[str, Any]) -> bool:
        return tool is ANY or _tool_of(record) == tool

    def host_ok(record: Mapping[str, Any]) -> bool:
        return host_key is ANY or _host_of(record) == host_key

    def exact_ok(record: Mapping[str, Any]) -> bool:
        return tool_ok(record) and host_ok(record)

    def choose() -> tuple[Callable[[Mapping[str, Any]], bool], str, list[str]]:
        if any(exact_ok(r) for r in kept):
            return exact_ok, BASIS_EXACT, []
        if tool is not ANY and any(host_ok(r) for r in kept):
            return host_ok, BASIS_BROADER, ["tool"]
        if host_key is not ANY:
            elsewhere = [r for r in kept if not host_ok(r)]
            same_tool = [r for r in elsewhere if tool_ok(r)]
            if same_tool:
                best = _pick_other_host(same_tool)
                return (lambda r: _host_of(r) == best and tool_ok(r)), BASIS_OTHER_HOST, ["host_key"]
            if tool is not ANY and elsewhere:
                best = _pick_other_host(elsewhere)
                return (lambda r: _host_of(r) == best), BASIS_OTHER_HOST, ["tool", "host_key"]
        return exact_ok, BASIS_NO_SAMPLES, []

    predicate, basis, dropped = choose()
    selected = [r for r in kept if predicate(r)]
    excluded_here = [r for r in excluded if predicate(r)]

    used_tools = sorted({_tool_of(r) for r in selected}, key=_sort_key)
    used_hosts = sorted({_host_of(r) for r in selected}, key=_sort_key)
    pooled = [
        name
        for name, wanted, used in (("tool", tool, used_tools), ("host_key", host_key, used_hosts))
        if wanted is ANY and len(used) > 1
    ]
    if basis == BASIS_EXACT and pooled:
        basis = BASIS_POOLED

    summary = summarize_records(selected, excluded_here)
    summary.pop("provenance")
    result: dict[str, Any] = {
        "schema": SCHEMA,
        "activity_class": activity_class,
        "tool": None if tool is ANY else tool,
        "host_key": None if host_key is ANY else host_key,
        "unconstrained": [name for name, wanted in (("tool", tool), ("host_key", host_key)) if wanted is ANY],
        "basis": basis,
        "dropped": dropped,
        "pooled": pooled,
        "provenance": {BASIS_EXACT: "measured", BASIS_NO_SAMPLES: "unknown"}.get(basis, "estimated"),
        "used_tools": used_tools,
        "used_host_keys": used_hosts,
        "include_unsuccessful": include_unsuccessful,
    }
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
