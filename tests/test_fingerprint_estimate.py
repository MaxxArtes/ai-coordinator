from __future__ import annotations

import json
import math
from pathlib import Path
import random
import tempfile
import unittest

from ai_coordinator import fingerprint_estimate as fe


H1 = "Intel(R) Core(TM) i7-0000 CPU|8c|16GiB|win-10.0.22000"
H2 = "AMD Ryzen 0 0000|16c|32GiB|win-10.0.26100"
H3 = "Intel(R) Xeon(R) 0000|4c|8GiB|win-10.0.20348"


def sample(activity_class="git_read", tool="git", host_key=H1, **fields):
    record = {"activity_class": activity_class, "tool": tool, "host_key": host_key}
    record.update(fields)
    return record


class NearestRankTests(unittest.TestCase):
    def test_known_vectors(self):
        values = [15, 20, 35, 40, 50]
        self.assertEqual(fe.nearest_rank(values, 30), 20)
        self.assertEqual(fe.nearest_rank(values, 40), 20)
        self.assertEqual(fe.nearest_rank(values, 50), 35)
        self.assertEqual(fe.nearest_rank(values, 90), 50)
        self.assertEqual(fe.nearest_rank(values, 100), 50)
        ten = list(range(1, 11))
        self.assertEqual(fe.nearest_rank(ten, 50), 5)
        self.assertEqual(fe.nearest_rank(ten, 90), 9)
        # Integer rank arithmetic: ceil(0.9 * 70) is exactly 63.
        self.assertEqual(fe.nearest_rank(list(range(1, 71)), 90), 63)
        self.assertEqual(fe.nearest_rank([7.5], 50), 7.5)
        self.assertEqual(fe.nearest_rank([7.5], 90), 7.5)

    def test_even_count_median_is_lower_middle_and_observed(self):
        self.assertEqual(fe.nearest_rank([4, 1, 3, 2], 50), 2)
        self.assertEqual(fe.nearest_rank([0.25, 0.75], 50), 0.25)

    def test_unsorted_input_and_empty(self):
        self.assertEqual(fe.nearest_rank([50, 15, 40, 20, 35], 50), 35)
        self.assertIsNone(fe.nearest_rank([], 50))

    def test_percentile_must_be_integer_in_range(self):
        for bad in (0, 101, -5, 50.0, True):
            with self.assertRaises(ValueError):
                fe.nearest_rank([1, 2, 3], bad)


