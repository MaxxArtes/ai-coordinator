"""ADAPTATIO 002 tests: fallback, determinism, CPU guard (incl. the starvation defect found
here and its fix), calibration clamp, budget invariant fuzz, state recovery, rollback flag."""
import math, os, random, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "proto"))
from adaptive_dispatch import Task, Dispatcher, make_dispatcher, RATIO_MAX, RATIO_MIN  # noqa: E402

BAD = [None, float("nan"), float("inf"), -float("inf"), -1, 0, 1e12, "12", [], object()]


def T(i, proj="p0", arr=0.0, dl=100.0, est=5.0):
    return Task(i, proj, arr, dl, est)


class Fallback(unittest.TestCase):
    def test_invalid_estimates_fall_back(self):
        d = make_dispatcher("gov_rec")
        for k, v in enumerate(BAD):
            est, fb = d.calibrated(T(k, est=v))
            self.assertTrue(fb, v); self.assertEqual(est, d.fallback_est)
            d.key(T(k, est=v), 10.0)  # never raises
        self.assertEqual(sum(1 for e in d.events if e[0] == "fallback"), 2 * len(BAD))

    def test_predictor_raising_does_not_stop_dispatch(self):
        def boom(t):
            raise RuntimeError("down")
        d = make_dispatcher("gov_rec", predictor=boom)
        q = [T(i, dl=100 - i) for i in range(5)]
        self.assertEqual(d.pick_local(q, 0, 0).id, 4)  # falls back to plain EDF on raw deadline
        self.assertTrue(any(e[0] == "predictor_error" for e in d.events))

    def test_fallback_order_equals_rollback_order(self):
        rng = random.Random(3)
        q = [T(i, f"p{i % 3}", rng.uniform(0, 50), rng.uniform(60, 400), est=float("nan")) for i in range(200)]
        a = [t.id for t in make_dispatcher("gov_rec").order(q, 80)]
        b = [t.id for t in make_dispatcher("edf_a05").order(q, 80)]
        self.assertEqual(a, b)


class Determinism(unittest.TestCase):
    def test_order_independent_of_input_order(self):
        rng = random.Random(1)
        q = [T(i, f"p{i % 4}", float(rng.randint(0, 9)), float(rng.randint(50, 60)), rng.uniform(1, 90)) for i in range(300)]
        ref = [t.id for t in make_dispatcher("gov_rec").order(q, 20)]
        for s in range(30):
            q2 = q[:]; random.Random(s).shuffle(q2)
            self.assertEqual([t.id for t in make_dispatcher("gov_rec").order(q2, 20)], ref)

    def test_rollback_flag_is_plain_edf_aging(self):
        rng = random.Random(2)
        q = [T(i, "p", rng.uniform(0, 50), rng.uniform(60, 400), rng.uniform(1, 90)) for i in range(200)]
        got = [t.id for t in make_dispatcher("edf_a05").order(q, 70)]
        exp = [t.id for t in sorted(q, key=lambda t: (t.deadline - 0.5 * (70 - t.arrival), t.arrival, t.id))]
        self.assertEqual(got, exp)

    def test_unknown_policy_fails_closed(self):
        with self.assertRaises(ValueError):
            make_dispatcher("edf_a5")


