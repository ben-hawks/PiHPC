"""Public status page, login, and 'My account' self-service views."""

import base64
import datetime
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time

from flask import (Response, abort, current_app, flash, g, redirect, render_template,
                   request, session, url_for)
from markupsafe import Markup

from . import helper_call, login_required, qr
from .directory import USER_RE
from .helper import HelperError
from .slurm import SlurmError

OTP_RE = re.compile(r"^[0-9]{6}$")
JOBID_RE = re.compile(r"^[0-9]{1,10}(_[0-9]{1,10}|\+[0-9]{1,4})?$")
PENDING_LOGIN_TTL = 300


class TTLCache:
    def __init__(self, ttl=60, size=200):
        self.ttl, self.size = ttl, size
        self._d = {}
        self._lock = threading.Lock()

    def get(self, key, fn):
        now = time.time()
        with self._lock:
            hit = self._d.get(key)
            if hit and now - hit[0] < self.ttl:
                return hit[1]
        val = fn()
        with self._lock:
            if len(self._d) >= self.size:
                self._d.clear()
            self._d[key] = (now, val)
        return val

    def drop(self, prefix):
        with self._lock:
            for k in [k for k in self._d if k.startswith(prefix)]:
                del self._d[k]


_user_cache = TTLCache(ttl=60)


def client_ip():
    return request.remote_addr or "?"


def safe_next(target):
    if target and target.startswith("/") and not target.startswith("//") and "\\" not in target:
        return target
    return url_for("account")


def complete_login(user, mfa, admin_token=None):
    nxt = session.get("next")
    session.clear()
    session.permanent = True
    session["user"] = user
    session["auth_time"] = int(time.time())
    session["mfa"] = bool(mfa)
    session["sid"] = current_app.sessions.create(
        user, current_app.pihpc_cfg.getint("session_hours"), admin_token)
    try:
        info = current_app.directory.get_user(user) or {}
    except Exception as exc:
        current_app.logger.warning("must-change check for %s failed: %s", user, exc)
        info = {}
    session["must_change"] = bool(info.get("must_change"))
    current_app.limiter.success(user, client_ip())
    current_app.logger.info("login ok user=%s ip=%s mfa=%s", user, client_ip(), mfa)
    return redirect(safe_next(nxt))


def mfa_enrolled(user):
    """True/False; raises HelperError if it cannot be determined (callers fail closed)."""
    return bool(current_app.helper.call("mfa-verify", user, user=user).get("enrolled"))


def mfa_status(user):
    """For display only: True/False, or None if unknown."""
    try:
        return mfa_enrolled(user)
    except HelperError as exc:
        current_app.logger.warning("mfa status for %s failed: %s", user, exc)
        return None


def sshproxy_script_path():
    cfgpath = current_app.pihpc_cfg.get("sshproxy_script")
    here = os.path.dirname(os.path.abspath(__file__))
    for p in (cfgpath, os.path.join(here, "..", "..", "tools", "sshproxy.sh"),
              "/usr/local/share/pihpc/sshproxy.sh"):
        if p and os.path.isfile(p):
            return p
    return None


