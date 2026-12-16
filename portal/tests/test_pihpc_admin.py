"""pihpc-admin: TOTP (RFC 4226/6238 vectors), strict argument validation, caller
resolution, OATH users-file handling and MFA replay/lockout protection.

pihpc-admin is a single executable file without a .py suffix; load it by path.
"""

import importlib.machinery
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PIHPC_ADMIN = os.path.join(HERE, "..", "..", "tools", "pihpc-admin")


def load_pihpc_admin():
    loader = importlib.machinery.SourceFileLoader("pihpc_admin", PIHPC_ADMIN)
    spec = importlib.util.spec_from_loader("pihpc_admin", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


T = load_pihpc_admin()


class Totp(unittest.TestCase):
    def test_rfc4226_hotp_vectors(self):
        key = b"12345678901234567890"
        expected = ["755224", "287082", "359152", "969429", "338314",
                    "254676", "287922", "162583", "399871", "520489"]
        for counter, code in enumerate(expected):
            self.assertEqual(T.hotp(key, counter), code)

    def test_rfc6238_totp_vectors(self):
        # RFC 6238 Appendix B, 8 digits, 30 s step, for SHA1 / SHA256 / SHA512.
        keys = {"sha1": b"12345678901234567890",
                "sha256": b"12345678901234567890123456789012",
                "sha512": b"1234567890123456789012345678901234567890123456789012345678901234"}
        vectors = [
            (59, "94287082", "46119246", "90693936"),
            (1111111109, "07081804", "68084774", "25091201"),
            (1111111111, "14050471", "67062674", "99943326"),
            (1234567890, "89005924", "91819424", "93441116"),
            (2000000000, "69279037", "90698825", "38618901"),
            (20000000000, "65353130", "77737706", "47863826"),
        ]
        for t, s1, s256, s512 in vectors:
            self.assertEqual(T.totp(keys["sha1"], t, digits=8, digest="sha1"), s1)
            self.assertEqual(T.totp(keys["sha256"], t, digits=8, digest="sha256"), s256)
            self.assertEqual(T.totp(keys["sha512"], t, digits=8, digest="sha512"), s512)

    def test_window(self):
        key = b"12345678901234567890"
        now = 1111111111
        code_prev = T.totp(key, now - 30)
        self.assertEqual(T.totp_match(key, code_prev, now), now // 30 - 1)
        self.assertIsNone(T.totp_match(key, T.totp(key, now - 90), now))
        self.assertIsNone(T.totp_match(key, "000000", now) if T.totp(key, now) != "000000" else None)

    def test_base32_and_uri(self):
        self.assertEqual(T.b32(b"12345678901234567890"), "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ")
        cfg = T.load_config.__defaults__  # noqa: F841 (just ensure attribute exists)
        uri = T.otp_uri({"mfa_issuer": "PiHPC"}, "alice", b"12345678901234567890")
        self.assertTrue(uri.startswith("otpauth://totp/PiHPC%3Aalice?"))
        self.assertIn("secret=GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ", uri)
        self.assertIn("period=30", uri)


class Validation(unittest.TestCase):
    BAD_NAMES = ["", "a", "Alice", "root;id", "a b", "-rf", "../etc", "a" * 33, "ali\nce",
                 "$(id)", "`id`", "alice*", "ålice", "1abc", "_x", None, 5, ["alice"]]

    def test_usernames(self):
        for good in ("ab", "alice", "m0001", "a-b_c", "a" * 32):
            self.assertEqual(T.v_user(good), good)
        for bad in self.BAD_NAMES:
            with self.assertRaises(T.Invalid, msg=repr(bad)):
                T.v_user(bad)

    def test_job_ids(self):
        for good in ("1", "12345", "12_3", "12+1", 42):
            self.assertEqual(T.v_jobid(good), str(good))
        for bad in ("", "-1", "1;scancel -u bob", "12_", "abc", "1 2", "1_2_3", True, "12345678901"):
            with self.assertRaises(T.Invalid, msg=repr(bad)):
                T.v_jobid(bad)

    def test_nodes_qos_reason(self):
        self.assertEqual(T.v_node("nid0001"), "nid0001")
        for bad in ("nid[0001-0002]", "ALL", "nid0001,nid0002", "-x", ""):
            with self.assertRaises(T.Invalid):
                T.v_node(bad)
        self.assertEqual(T.v_qos("debug"), "debug")
        with self.assertRaises(T.Invalid):
            T.v_qos("debug QOS=premium")
        self.assertEqual(T.v_reason(" fan replaced (ticket #12) "), "fan replaced (ticket #12)")
        for bad in ("", "x" * 121, "a\nb", "State=RESUME;", "$(reboot)", "a`b`"):
            with self.assertRaises(T.Invalid, msg=repr(bad)):
                T.v_reason(bad)

    def test_otp_and_password_text(self):
        self.assertEqual(T.v_otp("012345"), "012345")
        for bad in ("12345", "1234567", "abcdef", 123456):
            with self.assertRaises(T.Invalid):
                T.v_otp(bad)
        with self.assertRaises(T.Invalid):
            T.v_secret_text("pass\x00word")
        with self.assertRaises(T.Invalid):
            T.v_secret_text("")

    def test_password_policy(self):
        T.password_policy("Wonderland-Pi-2026", "alice")
        T.password_policy("correct horse battery staple", "bob")  # passphrase
        for bad in ("short1A!", "alllowercase", "Alice-Rocks-2026"):
            with self.assertRaises(T.Invalid, msg=bad):
                T.password_policy(bad, "alice")

    def test_email_fullname_desc(self):
        self.assertEqual(T.v_email("a.b@pihpc.internal"), "a.b@pihpc.internal")
        self.assertEqual(T.v_email(""), "")
        with self.assertRaises(T.Invalid):
            T.v_email("not-an-email")
        self.assertEqual(T.v_fullname(" Ada Lovelace "), "Ada Lovelace")
        for bad in ("a:b", "x\ny", "", "a,b", 'a"b'):
            with self.assertRaises(T.Invalid):
                T.v_fullname(bad)
        with self.assertRaises(T.Invalid):
            T.v_desc("x" * 201)

    @unittest.skipUnless(shutil.which("ssh-keygen"), "ssh-keygen not installed")
    def test_pubkey(self):
        tmp = tempfile.mkdtemp()
        try:
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", os.path.join(tmp, "k")], check=True)
            with open(os.path.join(tmp, "k.pub")) as fh:
                pub = fh.read().strip()
        finally:
            shutil.rmtree(tmp)
        typ, blob = pub.split()[:2]
        self.assertEqual(T.v_pubkey(pub + "\n"), "%s %s" % (typ, blob))  # comment dropped
        for bad in ("ssh-dss AAAA", "ssh-ed25519 notbase64!!", pub + "\nssh-ed25519 AAAA",
                    "ssh-rsa " + blob,  # type does not match encoded type
                    "-s /etc/shadow", 'ssh-ed25519 %s "$(id)"\nx' % blob, "x" * 20000):
            with self.assertRaises(T.Invalid, msg=bad[:40]):
                T.v_pubkey(bad)

    def test_validate_args(self):
        ok = T.validate_args("job-action", {"job_id": "12", "action": "cancel"})
        self.assertEqual(ok, {"job_id": "12", "action": "cancel"})
        with self.assertRaises(T.Invalid):
            T.validate_args("job-action", {"job_id": "12", "action": "cancel", "shell": "x"})
        with self.assertRaises(T.Invalid):
            T.validate_args("job-action", {"action": "cancel"})
        with self.assertRaises(T.Invalid):
            T.validate_args("job-action", {"job_id": "12", "action": "rm"})
        with self.assertRaises(T.Invalid):
            T.validate_args("user-add", {"user": "bob", "admin": "yes"})
        with self.assertRaises(T.Invalid):
            T.validate_args("nope", {})
        with self.assertRaises(T.Invalid):
            T.validate_args("user-add", ["bob"])
        self.assertEqual(T.validate_args("group-add", {"group": "m0003", "members": ["a1", "b2"]})["members"],
                         ["a1", "b2"])
        with self.assertRaises(T.Invalid):
            T.validate_args("group-add", {"group": "m0003", "members": ["a1", "ROOT"]})
        with self.assertRaises(T.Invalid):
            T.validate_args("audit-log", {"limit": 10 ** 6})
        # every subcommand in the ARCHITECTURE contract exists
        for sub in ("user-add", "user-mod", "user-del", "user-passwd", "group-add", "group-del",
                    "group-member", "project-add", "project-member", "mfa-enroll", "mfa-verify",
                    "mfa-reset", "ssh-sign", "job-action", "node-action", "audit-log"):
            self.assertIn(sub, T.SPEC)
            self.assertIn(sub, T.HANDLERS)

    def test_parse_argv(self):
        self.assertEqual(T.parse_argv(["job-action", "--caller", "alice", "--json-args", "-"]),
                         ("job-action", "alice", "-"))
        for bad in ([], ["bogus"], ["job-action", "--shell"], ["job-action", "--caller"]):
            with self.assertRaises(T.Invalid):
                T.parse_argv(bad)

    def test_resolve_caller(self):
        self.assertEqual(T.resolve_caller("alice", "pihpc_portal", "pihpc_portal"), "alice")
        with self.assertRaises(T.Invalid):
            T.resolve_caller(None, "pihpc_portal", "pihpc_portal")
        with self.assertRaises(T.Invalid):
            T.resolve_caller("Bad;name", "pihpc_portal", "pihpc_portal")
        # sudo by anyone else: caller is always SUDO_USER
        self.assertEqual(T.resolve_caller(None, "bob", "pihpc_portal"), "bob")
        with self.assertRaises(T.Denied):
            T.resolve_caller("alice", "bob", "pihpc_portal")
        # direct root
        self.assertEqual(T.resolve_caller(None, None, "pihpc_portal"), "root")
        self.assertEqual(T.resolve_caller("alice", None, "pihpc_portal"), "alice")
        self.assertEqual(T.resolve_caller(None, "root", "pihpc_portal"), "root")

    def test_redact(self):
        r = T.redact({"user": "a", "password": "x", "old_password": "y", "otp": "1", "code": "2",
                      "pubkey": "ssh-ed25519 AAAAC3 comment"})
        self.assertEqual(r["password"], "***")
        self.assertEqual(r["otp"], "***")
        self.assertEqual(r["pubkey"], "ssh-ed25519 ...")
        self.assertEqual(r["user"], "a")


class MfaFiles(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.cfg = {"oath_file": os.path.join(self.tmp, "users.oath")}
        self._state = T.STATE_DIR
        T.STATE_DIR = os.path.join(self.tmp, "state")
        with open(self.cfg["oath_file"], "w") as fh:
            fh.write("# comment\nHOTP/T30/6\tbob\t-\t3132333435363738393031323334353637383930\n")

    def tearDown(self):
        T.STATE_DIR = self._state
        shutil.rmtree(self.tmp)

    def test_oath_file_roundtrip(self):
        self.assertEqual(T.oath_secret(self.cfg, "bob"), b"12345678901234567890")
        self.assertIsNone(T.oath_secret(self.cfg, "alice"))
        T.oath_set(self.cfg, "alice", "00ff")
        T.oath_set(self.cfg, "bob", "abcd")
        with open(self.cfg["oath_file"]) as fh:
            lines = fh.read().splitlines()
        self.assertEqual(lines, ["# comment", "HOTP/T30/6\talice\t-\t00ff", "HOTP/T30/6\tbob\t-\tabcd"])
        self.assertEqual(oct(os.stat(self.cfg["oath_file"]).st_mode & 0o777), "0o600")
        T.oath_set(self.cfg, "alice", None)
        self.assertIsNone(T.oath_secret(self.cfg, "alice"))

    def test_replay_and_lockout(self):
        key = b"12345678901234567890"
        now = 1700000000
        code = T.totp(key, now)
        self.assertEqual(T.mfa_check(self.cfg, "bob", code, now), (True, True))
        self.assertEqual(T.mfa_check(self.cfg, "bob", code, now + 1), (True, False))  # replay
        self.assertEqual(T.mfa_check(self.cfg, "alice", code, now), (False, False))  # not enrolled
        for i in range(T.MFA_MAX_FAILS - 1):
            self.assertEqual(T.mfa_check(self.cfg, "bob", "000000", now + 30 + i), (True, False))
        with self.assertRaises(T.Denied):
            T.mfa_check(self.cfg, "bob", T.totp(key, now + 60), now + 60)
        # after the window, a fresh valid code works again
        later = now + T.MFA_FAIL_WINDOW + 120
        self.assertEqual(T.mfa_check(self.cfg, "bob", T.totp(key, later), later), (True, True))


class Cli(unittest.TestCase):
    def test_non_root_refused(self):
        if os.geteuid() == 0:
            self.skipTest("running as root")
        p = subprocess.run([sys.executable, PIHPC_ADMIN, "audit-log"], stdout=subprocess.PIPE)
        self.assertEqual(p.returncode, 3)
        self.assertIn("error", json.loads(p.stdout))


if __name__ == "__main__":
    unittest.main()