class MetricStatsTests(unittest.TestCase):
    def test_median_p90_min_max_on_known_vector(self):
        records = [sample(duration_s=value) for value in (0.9, 0.1, 0.5, 0.3, 0.7, 0.2, 0.8, 0.4, 0.6, 1.0)]
        stats = fe.metric_stats(records, "duration_s")
        self.assertEqual(stats["unit"], "s")
        self.assertEqual(stats["n_known"], 10)
        self.assertEqual(stats["median"], 0.5)
        self.assertEqual(stats["p90"], 0.9)
        self.assertEqual(stats["min"], 0.1)
        self.assertEqual(stats["max"], 1.0)
        self.assertEqual(stats["confidence"], "high")

    def test_none_and_missing_are_excluded_and_counted(self):
        records = [
            sample(cpu_user_s=0.5),
            sample(cpu_user_s=None),
            sample(cpu_user_s=0.1),
            sample(),  # field missing
            sample(cpu_user_s=0.3),
        ]
        stats = fe.metric_stats(records, "cpu_user_s")
        self.assertEqual((stats["n_known"], stats["n_unknown"], stats["n_invalid"]), (3, 2, 0))
        self.assertEqual((stats["median"], stats["p90"], stats["min"], stats["max"]), (0.3, 0.5, 0.1, 0.5))
        self.assertEqual(stats["confidence"], "medium")

    def test_invalid_values_are_excluded_and_counted(self):
        records = [
            sample(read_bytes=-1),
            sample(read_bytes="1024"),
            sample(read_bytes=True),
            sample(read_bytes=math.nan),
            sample(read_bytes=math.inf),
            sample(read_bytes=4096),
        ]
        stats = fe.metric_stats(records, "read_bytes")
        self.assertEqual((stats["n_known"], stats["n_unknown"], stats["n_invalid"]), (1, 0, 5))
        self.assertEqual(stats["median"], 4096)
        self.assertEqual(stats["unit"], "bytes")

    def test_all_unknown_never_becomes_zero(self):
        records = [sample(peak_job_memory_bytes=None), sample()]
        stats = fe.metric_stats(records, "peak_job_memory_bytes")
        self.assertEqual(stats["n_known"], 0)
        self.assertEqual(stats["n_unknown"], 2)
        for name in ("median", "p90", "min", "max", "confidence"):
            self.assertIsNone(stats[name], name)

    def test_int_too_large_for_a_float_is_invalid_not_an_error(self):
        huge = 10**400
        records = [sample(duration_s=huge), sample(duration_s=0.5), sample(cpu_user_s=huge, cpu_kernel_s=0.1)]
        stats = fe.metric_stats(records, "duration_s")
        self.assertEqual((stats["n_known"], stats["n_unknown"], stats["n_invalid"]), (1, 1, 1))
        self.assertEqual(stats["median"], 0.5)
        cpu = fe.metric_stats(records, fe.DERIVED_CPU)
        self.assertEqual((cpu["n_known"], cpu["n_invalid"]), (0, 1))
        # Two finite floats whose sum overflows to infinity make cpu_s invalid too.
        overflow = fe.metric_stats([sample(cpu_user_s=1.7e308, cpu_kernel_s=1.7e308)], fe.DERIVED_CPU)
        self.assertEqual((overflow["n_known"], overflow["n_invalid"]), (0, 1))
        (summary,) = fe.summarize(records)
        self.assertEqual(summary["metrics"]["duration_s"]["n_invalid"], 1)
        self.assertEqual(fe.estimate(records, "git_read", tool="git", host_key=H1)["metrics"]["duration_s"]["n_invalid"], 1)

    def test_negative_zero_is_reported_as_zero_whatever_the_order(self):
        values = [0.0, -0.0, 1.0]
        outputs = set()
        for ordered in (values, list(reversed(values)), [-0.0, 1.0, 0.0]):
            stats = fe.metric_stats([sample(duration_s=v) for v in ordered], "duration_s")
            outputs.add(json.dumps(stats, sort_keys=True))
            self.assertEqual(math.copysign(1.0, stats["min"]), 1.0)
            self.assertEqual(math.copysign(1.0, stats["median"]), 1.0)
        self.assertEqual(len(outputs), 1)

    def test_real_zero_is_kept_as_measured(self):
        stats = fe.metric_stats([sample(write_bytes=0), sample(write_bytes=0)], "write_bytes")
        self.assertEqual((stats["n_known"], stats["median"], stats["max"]), (2, 0, 0))

    def test_derived_cpu_needs_both_parts(self):
        records = [
            sample(cpu_user_s=0.1, cpu_kernel_s=0.2),
            sample(cpu_user_s=0.5, cpu_kernel_s=None),
            sample(cpu_user_s=-1.0, cpu_kernel_s=0.2),
        ]
        stats = fe.metric_stats(records, fe.DERIVED_CPU)
        self.assertEqual((stats["n_known"], stats["n_unknown"], stats["n_invalid"]), (1, 1, 1))
        self.assertEqual(stats["median"], 0.3)


class ConfidenceTests(unittest.TestCase):
    def test_tiers(self):
        self.assertEqual([fe.confidence_tier(n) for n in (0, 1, 2)], ["low"] * 3)
        self.assertEqual([fe.confidence_tier(n) for n in (3, 5, 9)], ["medium"] * 3)
        self.assertEqual([fe.confidence_tier(n) for n in (10, 11, 500)], ["high"] * 3)
        self.assertIn("proposal", fe.CONFIDENCE_RULE)

    def test_group_tier_uses_n_and_metric_tier_uses_n_known(self):
        records = [sample(duration_s=0.1 * i, cpu_user_s=(0.01 if i < 2 else None)) for i in range(10)]
        (summary,) = fe.summarize(records)
        self.assertEqual(summary["n"], 10)
        self.assertEqual(summary["confidence"], "high")
        self.assertEqual(summary["metrics"]["duration_s"]["confidence"], "high")
        self.assertEqual(summary["metrics"]["cpu_user_s"]["n_known"], 2)
        self.assertEqual(summary["metrics"]["cpu_user_s"]["confidence"], "low")
        summaries = fe.summarize(records[:3])
        self.assertEqual(summaries[0]["confidence"], "medium")
        self.assertEqual(fe.summarize(records[:2])[0]["confidence"], "low")


