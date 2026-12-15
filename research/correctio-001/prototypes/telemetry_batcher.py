"""CORRECTIO NEW-04 prototype: telemetry batcher for alpha.2's Store (lab only, not product).

Rules
- Only observational telemetry (CognitiveTelemetryRecord) is batched. Anything classed critical
  (security, authorization, budget, recovery) bypasses the batcher and is written synchronously.
- Flush when `max_batch` records are pending or the oldest pending record is `max_delay` old.
- One Store.transaction() per batch, reusing Store.record_cognitive_telemetry (re-entrant).
- Persistence failure: keep the batch, retry with backoff; after `max_retries`, spill to an
  fsync'ed JSONL spool that `recover_spool()` replays on next start (no silent loss).
- Backpressure: bounded queue. When full, the oldest discardable record is dropped and counted
  (`dropped`); callers never block on disk. Loss bound on abrupt kill: pending records only
  (<= max_pending), reported via `stats()`.
- close(): stop intake, flush within `close_deadline`, spill whatever remains.
"""
from __future__ import annotations

import collections
import json
import os
import threading
import time
from pathlib import Path
from typing import Any, Callable, Deque, Dict, List, Optional

CRITICAL_KINDS = frozenset({"security", "authorization", "budget", "recovery"})


class TelemetryBatcher:
    def __init__(self, store: Any, *, max_batch: int = 64, max_delay: float = 0.25, max_pending: int = 4096,
                 max_retries: int = 3, spool_path: Optional[Path] = None, close_deadline: float = 2.0,
                 persist: Optional[Callable[[List[Dict[str, Any]]], None]] = None):
        self.store = store
        self.max_batch, self.max_delay, self.max_pending = max_batch, max_delay, max_pending
        self.max_retries, self.close_deadline = max_retries, close_deadline
        self.spool_path = Path(spool_path) if spool_path else Path(store.root) / "telemetry_spool.jsonl"
        self._persist = persist or self._persist_batch
        self._q: Deque[tuple[float, Dict[str, Any]]] = collections.deque()
        self._cv = threading.Condition()
        self._closing = False
        self._counters = collections.Counter()
        self._thread = threading.Thread(target=self._loop, name="telemetry-batcher", daemon=True)
        self._thread.start()

    # intake -------------------------------------------------------------------------------
    def submit(self, record: Dict[str, Any], kind: str = "observational") -> None:
        if kind in CRITICAL_KINDS:
            # never batched, never dropped: synchronous durable write in the caller's thread
            self._persist([record]); self._counters["critical_sync"] += 1
            return
        with self._cv:
            if self._closing:
                raise RuntimeError("TelemetryBatcher fechado")
            if len(self._q) >= self.max_pending:
                self._q.popleft(); self._counters["dropped"] += 1
            self._q.append((time.monotonic(), record)); self._counters["accepted"] += 1
            # wake the worker on the first record (starts the max_delay clock) and on a full batch;
            # without the first case a lone record waits forever under sparse traffic
            if len(self._q) == 1 or len(self._q) >= self.max_batch:
                self._cv.notify()

    # worker -------------------------------------------------------------------------------
    def _take(self) -> List[Dict[str, Any]]:
        with self._cv:
            while True:
                if self._q:
                    age = time.monotonic() - self._q[0][0]
                    if len(self._q) >= self.max_batch or age >= self.max_delay or self._closing:
                        n = min(self.max_batch, len(self._q))
                        return [self._q.popleft()[1] for _ in range(n)]
                    self._cv.wait(self.max_delay - age)
                elif self._closing:
                    return []
                else:
                    self._cv.wait()

    def _loop(self) -> None:
        while True:
            batch = self._take()
            if not batch:
                return
            self._flush(batch)

    def _flush(self, batch: List[Dict[str, Any]]) -> None:
        delay = 0.01
        for attempt in range(self.max_retries + 1):
            try:
                self._persist(batch)
                self._counters["persisted"] += len(batch); self._counters["batches"] += 1
                return
            except Exception:  # noqa: BLE001 - observational path must not raise into callers
                self._counters["persist_errors"] += 1
                if attempt < self.max_retries:
                    time.sleep(delay); delay *= 2
        self._spill(batch)

    def _persist_batch(self, batch: List[Dict[str, Any]]) -> None:
        with self.store.transaction():
            for rec in batch:
                self.store.record_cognitive_telemetry(rec)

    def _spill(self, batch: List[Dict[str, Any]]) -> None:
        with open(self.spool_path, "a", encoding="utf-8") as fh:
            for rec in batch:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            fh.flush(); os.fsync(fh.fileno())
        self._counters["spilled"] += len(batch)

    # lifecycle ----------------------------------------------------------------------------
    def recover_spool(self) -> int:
        if not self.spool_path.exists():
            return 0
        work = self.spool_path.with_suffix(".recovering")
        os.replace(self.spool_path, work)
        rows = [json.loads(l) for l in work.read_text(encoding="utf-8").splitlines() if l.strip()]
        for i in range(0, len(rows), self.max_batch):
            self._persist(rows[i:i + self.max_batch])
        work.unlink()
        self._counters["recovered"] += len(rows)
        return len(rows)

    def close(self) -> Dict[str, int]:
        with self._cv:
            self._closing = True; self._cv.notify_all()
        self._thread.join(self.close_deadline)
        if self._thread.is_alive():
            with self._cv:
                rest = [r for _, r in self._q]; self._q.clear()
            if rest:
                self._spill(rest)
        return self.stats()

    def stats(self) -> Dict[str, int]:
        with self._cv:
            out = dict(self._counters); out["pending"] = len(self._q)
        return out
