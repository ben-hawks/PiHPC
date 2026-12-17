"""Calls into the root helper ``pihpc-admin`` through a fixed sudo rule.

Arguments are always passed as JSON on stdin (``--json-args -``) so that
passwords and one-time codes never show up in ``ps`` output or sudo logs.
"""

import collections
import json
import secrets
import subprocess
import threading
import time


class HelperError(RuntimeError):
    def __init__(self, message, code=1):
        super().__init__(message)
        self.code = code


class AdminHelper:
    def __init__(self, config):
        self.sudo = config.get("sudo")
        self.pihpc_admin = config.get("pihpc_admin")
        self.timeout = config.getint("helper_timeout")

    def call(self, sub, caller, _timeout=None, **args):
        args = {k: v for k, v in args.items() if v is not None}
        # An admin's requests carry the token pihpc-admin minted at their OTP login;
        # without it the helper treats them as an ordinary user.
        token = _current_admin_token(caller)
        if token:
            args["_admin_token"] = token
        cmd = [self.sudo, "-n", self.pihpc_admin, sub, "--caller", caller, "--json-args", "-"]
        try:
            p = subprocess.run(cmd, input=json.dumps(args), stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, universal_newlines=True,
                               timeout=_timeout or self.timeout)
        except subprocess.TimeoutExpired:
            raise HelperError("the admin helper timed out")
        except OSError as exc:
            raise HelperError("cannot run the admin helper: %s" % exc)
        try:
            out = json.loads(p.stdout.strip().splitlines()[-1]) if p.stdout.strip() else {}
        except ValueError:
            out = {}
        if p.returncode != 0:
            msg = out.get("error") or (p.stderr.strip().splitlines() or ["admin helper failed"])[-1]
            raise HelperError(msg, p.returncode)
        return out


def _current_admin_token(caller):
    try:
        from flask import g, has_request_context
    except ImportError:
        return None
    if has_request_context() and g.get("user") == caller:
        return g.get("admin_token")
    return None


class RateLimiter:
    """Failed-login limiter.

    The hard block is per (username, client address), so one attendee cannot lock
    everybody else out of sequential event accounts (ws01, ws02, ...). A username
    is also blocked from every address after user_max_failures (a higher bar, for
    guessing from many addresses), and an address after ip_max_failures.
    """

    def __init__(self, max_failures=5, window=300, ip_max_failures=20, user_max_failures=30):
        self.max = max_failures
        self.window = window
        self.ip_max = ip_max_failures
        self.user_max = user_max_failures
        self._fails = collections.defaultdict(collections.deque)
        self._lock = threading.Lock()

    def _prune(self, key, now):
        dq = self._fails.get(key)
        if dq is None:
            return 0
        while dq and now - dq[0] > self.window:
            dq.popleft()
        if not dq:
            del self._fails[key]
            return 0
        return len(dq)

    def blocked(self, user, ip, now=None):
        """Seconds until the next attempt is allowed (0 = allowed)."""
        now = now or time.time()
        with self._lock:
            wait = 0
            for key, limit in (("ui:%s|%s" % (user or "", ip or ""), self.max),
                               ("u:" + (user or ""), self.user_max),
                               ("ip:" + (ip or ""), self.ip_max)):
                if self._prune(key, now) >= limit:
                    wait = max(wait, int(self._fails[key][0] + self.window - now) + 1)
            return wait

    def fail(self, user, ip, now=None):
        now = now or time.time()
        with self._lock:
            if len(self._fails) > 10000:
                self._fails.clear()
            if user:
                self._fails["u:" + user].append(now)
                self._fails["ui:%s|%s" % (user, ip or "")].append(now)
            self._fails["ip:" + (ip or "")].append(now)

    def success(self, user, ip=None):
        with self._lock:
            self._fails.pop("ui:%s|%s" % (user or "", ip or ""), None)


class SessionRegistry:
    """Server-side record of live logins.

    Flask sessions are signed cookies, so without this a copied cookie would stay
    valid after logout, a password change, or the account being locked or deleted.
    Each login gets a random id that must still be registered here. Kept in memory:
    restarting the portal signs everybody out. The admin token from pihpc-admin
    stays here, never in the cookie.
    """

    def __init__(self, max_sessions=5000):
        self._s = {}
        self._lock = threading.Lock()
        self.max = max_sessions

    def create(self, user, hours, admin_token=None):
        sid = secrets.token_urlsafe(24)
        now = time.time()
        with self._lock:
            if len(self._s) >= self.max:
                self._s = {k: v for k, v in self._s.items() if v["exp"] > now}
            self._s[sid] = {"user": user, "exp": now + hours * 3600, "admin_token": admin_token}
        return sid

    def get(self, sid, user):
        with self._lock:
            ent = self._s.get(sid or "")
            if not ent or ent["user"] != user or ent["exp"] < time.time():
                self._s.pop(sid or "", None)
                return None
            return ent

    def revoke(self, sid):
        with self._lock:
            return self._s.pop(sid or "", None)

    def revoke_user(self, user, keep=None):
        with self._lock:
            for k in [k for k, v in self._s.items() if v["user"] == user and k != keep]:
                del self._s[k]