class SummarizeTests(unittest.TestCase):
    def test_groups_by_activity_tool_host_and_reports_stage_version(self):
        records = [
            sample(stage="warm", version="abc123", duration_s=0.2),
            sample(stage="cold", version="def456", duration_s=0.4),
            sample(host_key=H2, duration_s=0.1),
            sample(activity_class="python_startup", tool="python", duration_s=0.05),
        ]
        summaries = fe.summarize(records)
        keys = [(s["activity_class"], s["tool"], s["host_key"]) for s in summaries]
        self.assertEqual(keys, sorted(keys))
        self.assertEqual(len(summaries), 3)
        git_h1 = next(s for s in summaries if s["activity_class"] == "git_read" and s["host_key"] == H1)
        self.assertEqual(git_h1["n"], 2)
        self.assertEqual(git_h1["stages"], ["cold", "warm"])
        self.assertEqual(git_h1["versions"], ["abc123", "def456"])
        self.assertEqual(git_h1["provenance"], "measured")
        self.assertEqual(git_h1["percentile_method"], "nearest_rank")
        self.assertEqual(set(git_h1["metrics"]), set(fe.METRICS))

    def test_first_last_observed_compare_instants_not_strings(self):
        records = [
            sample(observed_at="2026-12-02T01:00:00-04:00"),  # 05:00Z
            sample(observed_at="2026-12-02T04:30:00+00:00"),  # 04:30Z, lexically larger
            sample(observed_at="2026-12-02T03:00:00"),  # naive: ambiguous
            sample(observed_at="not a date"),
            sample(),
        ]
        (summary,) = fe.summarize(records)
        self.assertEqual(summary["first_observed"], "2026-12-02T04:30:00+00:00")
        self.assertEqual(summary["last_observed"], "2026-12-02T01:00:00-04:00")
        self.assertEqual(summary["n_observed_at_unknown"], 3)

    def test_unusable_records_are_skipped_and_counted(self):
        records = [sample(duration_s=1.0), "garbage", 42, {"tool": "git"}, {"activity_class": ""}, None]
        self.assertEqual(fe.unusable_count(records), 5)
        (summary,) = fe.summarize(records)
        self.assertEqual(summary["n"], 1)

    def test_missing_tool_and_host_are_their_own_unknown_key(self):
        records = [sample(tool=None, host_key=None, duration_s=1.0), sample(duration_s=2.0)]
        summaries = fe.summarize(records)
        self.assertEqual([(s["tool"], s["host_key"]) for s in summaries], [("git", H1), (None, None)])


