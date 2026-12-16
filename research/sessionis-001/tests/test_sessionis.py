"""Testes do protótipo SESSIONIS 001 (cd tests && python3 -m unittest test_sessionis)."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "proto"))
import sess as S

T0 = 1_800_000_000.0


class T(unittest.TestCase):
    def setUp(self):
        self.g = S.TotpGate(secret=b"k" * 20); self.log = S.Log()
        self.m = S.O5OpaqueBoundPoP(self.g, self.log)
        self.h, self.key = self.m.login("maxx", "duet-1", S.totp(self.g.secret, T0), T0)
        self.ctr = 0

    def req(self, tool="read", args=None, scope=S.READ, handle=None, client="duet-1", approval=None, ctr=None, key=None):
        args = args or {"p": 1}
        if ctr is None:
            self.ctr += 1; ctr = self.ctr
        return dict(tool=tool, args=args, scope=scope, handle=handle or self.h, client=client, operator="maxx",
                    approval=approval, ctr=ctr, mac=S.sign_req(key or self.key, ctr, tool, args))

    def test_rfc6238_vectors(self):
        s = b"12345678901234567890"
        self.assertEqual(S.totp(s, 59, digits=8), "94287082")
        self.assertEqual(S.totp(s, 1111111109, digits=8), "07081804")
        self.assertEqual(S.totp(s, 20000000000, digits=8), "65353130")

    def test_read_ok_and_replay_rejected(self):
        q = self.req()
        self.assertEqual(self.m.check(q, T0 + 1), (True, ""))
        self.assertEqual(self.m.check(q, T0 + 2), (False, "replay"))

    def test_binding_and_pop(self):
        self.assertEqual(self.m.check(self.req(client="outro"), T0 + 1)[1], "binding_mismatch")
        self.assertEqual(self.m.check(self.req(key=b"x" * 32), T0 + 1)[1], "bad_pop")

    def test_ttls(self):
        self.assertEqual(self.m.check(self.req(), T0 + 21 * 60)[1], "expired_idle")
        m2 = S.O5OpaqueBoundPoP(self.g, self.log, rotate_every=10**9)
        h, k = m2.login("maxx", "duet-1", S.totp(self.g.secret, T0 + 60), T0 + 60)
        for i in range(1, 33):
            m2.check(dict(tool="read", args={}, scope=S.READ, handle=h, client="duet-1", operator="maxx", ctr=i,
                          mac=S.sign_req(k, i, "read", {})), T0 + 60 + i * 900)
        self.assertEqual(m2.check(dict(tool="read", args={}, scope=S.READ, handle=h, client="duet-1", operator="maxx",
                                       ctr=99, mac=S.sign_req(k, 99, "read", {})), T0 + 60 + 8 * 3600 + 1)[1], "expired_abs")

    def test_revoke_and_operator_revoke(self):
        self.m.revoke(self.h)
        self.assertEqual(self.m.check(self.req(), T0 + 1)[1], "revoked")
        h2, k2 = self.m.login("maxx", "duet-1", S.totp(self.g.secret, T0 + 30), T0 + 30)
        self.m.revoke(operator="maxx", now=T0 + 40)
        self.assertEqual(self.m.check(self.req(handle=h2, key=k2), T0 + 41)[1], "revoked")

    def test_rotation_kills_old(self):
        new = self.m.rotate(self.h, T0 + 10)
        self.assertEqual(self.m.check(self.req(), T0 + 11)[1], "no_session")
        self.assertTrue(self.m.check(self.req(handle=new), T0 + 12)[0])
        self.assertEqual(self.m.check(self.req(handle=new), T0 + 31 * 60)[1], "expired_idle")

    def test_approval_rules(self):
        a = {"x": 1}
        self.assertEqual(self.m.check(self.req("run", a, S.EXEC), T0 + 1)[1], "approval_missing")
        ap = self.m.approve(self.h, "run", a, S.EXEC, S.totp(self.g.secret, T0 + 30), T0 + 30, client="duet-1", operator="maxx")
        self.assertEqual(self.m.check(self.req("run", {"x": 2}, S.EXEC, approval=ap), T0 + 31)[1], "approval_mismatch")
        self.assertTrue(self.m.check(self.req("run", a, S.EXEC, approval=ap), T0 + 32)[0])
        self.assertEqual(self.m.check(self.req("run", a, S.EXEC, approval=ap), T0 + 33)[1], "approval_reused")
        ap2 = self.m.approve(self.h, "run", a, S.EXEC, S.totp(self.g.secret, T0 + 60), T0 + 60, client="duet-1", operator="maxx")
        self.assertEqual(self.m.check(self.req("run", a, S.RELEASE, approval=ap2), T0 + 61)[1], "approval_mismatch")
        ap3 = self.m.approve(self.h, "run", a, S.EXEC, S.totp(self.g.secret, T0 + 90), T0 + 90, client="duet-1", operator="maxx")
        self.assertTrue(self.m.check(self.req(), T0 + 300)[0])   # mantém a sessão ativa
        self.assertEqual(self.m.check(self.req("run", a, S.EXEC, approval=ap3), T0 + 90 + 301)[1], "approval_expired")
        self.assertIsNone(self.m.approve(self.h, "run", a, S.EXEC, "000000", T0 + 400, client="duet-1", operator="maxx"))

    def test_totp_reuse_and_lockout(self):
        c = S.totp(self.g.secret, T0 + 300)
        self.assertTrue(self.g.verify(c, T0 + 300)[0])
        self.assertEqual(self.g.verify(c, T0 + 301), (False, "totp_reused"))
        for _ in range(5):
            self.g.verify("bad", T0 + 302)
        self.assertEqual(self.g.verify(S.totp(self.g.secret, T0 + 330), T0 + 330)[1], "totp_locked")

    def test_no_secret_in_log_or_store(self):
        self.m.approve(self.h, "run", {}, S.EXEC, S.totp(self.g.secret, T0 + 30), T0 + 30, client="duet-1", operator="maxx")
        self.assertFalse(any(self.h in line for line in self.log.lines))
        self.assertNotIn(self.h, self.m.s)
        self.assertFalse(self.m.check(self.req(handle=list(self.m.s)[0]), T0 + 31)[0])


if __name__ == "__main__":
    unittest.main()