class CpuGuard(unittest.TestCase):
    def test_heavy_blocked_light_taken(self):
        d = make_dispatcher("gov_rec", cpu_capacity=4)
        heavy, light = T(1, est=80, dl=10), T(2, est=5, dl=500)
        self.assertEqual(d.pick_local([heavy, light], 0, 3).id, 2)

    def test_heavy_runs_on_empty_cpu_even_above_cap(self):
        d = make_dispatcher("gov_rec", cpu_capacity=1)
        self.assertEqual(d.pick_local([T(1, est=80)], 0, 0).id, 1)

    def _stream(self, reserve_after, horizon=8000):
        """cap 2, 3 slots; a heavy task (weight 2) waits while light tasks (3 ticks each) arrive
        every 2 ticks (below the service rate, so no backlog). Returns the tick the heavy task started, or None."""
        d = make_dispatcher("gov_rec", cpu_capacity=2, reserve_after=reserve_after)
        heavy = T(0, est=80, arr=0, dl=5000)
        queue, running, nid = [heavy], [], 1
        for now in range(horizon):
            if now % 2 == 0:  # 0.5 arrivals per tick < 0.67 service rate: no backlog
                queue.append(T(nid, est=3, arr=now, dl=now + 30)); nid += 1
            running = [(tid, end, w) for tid, end, w in running if end > now]
            while len(running) < 3:
                load = sum(w for _, _, w in running)
                p = d.pick_local(queue, now, load)
                if p is None:
                    break
                queue.remove(p)
                if p.id == 0:
                    return now
                running.append((p.id, now + 3, d.weight(p)))
        return None

    def test_starvation_defect_without_reservation(self):
        # Defect found by ADAPTATIO 002: the 'empty CPU' rule alone lets a heavy task starve.
        self.assertIsNone(self._stream(reserve_after=None))

    def test_starvation_fixed_by_reservation(self):
        start = self._stream(reserve_after=1000)
        self.assertIsNotNone(start)
        # Aging puts the heavy task first in EDF order once 5000 - 0.5 t drops below the key of
        # the newest light tasks (about t + 30, i.e. t ~ 3300); from then on the reservation
        # drains the CPU within one light-task duration. Observed: 3291.
        self.assertGreaterEqual(start, 3200)
        self.assertLessEqual(start, 3400)


class Calibration(unittest.TestCase):
    def test_clamp_against_poisoning(self):
        d = make_dispatcher("gov_rec")
        for i in range(200):
            d.observe(T(i, "liar", est=1.0), actual=1e6)
        self.assertLessEqual(d.ratio["liar"], RATIO_MAX)
        for i in range(200):
            d.observe(T(i, "under", est=1e6), actual=1.0)
        self.assertGreaterEqual(d.ratio["under"], RATIO_MIN)
        self.assertTrue(any(e[0] == "needs_review" and e[1] == "liar" for e in d.events))

    def test_invalid_actual_ignored(self):
        d = make_dispatcher("gov_rec")
        for v in (float("nan"), -5, float("inf")):
            d.observe(T(1, "p", est=5), actual=v)
        self.assertNotIn("p", d.ratio)

    def test_implausible_deadline_not_believed(self):
        d = make_dispatcher("gov_rec")
        k = d.key(T(1, arr=0, dl=1, est=10), 0)
        self.assertGreaterEqual(k[0], 2 * 10 + 60)


class Budget(unittest.TestCase):
    def test_fuzz_never_admits_overrun(self):
        rng = random.Random(11)
        vals = [float("nan"), float("inf"), -1.0, 0.0, None]
        for _ in range(20000):
            spent = rng.uniform(0, 100); cost = rng.choice([rng.uniform(0, 5), float("nan"), -1.0])
            units = rng.choice([rng.uniform(0, 50)] * 4 + vals); bud = rng.choice([rng.uniform(0, 150), None])
            ok = Dispatcher.fits_budget(spent, cost, units, bud)
            if ok and bud is not None:
                self.assertTrue(units is not None and math.isfinite(units) and spent + cost * units <= bud)


class Recovery(unittest.TestCase):
    def test_state_roundtrip_and_sanitising(self):
        d = make_dispatcher("gov_rec")
        for i in range(10):
            d.observe(T(i, "a", est=5), actual=7)
        s = d.state()
        d2 = make_dispatcher("gov_rec"); d2.load_state(s)
        self.assertEqual(d2.ratio, d.ratio)
        d3 = make_dispatcher("gov_rec")
        d3.load_state({"ratio": {"x": "nan", "y": 1e9, "z": -3}, "usage": {"x": "nan", "y": -1, "z": 4}})
        self.assertEqual(d3.ratio, {"y": RATIO_MAX})
        self.assertEqual(d3.usage, {"z": 4.0})


if __name__ == "__main__":
    unittest.main()