class EstimateFallbackTests(unittest.TestCase):
    def test_exact_key(self):
        records = [sample(duration_s=0.2), sample(duration_s=0.4), sample(host_key=H2, duration_s=9.0)]
        result = fe.estimate(records, "git_read", tool="git", host_key=H1)
        self.assertEqual(result["basis"], fe.BASIS_EXACT)
        self.assertEqual(result["provenance"], "measured")
        self.assertEqual(result["dropped"], [])
        self.assertEqual(result["used_host_keys"], [H1])
        self.assertEqual(result["n"], 2)
        self.assertEqual(result["metrics"]["duration_s"]["max"], 0.4)

    def test_broader_key_on_same_host_comes_before_other_host(self):
        records = [
            sample(tool="libgit2", duration_s=0.3),
            sample(host_key=H2, duration_s=9.0),
        ]
        result = fe.estimate(records, "git_read", tool="git", host_key=H1)
        self.assertEqual(result["basis"], fe.BASIS_BROADER)
        self.assertEqual(result["dropped"], ["tool"])
        self.assertEqual(result["provenance"], "estimated")
        self.assertEqual(result["used_tools"], ["libgit2"])
        self.assertEqual(result["used_host_keys"], [H1])

    def test_other_host_same_tool_is_labelled(self):
        records = [sample(host_key=H2, duration_s=9.0), sample(host_key=H2, tool="libgit2", duration_s=1.0)]
        result = fe.estimate(records, "git_read", tool="git", host_key=H1)
        self.assertEqual(result["basis"], fe.BASIS_OTHER_HOST)
        self.assertEqual(result["dropped"], ["host_key"])
        self.assertEqual(result["provenance"], "estimated")
        self.assertEqual(result["used_host_keys"], [H2])
        self.assertEqual(result["used_tools"], ["git"])
        self.assertEqual(result["metrics"]["duration_s"]["median"], 9.0)

    def test_other_host_any_tool_drops_both(self):
        records = [sample(host_key=H2, tool="libgit2", duration_s=1.0)]
        result = fe.estimate(records, "git_read", tool="git", host_key=H1)
        self.assertEqual(result["basis"], fe.BASIS_OTHER_HOST)
        self.assertEqual(result["dropped"], ["tool", "host_key"])

    def test_other_host_never_mixes_hosts(self):
        records = [sample(host_key=H2, duration_s=1.0)] * 2 + [sample(host_key=H3, duration_s=5.0)] * 3
        result = fe.estimate(records, "git_read", tool="git", host_key=H1)
        self.assertEqual(result["used_host_keys"], [H3])
        self.assertEqual(result["n"], 3)
        tie = [sample(host_key=H3, duration_s=5.0), sample(host_key=H2, duration_s=1.0)]
        self.assertEqual(fe.estimate(tie, "git_read", tool="git", host_key=H1)["used_host_keys"], [min(H2, H3)])
        unknown_host = [sample(host_key=None, duration_s=5.0), sample(host_key=H2, duration_s=1.0)]
        self.assertEqual(fe.estimate(unknown_host, "git_read", tool="git", host_key=H1)["used_host_keys"], [H2])

    def test_a_different_host_is_never_used_without_other_host_basis(self):
        records = [sample(host_key=H2, duration_s=1.0), sample(host_key=H2, tool="libgit2", duration_s=2.0)]
        for tool in ("git", "libgit2", "unknown-tool", None):
            result = fe.estimate(records, "git_read", tool=tool, host_key=H1)
            self.assertNotIn(H1, result["used_host_keys"])
            self.assertEqual(result["basis"], fe.BASIS_OTHER_HOST, tool)

    def test_no_samples_returns_none_values(self):
        records = [sample(duration_s=1.0)]
        result = fe.estimate(records, "sqlite_query", tool="python-sqlite3", host_key=H1)
        self.assertEqual(result["basis"], fe.BASIS_NO_SAMPLES)
        self.assertEqual(result["provenance"], "unknown")
        self.assertEqual(result["n"], 0)
        self.assertIsNone(result["confidence"])
        self.assertEqual(set(result["metrics"]), set(fe.METRICS))
        for metric, stats in result["metrics"].items():
            self.assertEqual(stats["n_known"], 0, metric)
            for name in ("median", "p90", "min", "max", "confidence"):
                self.assertIsNone(stats[name], f"{metric}.{name}")
        self.assertEqual(fe.estimate([], "git_read")["basis"], fe.BASIS_NO_SAMPLES)

    def test_unconstrained_tool_and_host_pool_and_list_what_was_used(self):
        records = [sample(duration_s=1.0), sample(host_key=H2, tool="libgit2", duration_s=3.0)]
        result = fe.estimate(records, "git_read")
        self.assertEqual(result["basis"], fe.BASIS_EXACT)
        self.assertEqual(result["n"], 2)
        self.assertEqual(result["used_host_keys"], sorted([H1, H2]))
        self.assertEqual(result["used_tools"], ["git", "libgit2"])


