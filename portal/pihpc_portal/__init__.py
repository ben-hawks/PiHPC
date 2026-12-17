"""PiHPC web portal (status page, user self-service, admin panel)."""

import datetime
import functools
import hmac
import logging
import secrets
import time

from flask import Flask, abort, flash, g, redirect, request, session, url_for
from werkzeug.middleware.proxy_fix import ProxyFix

from .collector import Collector
from .config import Config
from .directory import Directory
from .helper import AdminHelper, RateLimiter, SessionRegistry

__version__ = "1.0.0"

log = logging.getLogger("pihpc_portal")

CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
       "connect-src 'self'; font-src 'self'; object-src 'none'; base-uri 'none'; "
       "form-action 'self'; frame-ancestors 'none'")


def create_app(config=None, start_collector=True):
    cfg = config or Config()
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=cfg.read_secret(),
        SESSION_COOKIE_NAME="pihpc_portal_session",
        SESSION_COOKIE_SECURE=cfg.getbool("cookie_secure"),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Strict",
        PERMANENT_SESSION_LIFETIME=datetime.timedelta(hours=cfg.getint("session_hours")),
        MAX_CONTENT_LENGTH=64 * 1024,
        JSON_SORT_KEYS=False,
    )
    proxies = cfg.getint("trusted_proxies")
    if proxies > 0:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=proxies, x_proto=proxies,
                                x_host=proxies, x_port=proxies, x_prefix=proxies)

    app.pihpc_cfg = cfg
    app.collector = Collector(cfg)
    app.directory = Directory(cfg)
    app.helper = AdminHelper(cfg)
    app.limiter = RateLimiter(cfg.getint("login_max_failures"), cfg.getint("login_window_seconds"),
                              cfg.getint("login_ip_max_failures"),
                              cfg.getint("login_user_max_failures"))
    app.sessions = SessionRegistry()
    if start_collector:
        app.collector.start()

    # ---------------------------------------------------------------- session
    @app.before_request
    def load_user():
        g.user = None
        g.is_admin = False
        g.admin_token = None
        user = session.get("user")
        if user:
            auth_time = session.get("auth_time", 0)
            ent = app.sessions.get(session.get("sid"), user)
            if time.time() - auth_time > cfg.getint("session_hours") * 3600 or ent is None:
                session.clear()
                return
            g.user = user
            g.admin_token = ent.get("admin_token")
            try:
                g.is_admin = app.directory.is_admin(user)
            except Exception as exc:
                log.warning("admin check failed: %s", exc)
                g.is_admin = False
        if "csrf" not in session:
            session["csrf"] = secrets.token_urlsafe(32)

    # Until a user replaces the initial or reset password, the portal offers
    # only the password form (as on account portals at large centres).
    MUST_CHANGE_OK = {"account", "account_password", "logout", "static", "status", "api_status",
                      "healthz", "login", "login_otp"}

    @app.before_request
    def force_password_change():
        if g.user and session.get("must_change") and request.endpoint not in MUST_CHANGE_OK:
            flash("Set a new password before you use the cluster.", "error")
            return redirect(url_for("account") + "#password")

    @app.before_request
    def csrf_protect():
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return
        if request.endpoint in app.config.get("CSRF_EXEMPT", set()):
            return
        token = request.form.get("csrf_token", "")
        expected = session.get("csrf", "")
        if not expected or not hmac.compare_digest(token, expected):
            abort(400, "Invalid or missing CSRF token. Reload the page and try again.")
        origin = request.headers.get("Origin")
        if origin and origin != "null" and origin.rstrip("/") != request.host_url.rstrip("/"):
            abort(400, "Cross-origin request refused.")

    @app.after_request
    def security_headers(resp):
        h = resp.headers
        h.setdefault("Content-Security-Policy", CSP)
        h["X-Frame-Options"] = "DENY"
        h["X-Content-Type-Options"] = "nosniff"
        h["Referrer-Policy"] = "same-origin"
        h["Permissions-Policy"] = "camera=(), microphone=(), geolocation=(), payment=()"
        h["Cross-Origin-Opener-Policy"] = "same-origin"
        h["Cross-Origin-Resource-Policy"] = "same-origin"
        if request.is_secure:
            h["Strict-Transport-Security"] = "max-age=31536000"
        if g.get("user") or request.path.startswith(("/account", "/admin", "/login", "/api/sshproxy")):
            h["Cache-Control"] = "no-store"
        return resp

    @app.context_processor
    def inject():
        return {
            "csrf_token": session.get("csrf", ""),
            "current_user": g.get("user"),
            "is_admin": g.get("is_admin", False),
            "cluster_name": cfg.cluster.get("cluster_name", "pihpc"),
            "portal_title": cfg.get("portal_title"),
            "version": __version__,
        }

    from . import filters, views, admin  # noqa: E402  (register routes)
    filters.register(app)
    views.register(app)
    admin.register(app)
    return app


def login_required(fn):
    @functools.wraps(fn)
    def wrapper(*a, **kw):
        if not g.get("user"):
            return redirect(url_for("login", next=request.path))
        return fn(*a, **kw)
    return wrapper


def admin_required(fn):
    @functools.wraps(fn)
    def wrapper(*a, **kw):
        if not g.get("user"):
            return redirect(url_for("login", next=request.path))
        if not g.get("is_admin"):
            abort(403)
        return fn(*a, **kw)
    return wrapper


def helper_call(sub, ok_message=None, **args):
    """Call pihpc-admin as the current user; flash the outcome. Returns result or None."""
    from flask import current_app
    try:
        res = current_app.helper.call(sub, g.user, **args)
    except Exception as exc:  # HelperError or unexpected
        flash(str(exc), "error")
        return None
    for w in res.get("warnings", []):
        flash("Warning: " + w, "warn")
    if ok_message:
        flash(ok_message, "ok")
    current_app.directory.invalidate()
    return res
