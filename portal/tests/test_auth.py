import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from pihpc_portal.helper import RateLimiter, SessionRegistry  # noqa: E402


class RateLimiterTest(unittest.TestCase):
    def test_one_address_cannot_lock_out_another(self):
        rl = RateLimiter(max_failures=5, window=300, ip_max_failures=1000, user_max_failures=30)
        for _ in range(5):
            rl.fail("ws01", "10.20.0.66", now=100)
        self.assertGreater(rl.blocked("ws01", "10.20.0.66", now=101), 0)
        self.assertEqual(rl.blocked("ws01", "10.20.0.77", now=101), 0)

    def test_user_blocked_everywhere_after_many_failures(self):
        rl = RateLimiter(max_failures=5, window=300, ip_max_failures=1000, user_max_failures=30)
        for i in range(30):
            rl.fail("ws01", "10.20.0.%d" % (100 + i // 4), now=100)
        self.assertGreater(rl.blocked("ws01", "10.20.0.250", now=101), 0)

    def test_address_limit(self):
        rl = RateLimiter(max_failures=5, window=300, ip_max_failures=20, user_max_failures=30)
        for i in range(20):
            rl.fail("ws%02d" % i, "10.20.0.66", now=100)
        self.assertGreater(rl.blocked("ws99", "10.20.0.66", now=101), 0)
        self.assertEqual(rl.blocked("ws99", "10.20.0.67", now=101), 0)

    def test_window_expires_and_success_clears(self):
        rl = RateLimiter(max_failures=2, window=300, ip_max_failures=100, user_max_failures=100)
        rl.fail("a", "1.1.1.1", now=100)
        rl.fail("a", "1.1.1.1", now=100)
        self.assertGreater(rl.blocked("a", "1.1.1.1", now=101), 0)
        self.assertEqual(rl.blocked("a", "1.1.1.1", now=401), 0)
        rl.fail("a", "1.1.1.1", now=500)
        rl.success("a", "1.1.1.1")
        rl.fail("a", "1.1.1.1", now=501)
        self.assertEqual(rl.blocked("a", "1.1.1.1", now=502), 0)


class SessionRegistryTest(unittest.TestCase):
    def test_lifecycle(self):
        reg = SessionRegistry()
        sid = reg.create("alice", 8, admin_token="t")
        self.assertEqual(reg.get(sid, "alice")["admin_token"], "t")
        self.assertIsNone(reg.get(sid, "bob"))          # wrong user
        self.assertIsNone(reg.get("forged", "alice"))   # unknown id
        reg.revoke(sid)
        self.assertIsNone(reg.get(sid, "alice"))

    def test_revoke_user_keeps_current(self):
        reg = SessionRegistry()
        a, b = reg.create("alice", 8), reg.create("alice", 8)
        c = reg.create("carol", 8)
        reg.revoke_user("alice", keep=b)
        self.assertIsNone(reg.get(a, "alice"))
        self.assertIsNotNone(reg.get(b, "alice"))
        self.assertIsNotNone(reg.get(c, "carol"))

    def test_expiry(self):
        reg = SessionRegistry()
        sid = reg.create("alice", -1)
        self.assertIsNone(reg.get(sid, "alice"))


if __name__ == "__main__":
    unittest.main()
