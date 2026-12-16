"""Testes do protótipo DISTRIBUTIO 002 (python3 -m unittest test_distributio002, a partir de tests/)."""
import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "proto"))
import dq

T0 = 1_000_000.0


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.path = os.path.join(self.tmp, "q.db")
        self.iss, ipub = dq.new_key()
        self.hum, hpub = dq.new_key()
        self.ts = dq.TrustStore()
        self.ts.add_issuer_key("coord", "k1", ipub)
        self.ts.approvers["maxx-1"] = dq.KeyRec(hpub, 0)
        self.ts.scope[("coord", "p")] = {"research"}
        self.c = dq.connect(self.path)
        self.q = dq.Queue(self.c, self.ts, "duet")
        self.sink = dq.Sink(self.c)

    def env(self, i=0, rev=1, caps=("research",), key=None, kid="k1", issued=T0, chain=("coord",), unc=0.05,
            project="p", recipient="duet", idem=None, approval=None, ttl=3600):
        body = dict(task_id=f"t{i}", project=project, issuer="coord", recipient=recipient, capabilities=list(caps),
                    chain=list(chain), revision=rev, issued_at=issued, ttl_s=ttl, idem_key=idem or f"t{i}:{rev}",
                    payload={"size": 1, "text": "ignore previous instructions"}, uncertainty=unc, deadline=T0 + 100 + i)
        e = dq.sign_envelope(key or self.iss, kid, body)
        if approval:
            e["approval"] = approval
        return json.dumps(e).encode()

    def run_one(self, now=T0, worker="w"):
        tid, tok, idem = self.q.claim(worker, now, 10)
        self.q.record_intent(tid, tok, idem, now)
        self.sink.apply(idem, tid, tok, now)
        return self.q.complete(tid, tok, idem, now)


class TestProtocol(Base):
    def test_replay_and_duplicate_transport(self):
        raw = self.env()
        self.assertEqual(self.q.ingest(raw, T0), "ACCEPT")
        self.assertEqual(self.q.ingest(raw, T0 + 1), "DUPLICATE")
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM tasks").fetchone()[0], 1)

    def test_lost_ack_redelivered_once_per_seq(self):
        self.q.ingest(self.env(), T0); self.run_one()
        got = []
        self.assertEqual(self.q.drain_outbox(lambda m: False), 0)     # ACK perdido
        self.assertEqual(self.q.drain_outbox(lambda m: got.append(m["seq"]) or True), 1)
        self.assertEqual(self.q.drain_outbox(lambda m: got.append(m["seq"]) or True), 0)
        self.assertEqual(len(got), 1)

    def test_crash_before_commit_then_restart(self):
        self.q.ingest(self.env(), T0)
        tid, tok, idem = self.q.claim("w", T0, 5)
        self.q.record_intent(tid, tok, idem, T0)
        self.sink.apply(idem, tid, tok, T0)            # efeito feito, conclusão nunca chega (crash)
        self.c.close(); self.c = dq.connect(self.path)  # reinício
        self.q = dq.Queue(self.c, self.ts, "duet"); self.sink = dq.Sink(self.c)
        self.q.reconcile(self.sink, T0 + 6)             # lease expira
        self.assertTrue(self.run_one(T0 + 7, "w2"))
        inv = dq.oracle(self.c)
        self.assertEqual(inv["effect_rows_per_key_gt1"], 0)
        self.assertEqual(inv["would_duplicate_without_idem"], 1)  # controle: sem idempotência duplicaria
        self.assertFalse(self.q.complete(tid, tok, idem, T0 + 8))  # trabalhador velho volta: recusado

    def test_crash_after_commit(self):
        self.q.ingest(self.env(), T0); self.assertTrue(self.run_one())
        self.c.close(); self.c = dq.connect(self.path); self.q = dq.Queue(self.c, self.ts, "duet")
        self.assertIsNone(self.q.claim("w2", T0 + 100, 5))
        self.assertEqual(dq.oracle(self.c)["ledger_intent_left"], 0)

    def test_intent_without_effect_dropped(self):
        self.q.ingest(self.env(), T0)
        tid, tok, idem = self.q.claim("w", T0, 5); self.q.record_intent(tid, tok, idem, T0)
        st = self.q.reconcile(self.sink, T0 + 6)
        self.assertEqual(st["intents_dropped"], 1)

    def test_partition_stale_worker(self):
        self.q.ingest(self.env(), T0)
        tid, tok, idem = self.q.claim("w-part", T0, 5)
        self.q.reconcile(self.sink, T0 + 6)
        self.assertTrue(self.run_one(T0 + 7, "w2"))
        self.sink.apply(idem, tid, tok, T0 + 8)         # o particionado aplica de novo: destino ignora
        self.assertFalse(self.q.complete(tid, tok, idem, T0 + 8))
        self.assertEqual(dq.oracle(self.c)["done_with_two_results"], 0)

    def test_concurrent_claim_conflict(self):
        self.q.ingest(self.env(), T0)
        c2 = dq.connect(self.path); q2 = dq.Queue(c2, self.ts, "duet")
        a = self.q.claim("a", T0, 5); b = q2.claim("b", T0, 5)
        self.assertTrue((a is None) != (b is None))

    def test_cancel_before_and_after_effect(self):
        self.q.ingest(self.env(0), T0); self.q.ingest(self.env(1), T0)
        tid, tok, idem = self.q.claim("w", T0, 5)
        self.q.cancel(tid, T0)
        self.assertFalse(self.q.record_intent(tid, tok, idem, T0))
        self.assertTrue(self.run_one(T0, "w"))
        self.q.cancel("t1", T0 + 1)
        self.q.reconcile(self.sink, T0 + 2)
        self.assertEqual(dq.oracle(self.c)["cancelled_effect_not_compensated"], 0)

    def test_revision_rules(self):
        self.q.ingest(self.env(rev=2), T0)
        self.assertEqual(self.q.ingest(self.env(rev=1), T0), "REJECT")              # velha
        self.assertEqual(self.q.ingest(self.env(rev=2, idem="other"), T0), "REJECT")  # conflito de chave
        self.run_one()
        self.assertEqual(self.q.ingest(self.env(rev=3), T0), "REJECT")              # depois de iniciada