def register(app):
    app.config.setdefault("CSRF_EXEMPT", set()).add("api_sshproxy")

    # ------------------------------------------------------------ public
    @app.route("/")
    def status():
        return render_template("status.html")

    @app.route("/api/status")
    def api_status():
        body = app.collector.status_json(bool(g.user))
        resp = Response(body, mimetype="application/json")
        resp.headers["Cache-Control"] = "no-cache"
        return resp

    @app.route("/healthz")
    def healthz():
        return Response("ok\n", mimetype="text/plain")

    @app.route("/sshproxy.sh")
    def sshproxy_script():
        path = sshproxy_script_path()
        if not path:
            abort(404)
        with open(path, "rb") as fh:
            data = fh.read()
        resp = Response(data, mimetype="text/x-shellscript")
        resp.headers["Content-Disposition"] = "attachment; filename=sshproxy.sh"
        return resp

    # ------------------------------------------------------------ login
    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "GET":
            if g.user:
                return redirect(url_for("account"))
            if request.args.get("next"):
                session["next"] = safe_next(request.args.get("next"))
            return render_template("login.html")
        user = (request.form.get("username") or "").strip().lower()
        password = request.form.get("password") or ""
        ip = client_ip()
        wait = app.limiter.blocked(user, ip)
        if wait:
            flash("Too many failed attempts. Try again in %d minutes." % (wait // 60 + 1), "error")
            return render_template("login.html", username=user), 429
        ok = False
        if USER_RE.match(user) and password:
            try:
                ok = app.directory.authenticate(user, password)
            except Exception as exc:
                app.logger.error("LDAP authentication error: %s", exc)
                flash("The directory service is unavailable. Try again shortly.", "error")
                return render_template("login.html", username=user), 503
        if not ok:
            app.limiter.fail(user, ip)
            app.logger.warning("login failed user=%s ip=%s", user, ip)
            flash("Invalid username or password.", "error")
            return render_template("login.html", username=user), 401
        # An LDAP bind ignores shadowExpire; the login nodes (sssd) do not, nor do we.
        info = app.directory.get_user(user) or {}
        if info.get("expires") and info["expires"] < datetime.date.today().isoformat():
            app.logger.warning("login refused (expired) user=%s ip=%s", user, ip)
            flash("This account ended on %s." % info["expires"], "error")
            return render_template("login.html", username=user), 403
        try:
            enrolled = mfa_enrolled(user)
        except HelperError as exc:
            # Fail closed: never fall back to a password-only login
            app.logger.error("mfa status for %s failed: %s", user, exc)
            flash("Sign-in is unavailable right now (cannot check MFA). Try again shortly.", "error")
            return render_template("login.html", username=user), 503
        if enrolled:
            nxt = session.get("next")
            session.clear()
            session["pending_user"] = user
            session["pending_time"] = int(time.time())
            if nxt:
                session["next"] = nxt
            return redirect(url_for("login_otp"))
        return complete_login(user, mfa=False)

    @app.route("/login/otp", methods=["GET", "POST"])
    def login_otp():
        user = session.get("pending_user")
        if not user or time.time() - session.get("pending_time", 0) > PENDING_LOGIN_TTL:
            session.pop("pending_user", None)
            flash("Your login expired. Please sign in again.", "error")
            return redirect(url_for("login"))
        if request.method == "GET":
            return render_template("login_otp.html", username=user)
        code = (request.form.get("otp") or "").strip().replace(" ", "")
        ip = client_ip()
        wait = app.limiter.blocked(user, ip)
        if wait:
            flash("Too many failed attempts. Try again in %d minutes." % (wait // 60 + 1), "error")
            return render_template("login_otp.html", username=user), 429
        valid, admin_token = False, None
        if OTP_RE.match(code):
            try:
                res = app.helper.call("mfa-verify", user, user=user, code=code)
                valid, admin_token = bool(res.get("valid")), res.get("admin_token")
            except HelperError as exc:
                flash(str(exc), "error")
                return render_template("login_otp.html", username=user), 429
        if not valid:
            app.limiter.fail(user, ip)
            app.logger.warning("otp failed user=%s ip=%s", user, ip)
            flash("Invalid one-time password.", "error")
            return render_template("login_otp.html", username=user), 401
        return complete_login(user, mfa=True, admin_token=admin_token)

    @app.route("/logout", methods=["POST"])
    def logout():
        ent = app.sessions.revoke(session.get("sid"))
        if ent and ent.get("admin_token") and g.user:
            try:
                app.helper.call("admin-logout", g.user, user=g.user, token=ent["admin_token"])
            except HelperError as exc:
                app.logger.warning("admin token revoke for %s failed: %s", g.user, exc)
        session.clear()
        flash("You have been signed out.", "ok")
        return redirect(url_for("status"))

    # ------------------------------------------------------------ account
    def account_data(user):
        slurm = app.collector.slurm
        data = {"assocs": [], "default_account": "", "usage": [], "fairshare": [],
                "history": [], "slurm_error": None}
        if app.pihpc_cfg.accounting:
            try:
                data["assocs"] = slurm.user_assocs(user)
                data["default_account"] = slurm.user_default_account(user)
                data["usage"] = slurm.user_usage(user)
                data["fairshare"] = slurm.user_fairshare(user)
                data["history"] = slurm.history(hours=24 * 7, user=user, limit=25)
            except SlurmError as exc:
                data["slurm_error"] = str(exc)
        return data

    @app.route("/account")
    @login_required
    def account():
        user = g.user
        info = app.directory.get_user(user) or {"uid": user}
        groups = app.directory.groups_of(user)
        extra = _user_cache.get("acct:" + user, lambda: account_data(user))
        jobs = [j for j in app.collector.snapshot()["jobs"] if j["user"] == user]
        return render_template("account.html", info=info, groups=groups, jobs=jobs,
                               mfa=mfa_status(user), session_mfa=session.get("mfa"),
                               must_change=session.get("must_change"), **extra)

    @app.route("/account/job", methods=["POST"])
    @login_required
    def account_job():
        jid = request.form.get("job_id", "")
        action = request.form.get("action", "")
        if not JOBID_RE.match(jid) or action not in ("cancel", "hold", "release"):
            abort(400)
        if helper_call("job-action", "Job %s: %s requested." % (jid, action), job_id=jid, action=action):
            app.collector._safe("slurm", app.collector.refresh_slurm)
            app.collector._publish()
        return redirect(url_for("account") + "#jobs")

    @app.route("/account/password", methods=["POST"])
    @login_required
    def account_password():
        old = request.form.get("old_password", "")
        new = request.form.get("new_password", "")
        if new != request.form.get("confirm_password", ""):
            flash("The new passwords do not match.", "error")
        elif not old or not new:
            flash("Enter your current and new password.", "error")
        else:
            if helper_call("user-passwd", "Password changed. Other sessions were signed out.",
                           user=g.user, password=new, old_password=old):
                session.pop("must_change", None)
                app.sessions.revoke_user(g.user, keep=session.get("sid"))
        return redirect(url_for("account") + "#password")

    @app.route("/account/default-project", methods=["POST"])
    @login_required
    def account_default_project():
        proj = request.form.get("project", "")
        if not USER_RE.match(proj):
            abort(400)
        if helper_call("user-mod", "Default project set to %s." % proj, user=g.user, default_project=proj):
            _user_cache.drop("acct:" + g.user)
        return redirect(url_for("account") + "#projects")

    @app.route("/account/mfa/begin", methods=["POST"])
    @login_required
    def account_mfa_begin():
        current = (request.form.get("current_code") or "").strip() or None
        if current and not OTP_RE.match(current):
            flash("One-time passwords are 6 digits.", "error")
            return redirect(url_for("account") + "#mfa")
        res = helper_call("mfa-enroll", None, user=g.user, action="begin", current_code=current)
        if not res:
            return redirect(url_for("account") + "#mfa")
        svg = Markup(qr.svg(res["uri"]))
        secret_grouped = " ".join(res["secret"][i:i + 4] for i in range(0, len(res["secret"]), 4))
        return render_template("mfa_enroll.html", enroll=res, qr_svg=svg, secret_grouped=secret_grouped)

    @app.route("/account/mfa/confirm", methods=["POST"])
    @login_required
    def account_mfa_confirm():
        code = (request.form.get("code") or "").strip().replace(" ", "")
        if not OTP_RE.match(code):
            flash("Enter the 6-digit code shown by your authenticator app.", "error")
            return redirect(url_for("account") + "#mfa")
        # Enrolling does not upgrade this session (it began with a password alone): sign
        # in again with a one-time password for anything that needs MFA, like the admin panel.
        helper_call("mfa-enroll", "MFA enrolled. Sign out and back in with a one-time password; "
                    "you will need one at every login.", user=g.user, action="confirm", code=code)
        return redirect(url_for("account") + "#mfa")

    @app.route("/account/sshproxy", methods=["GET", "POST"])
    @login_required
    def account_sshproxy():
        if request.method == "GET":
            return render_template("sshproxy.html", result=None, mfa=mfa_status(g.user))
        password = request.form.get("password", "")
        otp = (request.form.get("otp") or "").strip() or None
        pubkey = (request.form.get("pubkey") or "").strip()
        private_key = None
        tmp = None
        try:
            if not pubkey:
                tmp = tempfile.mkdtemp(prefix="pihpc-key-")
                keyfile = os.path.join(tmp, "pihpc")
                subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C",
                                "%s@%s" % (g.user, app.pihpc_cfg.cluster.get("cluster_name")),
                                "-f", keyfile], check=True, timeout=30,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                with open(keyfile) as fh:
                    private_key = fh.read()
                with open(keyfile + ".pub") as fh:
                    pubkey = fh.read().strip()
            res = app.helper.call("ssh-sign", g.user, user=g.user, password=password,
                                  otp=otp, pubkey=pubkey)
        except HelperError as exc:
            if exc.code == 3:
                app.limiter.fail(g.user, client_ip())
            flash(str(exc), "error")
            return render_template("sshproxy.html", result=None, mfa=mfa_status(g.user)), 400
        except (OSError, subprocess.SubprocessError):
            flash("Could not generate a key pair on the server.", "error")
            return render_template("sshproxy.html", result=None, mfa=mfa_status(g.user)), 500
        finally:
            if tmp:
                shutil.rmtree(tmp, ignore_errors=True)
        return render_template("sshproxy.html", result=res, private_key=private_key, mfa=True)

    # ------------------------------------------------------------ sshproxy API
    @app.route("/api/sshproxy", methods=["POST"])
    def api_sshproxy():
        """NERSC-style sshproxy: HTTP Basic auth with password+OTP appended,
        request body = OpenSSH public key; response = certificate (text)."""
        auth = request.headers.get("Authorization", "")
        if not auth.startswith("Basic "):
            return Response("authentication required\n", 401, {"WWW-Authenticate": 'Basic realm="sshproxy"'})
        try:
            user, _, secret = base64.b64decode(auth[6:]).decode("utf-8").partition(":")
        except Exception:
            return Response("bad authorization header\n", 400)
        user = user.strip().lower()
        ip = client_ip()
        if not USER_RE.match(user):
            return Response("invalid credentials\n", 401)
        wait = app.limiter.blocked(user, ip)
        if wait:
            return Response("too many failed attempts; retry in %ds\n" % wait, 429)
        pubkey = request.get_data(as_text=True).strip()
        # Certificates always need password + OTP (pihpc-admin ssh-sign), so the answer
        # here does not depend on, or reveal, whether the account has enrolled MFA.
        if len(secret) < 7 or not OTP_RE.match(secret[-6:]):
            app.limiter.fail(user, ip)
            return Response("enter your password immediately followed by your 6-digit OTP\n", 401)
        password, otp = secret[:-6], secret[-6:]
        try:
            res = app.helper.call("ssh-sign", user, user=user, password=password, otp=otp, pubkey=pubkey)
        except HelperError as exc:
            if exc.code in (3,):
                app.limiter.fail(user, ip)
                return Response("authentication failed: %s\n" % exc, 401)
            return Response("error: %s\n" % exc, 400)
        app.limiter.success(user, ip)
        return Response(res["certificate"] + "\n", 200, mimetype="text/plain")

    @app.errorhandler(400)
    @app.errorhandler(403)
    @app.errorhandler(404)
    @app.errorhandler(405)
    @app.errorhandler(413)
    def http_error(err):
        return render_template("error.html", code=err.code, name=err.name,
                               description=err.description), err.code
