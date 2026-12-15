"""CORRECTIO NEW-04: rules for the prototype telemetry batcher (prototypes/telemetry_batcher.py)."""
import sqlite3
import subprocess
import sys
import tempfile
import textwrap
import time
from pathlib import Path

PROTO = Path(__file__).resolve().parents[1] / "prototypes"
sys.path.insert(0, str(PROTO))

from ai_coordinator.storage import Store  # noqa: E402
from telemetry_batcher import TelemetryBatcher  # noqa: E402


def _count(root, like="%"):
    con = sqlite3.connect(f"file:{root / 'coordination.sqlite'}?mode=ro", uri=True)
    try:
        return con.execute("SELECT COUNT(*) FROM cognitive_telemetry WHERE run_id LIKE ?", (like,)).fetchone()[0]
    finally:
        con.close()


def _store(tmp):
    root = Path(tmp) / "d"; proj = Path(tmp) / "p"; proj.mkdir()
    s = Store(root)
    return s, s.new(proj, "t")["id"]


def test_lone_record_becomes_durable_after_max_delay():
    with tempfile.TemporaryDirectory() as tmp:
        s, tid = _store(tmp)
        b = TelemetryBatcher(s, max_batch=64, max_delay=0.1)
        b.submit({"task_id": tid, "run_id": "lone"})
        deadline = time.monotonic() + 2.0
        while _count(s.root) == 0 and time.monotonic() < deadline:
            time.sleep(0.01)
        assert _count(s.root) == 1, b.stats()
        b.close()


def test_transient_failures_lose_nothing_and_hard_failures_spill_then_recover():
    with tempfile.TemporaryDirectory() as tmp:
        s, tid = _store(tmp)
        fails = {"n": 3}

        def flaky(batch):
            if fails["n"]:
                fails["n"] -= 1
                raise OSError("synthetic")
            with s.transaction():
                for r in batch:
                    s.record_cognitive_telemetry(r)

        b = TelemetryBatcher(s, max_batch=16, max_delay=0.02, max_retries=5, persist=flaky)
        for i in range(100):
            b.submit({"task_id": tid, "run_id": f"t{i}"})
        assert b.close()["persisted"] == 100
        spool = Path(tmp) / "spool.jsonl"

        def broken(batch):
            raise OSError("synthetic")

        b = TelemetryBatcher(s, max_batch=16, max_delay=0.02, max_retries=1, persist=broken, spool_path=spool)
        for i in range(40):
            b.submit({"task_id": tid, "run_id": f"h{i}"})
        assert b.close()["spilled"] == 40
        assert TelemetryBatcher(s, spool_path=spool).recover_spool() == 40
        assert _count(s.root, "h%") == 40


def test_critical_records_survive_abrupt_exit():
    child = textwrap.dedent(f"""
        import os, sys; sys.path.insert(0, {str(PROTO)!r})
        from pathlib import Path
        from ai_coordinator.storage import Store
        from telemetry_batcher import TelemetryBatcher
        s = Store(Path(sys.argv[1])); b = TelemetryBatcher(s, max_batch=512, max_delay=30)
        for i in range(200):
            b.submit({{"task_id": sys.argv[2], "run_id": f"o{{i}}"}})
            if i % 10 == 0:
                b.submit({{"task_id": sys.argv[2], "run_id": f"c{{i}}"}}, kind="authorization")
        os._exit(0)
    """)
    with tempfile.TemporaryDirectory() as tmp:
        s, tid = _store(tmp)
        root = s.root
        s.db.close()
        subprocess.run([sys.executable, "-c", child, str(root), tid], check=True, timeout=60)
        assert _count(root, "c%") == 20


def test_backpressure_never_blocks_and_accounts_every_record():
    with tempfile.TemporaryDirectory() as tmp:
        s, tid = _store(tmp)

        def slow(batch):
            time.sleep(0.05)
            with s.transaction():
                for r in batch:
                    s.record_cognitive_telemetry(r)

        b = TelemetryBatcher(s, max_batch=8, max_delay=0.01, max_pending=20, persist=slow)
        worst = 0.0
        for i in range(500):
            a = time.perf_counter(); b.submit({"task_id": tid, "run_id": f"b{i}"}); worst = max(worst, time.perf_counter() - a)
        st = b.close()
        assert worst < 0.02
        assert st.get("persisted", 0) + st.get("dropped", 0) + st.get("spilled", 0) == 500
        assert st.get("dropped", 0) > 0
