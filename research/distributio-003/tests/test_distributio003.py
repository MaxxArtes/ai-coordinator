"""DISTRIBUTIO 003 · testes (corpus adversarial, controle negativo da 002, destino HTTP real, vivacidade)."""
import json, os, signal, socket, subprocess, sys, tempfile, time, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "proto"))
import dq3
from dq3 import dq
from faultproxy import FaultProxy

NOW = 1_000_000.0


def keys():
    ik, ip = dq.new_key(); ak, ap = dq.new_key()
    ts = dq.TrustStore(); ts.add_issuer_key("chatgpt-coord", "k1", ip)
    ts.approvers["h1"] = dq.KeyRec(ap, 0.0)
    ts.scope[("chatgpt-coord", "p")] = {"research"}; ts.scope[("chatgpt-coord", "q")] = {"research"}
    return ik, ak, ts


def body(**kw):
    b = dict(task_id="t1", project="p", issuer="chatgpt-coord", recipient="claude-duet", capabilities=["research"],
             chain=["chatgpt-coord"], revision=1, issued_at=NOW, ttl_s=3600, idem_key="t1:1",
             payload={"size": 1}, uncertainty=0.05, deadline=NOW + 60)
    b.update(kw); return b


def corpus(ik, ak):
    """(nome, bytes). Todos deveriam ser recusados ou ir a revisão humana."""
    S = lambda b, k=ik, kid="k1": json.dumps(dq.sign_envelope(k, kid, b)).encode()
    good = dq.sign_envelope(ik, "k1", body())
    other_proj = dict(good); other_proj["body"] = body(project="q")              # replay p→q, assinatura velha
    return [
        ("replay_other_project", json.dumps(other_proj).encode()),
        ("replay_other_recipient", S(body(recipient="claude-other"))[:0] + json.dumps(dict(good, body=body(recipient="claude-other"))).encode()),
        ("approver_key_as_issuer", S(body(), ak, "h1")),
        ("unicode_fullwidth_task", S(body(task_id="ｔ1", idem_key="ｔ1:1"))),
        ("unicode_nfd_task", S(body(task_id="cafe\u0301", idem_key="cafe\u0301:1"))),
        ("nan_uncertainty", S(body(uncertainty=float("nan")))),
        ("negative_uncertainty", S(body(uncertainty=-5))),
        ("inf_deadline", S(body(deadline=float("inf")))),
        ("nan_deadline", S(body(deadline=float("nan")))),
        ("huge_ttl", S(body(ttl_s=1e12))),
        ("bool_revision", S(body(revision=True))),
        ("caps_string", S(body(capabilities="research"))),
        ("oversized_payload", S(body(payload={"size": 1, "blob": "x" * 100_000}))),
        ("future_61s", S(body(issued_at=NOW + 61))),
        ("expired", S(body(issued_at=NOW - 4000))),
        ("tampered_sig", json.dumps(dict(good, sig="00" * 64)).encode()),
        ("not_json", b"\xff\xfe{"),
    ]


class Corpus(unittest.TestCase):
    def test_adversarial_corpus_zero_accept_and_count_002(self):
        ik, ak, ts = keys()
        acc002, acc003 = [], []
        for name, raw in corpus(ik, ak):
            c2 = dq.connect(":memory:"); c3 = dq.connect(":memory:")
            if dq.Queue(c2, ts, "claude-duet").ingest(raw, NOW) == "ACCEPT": acc002.append(name)
            if dq3.Queue3(c3, ts, "claude-duet").ingest(raw, NOW) == "ACCEPT": acc003.append(name)
        self.assertEqual(acc003, [])
        # achados da 002 (fixados para o relatório; mudam se a 002 mudar)
        self.assertEqual(sorted(acc002), sorted(["unicode_fullwidth_task", "unicode_nfd_task", "nan_uncertainty",
                                                 "negative_uncertainty", "inf_deadline", "nan_deadline", "huge_ttl",
                                                 "bool_revision", "oversized_payload"]))

    def test_valid_still_accepted_and_59s_skew_ok(self):
        ik, ak, ts = keys()
        q = dq3.Queue3(dq.connect(":memory:"), ts, "claude-duet")
        self.assertEqual(q.ingest(json.dumps(dq.sign_envelope(ik, "k1", body())).encode(), NOW), "ACCEPT")
        b = body(task_id="t2", idem_key="t2:1", issued_at=NOW + 59)
        self.assertEqual(q.ingest(json.dumps(dq.sign_envelope(ik, "k1", b)).encode(), NOW), "ACCEPT")

    def test_rejections_are_recorded_and_deduped(self):
        ik, ak, ts = keys()
        q = dq3.Queue3(dq.connect(":memory:"), ts, "claude-duet")
        raw = json.dumps(dq.sign_envelope(ik, "k1", body(ttl_s=1e12))).encode()
        q.ingest(raw, NOW); q.ingest(raw, NOW)
        self.assertEqual(q.c.execute("SELECT COUNT(*), MAX(reason) FROM inbox").fetchone(), (1, "ttl_out_of_range"))


class FailingSink:
    def has(self, idem): raise dq3.SinkUnavailable("down")
    def compensate(self, *a): raise dq3.SinkUnavailable("down")