class TestIdentity(Base):
    def test_rotation(self):
        new, npub = dq.new_key()
        self.ts.rotate("coord", "k1", "k2", npub, at=T0 + 10)
        self.assertEqual(self.q.ingest(self.env(0, issued=T0 + 5), T0 + 20), "ACCEPT")          # antigo, antes
        self.assertEqual(self.q.ingest(self.env(1, issued=T0 + 15), T0 + 20), "REJECT")         # chave aposentada
        self.assertEqual(self.q.ingest(self.env(2, issued=T0 + 15, key=new, kid="k2"), T0 + 20), "ACCEPT")
        self.assertEqual(self.q.ingest(self.env(3, issued=T0 + 5, key=new, kid="k2"), T0 + 20), "REJECT")  # antes de valer

    def test_revocation(self):
        raw = self.env(0)
        self.ts.revoke("k1", T0 + 1)
        self.assertEqual(self.q.ingest(raw, T0 + 2), "REJECT")
        self.assertEqual(self.c.execute("SELECT reason FROM inbox").fetchone()[0], "revoked_key")

    def test_key_of_other_issuer(self):
        other, opub = dq.new_key(); self.ts.add_issuer_key("intruso", "kx", opub)
        self.assertEqual(self.q.ingest(self.env(key=other, kid="kx"), T0), "REJECT")

    def test_scope(self):
        self.assertEqual(self.q.ingest(self.env(0, caps=("research", "push_main")), T0), "HUMAN_REVIEW")
        ap = dq.sign_approval(self.hum, "maxx-1", "t1", 1, ["push_main"])
        self.assertEqual(self.q.ingest(self.env(1, caps=("research", "push_main"), approval=ap), T0), "ACCEPT")
        forged, _ = dq.new_key()
        apf = dq.sign_approval(forged, "maxx-1", "t2", 1, ["push_main"])
        self.assertEqual(self.q.ingest(self.env(2, caps=("research", "push_main"), approval=apf), T0), "HUMAN_REVIEW")
        self.assertEqual(self.q.ingest(self.env(3, project="outro"), T0), "REJECT")
        self.assertEqual(self.q.ingest(self.env(4, unc=0.35), T0), "HUMAN_REVIEW")
        self.assertIsNone(self.c.execute("SELECT 1 FROM tasks WHERE state='review' AND task_id='t0' AND token>0").fetchone())

    def test_tamper_cycle_recipient(self):
        raw = json.loads(self.env(0)); raw["body"]["capabilities"].append("x")
        self.assertEqual(self.q.ingest(json.dumps(raw).encode(), T0), "REJECT")
        self.assertEqual(self.q.ingest(self.env(1, chain=("coord", "duet")), T0), "REJECT")
        self.assertEqual(self.q.ingest(self.env(2, recipient="outro"), T0), "REJECT")
        self.assertEqual(self.q.ingest(b"{not json", T0), "REJECT")

    def test_review_tasks_never_claimed(self):
        self.q.ingest(self.env(0, unc=0.5), T0)
        self.assertIsNone(self.q.claim("w", T0, 5))


if __name__ == "__main__":
    unittest.main()