class JsonlTests(unittest.TestCase):
    def test_corrupt_lines_are_counted_and_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "samples.jsonl"
            good = [sample(duration_s=0.1), sample(duration_s=0.2)]
            with open(path, "wb") as handle:
                handle.write((json.dumps(good[0]) + "\n").encode("utf-8"))
                handle.write(b"{not json\n")
                handle.write(b"[1, 2, 3]\n")
                handle.write(b"\xff\xfe\x00broken utf8\n")
                handle.write(b"\n")
                handle.write(b'{"activity_class": "git_read", "duration_s": 0.\n')
                handle.write((json.dumps(good[1]) + "\r\n").encode("utf-8"))
            records, stats = fe.load_jsonl(path)
            self.assertEqual(records, good)
            self.assertEqual(stats, {"lines": 7, "records": 2, "blank": 1, "corrupt": 4})

    def test_dump_round_trip_uses_lf_and_appends(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "out.jsonl"
            self.assertEqual(fe.dump_jsonl(path, [sample(duration_s=0.1)]), 1)
            self.assertEqual(fe.dump_jsonl(path, [sample(duration_s=0.2, tool="git é")]), 1)
            raw = path.read_bytes()
            self.assertNotIn(b"\r\n", raw)
            records, stats = fe.load_jsonl(path)
            self.assertEqual(stats["corrupt"], 0)
            self.assertEqual([r["duration_s"] for r in records], [0.1, 0.2])
            self.assertEqual(records[1]["tool"], "git é")
            fe.dump_jsonl(path, [sample()], append=False)
            self.assertEqual(len(fe.load_jsonl(path)[0]), 1)

    def test_dump_refuses_nan_without_partial_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "out.jsonl"
            fe.dump_jsonl(path, [sample(duration_s=0.1)])
            before = path.read_bytes()
            with self.assertRaises(ValueError):
                fe.dump_jsonl(path, [sample(duration_s=0.2), sample(duration_s=math.nan)])
            self.assertEqual(path.read_bytes(), before)
            # A lone surrogate loads from JSON but cannot be written as UTF-8: still all or nothing.
            source = Path(tmp) / "in.jsonl"
            source.write_bytes(b'{"activity_class": "git_read", "tool": "\\ud800"}\n')
            (surrogate,), stats = fe.load_jsonl(source)
            self.assertEqual(stats["corrupt"], 0)
            with self.assertRaises(UnicodeEncodeError):
                fe.dump_jsonl(path, [sample(duration_s=0.2), surrogate])
            self.assertEqual(path.read_bytes(), before)
            with self.assertRaises(UnicodeEncodeError):
                fe.dump_jsonl(path, [sample(duration_s=0.2), surrogate], append=False)
            self.assertEqual(path.read_bytes(), before)

    def test_utf8_bom_at_the_start_of_the_file_is_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "samples.jsonl"
            good = [sample(duration_s=0.1), sample(duration_s=0.2)]
            path.write_bytes(b"\xef\xbb\xbf" + "".join(json.dumps(r) + "\r\n" for r in good).encode("utf-8"))
            records, stats = fe.load_jsonl(path)
            self.assertEqual(records, good)
            self.assertEqual(stats, {"lines": 2, "records": 2, "blank": 0, "corrupt": 0})
            # Only the file start is a byte order mark; one in the middle is still a corrupt line.
            path.write_bytes(json.dumps(good[0]).encode("utf-8") + b"\n\xef\xbb\xbf" + json.dumps(good[1]).encode("utf-8") + b"\n")
            self.assertEqual(fe.load_jsonl(path)[1]["corrupt"], 1)

    def test_huge_integer_line_is_loaded_and_counted_as_invalid(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "samples.jsonl"
            path.write_bytes(
                (json.dumps(sample(duration_s=0.1)) + "\n").encode("utf-8")
                + b'{"activity_class": "git_read", "tool": "git", "host_key": "' + H1.encode("utf-8")
                + b'", "duration_s": 1' + b"0" * 400 + b"}\n"
            )
            records, stats = fe.load_jsonl(path)
            self.assertEqual(stats["corrupt"], 0)
            (summary,) = fe.summarize(records)
            self.assertEqual(summary["metrics"]["duration_s"]["n_invalid"], 1)
            self.assertEqual(summary["metrics"]["duration_s"]["median"], 0.1)


class DeterminismTests(unittest.TestCase):
    def _records(self):
        records = []
        for i in range(12):
            records.append(
                sample(
                    host_key=(H1, H2)[i % 2],
                    tool=("git", "libgit2", None)[i % 3],
                    stage=("a", "b", None)[i % 3],
                    version=("v1", "v2")[i % 2],
                    observed_at=f"2026-12-02T0{i % 10}:00:00-04:00",
                    duration_s=(i * 7) % 5 / 10,
                    cpu_user_s=None if i % 4 == 0 else i / 100,
                    cpu_kernel_s=i / 1000,
                    total_processes=1 if i % 2 else 1.0,
                )
            )
        records.append(sample(activity_class="python_startup", tool="python"))
        records.append("garbage")
        return records

    def test_summarize_and_estimate_are_order_independent(self):
        base = self._records()
        expected_summary = json.dumps(fe.summarize(base), sort_keys=True)
        expected_estimate = json.dumps(fe.estimate(base, "git_read", tool="git", host_key=H3), sort_keys=True)
        rng = random.Random(4053)
        for _ in range(25):
            shuffled = list(base)
            rng.shuffle(shuffled)
            self.assertEqual(json.dumps(fe.summarize(shuffled), sort_keys=True), expected_summary)
            self.assertEqual(
                json.dumps(fe.estimate(shuffled, "git_read", tool="git", host_key=H3), sort_keys=True),
                expected_estimate,
            )

    def test_same_input_same_output(self):
        base = self._records()
        self.assertEqual(fe.summarize(base), fe.summarize(list(base)))


if __name__ == "__main__":
    unittest.main()