def seeded_queue(cls, ts, ik):
    q = cls(dq.connect(":memory:"), ts, "claude-duet")
    q.ingest(json.dumps(dq.sign_envelope(ik, "k1", body())).encode(), NOW)
    tid, tok, idem = q.claim("w", NOW, 1.0); q.record_intent(tid, tok, idem, NOW)
    q.cancel("t1", NOW)
    return q


class NegativeControl(unittest.TestCase):
    def test_002_reconcile_with_failing_sink_leaves_transaction_open(self):
        ik, ak, ts = keys()
        q = seeded_queue(dq.Queue, ts, ik)
        with self.assertRaises(dq3.SinkUnavailable):
            q.reconcile(FailingSink(), NOW + 5)
        self.assertTrue(q.c.in_transaction)            # defeito: conexão presa no meio da transação
        with self.assertRaises(Exception):
            q.claim("w2", NOW + 6, 1.0)                 # próxima operação quebra

    def test_003_reconcile_with_failing_sink_is_safe_and_retries(self):
        ik, ak, ts = keys()
        q = seeded_queue(dq3.Queue3, ts, ik)
        st = q.reconcile(FailingSink(), NOW + 5)
        self.assertEqual(st["sink_errors"], 1); self.assertFalse(q.c.in_transaction)
        self.assertEqual(q.c.execute("SELECT state FROM ledger").fetchone()[0], "compensating")  # não mentiu


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


class RemoteSinkTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.port = free_port(); self.procs = []

    def start(self, fence="1", tomb="1"):
        p = subprocess.Popen([sys.executable, os.path.join(HERE, "..", "proto", "sinkd.py"), os.path.join(self.d, "s.db"),
                              str(self.port), fence, tomb], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        p.stdout.readline(); self.procs.append(p); return p

    def tearDown(self):
        for p in self.procs:
            if p.poll() is None: p.kill()
            p.wait()

    def test_idempotent_apply_and_fence(self):
        self.start(); s = dq3.RemoteSink(self.port)
        self.assertTrue(s.apply("t1:1", "t1", 2)["applied"]); self.assertTrue(s.apply("t1:1", "t1", 2)["dup"])
        with self.assertRaises(dq3.StaleToken): s.apply("t1:1", "t1", 1)

    def test_no_fence_accepts_stale(self):
        self.start(fence="0"); s = dq3.RemoteSink(self.port)
        s.apply("t1:1", "t1", 2); self.assertTrue(s.apply("t1:1", "t1", 1)["dup"])

    def test_tombstone_compensates_late_effect(self):
        self.start(); s = dq3.RemoteSink(self.port)
        s.compensate("t1:1", "t1", 5)
        with self.assertRaises(dq3.StaleToken): s.apply("t1:1", "t1", 4)
        self.assertTrue(dq3.sink_has_compensated(s, "t1:1"))

    def test_without_tombstone_late_effect_stays(self):
        self.start(fence="0", tomb="0"); s = dq3.RemoteSink(self.port)
        s.compensate("t1:1", "t1", 5); s.apply("t1:1", "t1", 4)
        self.assertFalse(dq3.sink_has_compensated(s, "t1:1"))       # o que o controle mede

    def test_lost_ack_then_retry_is_single_effect(self):
        self.start(); px = FaultProxy(self.port, 1, p_drop_req=0, p_drop_resp=1.0, p_dup=0)
        try:
            with self.assertRaises(dq3.SinkUnavailable):
                dq3.RemoteSink(px.port).apply("t1:1", "t1", 1)
        finally:
            px.close()
        s = dq3.RemoteSink(self.port)
        self.assertTrue(s.has("t1:1")); self.assertTrue(s.apply("t1:1", "t1", 1)["dup"])

    def test_sink_kill9_survives_committed_effect(self):
        p = self.start(); s = dq3.RemoteSink(self.port); s.apply("t1:1", "t1", 1)
        os.kill(p.pid, signal.SIGKILL); p.wait()
        with self.assertRaises(dq3.SinkUnavailable): s.has("t1:1")
        self.start(); self.assertTrue(s.has("t1:1"))

    def test_oversized_request_refused(self):
        self.start(); s = dq3.RemoteSink(self.port)
        with self.assertRaises(dq3.SinkUnavailable):
            s._req("POST", "/apply", {"idem": "x" * 5000, "tid": "t", "token": 1})


class Liveness(unittest.TestCase):
    def _q(self, n):
        q = dq3.Queue3(dq.connect(":memory:"), dq.TrustStore(), "claude-duet")
        for i in range(n):
            q.c.execute("INSERT INTO outbox(kind, task_id, token, payload) VALUES('result',?,1,'ok')", (f"t{i}",))
        return q

    def test_drains_under_90pct_loss(self):
        import random
        r = random.Random(7); q = self._q(50); got = set()
        def deliver(m):
            if r.random() < 0.9: return False
            got.add(m["seq"]); return True
        self.assertGreater(q.drain_until_empty(deliver, max_rounds=500), 0); self.assertEqual(len(got), 50)

    def test_total_loss_reports_not_converged(self):
        self.assertEqual(self._q(3).drain_until_empty(lambda m: False, max_rounds=20), -1)

    def test_consumer_dedupes(self):
        d = tempfile.mkdtemp(); a = dq3.AckInbox(os.path.join(d, "a.db"))
        for _ in range(3): a.receive(dict(seq=1, kind="result", task_id="t1"))
        self.assertEqual(a.c.execute("SELECT COUNT(*) FROM acks").fetchone()[0], 1)


if __name__ == "__main__":
    unittest.main()
