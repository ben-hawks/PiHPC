"""Calls into the root helper ``pihpc-admin`` through a fixed sudo rule.

Arguments are always passed as JSON on stdin (``--json-args -``) so that
passwords and one-time codes never show up in ``ps`` output or sudo logs.
"""

import collections
import json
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


class RateLimiter:
    """Failed-login limiter keyed by username and by client address."""

    def __init__(self, max_failures=5, window=300, ip_max_failures=20):
        self.max = max_failures
        self.window = window
        self.ip_max = ip_max_failures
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
            for key, limit in (("u:" + (user or ""), self.max), ("ip:" + (ip or ""), self.ip_max)):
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
            self._fails["ip:" + (ip or "")].append(now)

    def success(self, user):
        with self._lock:
            self._fails.pop("u:" + (user or ""), None)
