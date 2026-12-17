"""Admin panel (members of the LDAP admin group, MFA-authenticated session).

The portal only renders forms and passes validated requests to pihpc-admin; the
authorization decision is repeated in pihpc-admin itself.
"""

import datetime
import functools
import re

from flask import (abort, current_app, flash, g, redirect, render_template, request,
                   session, url_for)

from . import admin_required, helper_call
from .directory import USER_RE
from .helper import HelperError
from .slurm import SlurmError

JOBID_RE = re.compile(r"^[0-9]{1,10}(_[0-9]{1,10}|\+[0-9]{1,4})?$")
NODE_RE = re.compile(r"^[a-z][a-z0-9-]{0,62}$")
QOS_RE = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")


def mfa_session_required(fn):
    """Admin pages need a session that was established with an OTP."""
    @functools.wraps(fn)
    def wrapper(*a, **kw):
        if current_app.pihpc_cfg.cluster.get("admin_requires_mfa", True) and not session.get("mfa"):
            flash("Administrative access requires multi-factor authentication. "
                  "Enroll MFA below, then sign out and back in.", "warn")
            return redirect(url_for("account") + "#mfa")
        # pihpc-admin refuses admin actions without the token from an OTP login
        if not g.get("admin_token"):
            flash("Your administrator session has expired or predates your admin rights. "
                  "Sign out and back in with your one-time password.", "warn")
            return redirect(url_for("account"))
        return fn(*a, **kw)
    return wrapper


def admin_view(fn):
    return admin_required(mfa_session_required(fn))


def form(name, default=""):
    return (request.form.get(name) or default).strip()


def checkbox(name):
    return request.form.get(name) in ("on", "1", "true", "yes")


def register(app):
    def refresh_slurm():
        app.collector._safe("slurm", app.collector.refresh_slurm)
        app.collector._publish()

    @app.route("/admin")
    @admin_view
    def admin_home():
        st = app.collector.snapshot()
        nodes = app.collector.merged_nodes(st)
        summary = app.collector.summary(st, nodes)
        try:
            audit = app.helper.call("audit-log", g.user, limit=25).get("entries", [])
        except HelperError as exc:
            audit = []
            flash("Audit log unavailable: %s" % exc, "warn")
        users = app.directory.list_users()
        groups = app.directory.managed_groups()
        return render_template("admin_home.html", summary=summary, audit=audit,
                               n_users=len(users), n_locked=sum(u["locked"] for u in users),
                               n_projects=sum(1 for g_ in groups if g_["project"]),
                               n_groups=sum(1 for g_ in groups if not g_["project"]),
                               errors=st["errors"])

    @app.route("/admin/audit")
    @admin_view
    def admin_audit():
        try:
            audit = app.helper.call("audit-log", g.user, limit=500).get("entries", [])
        except HelperError as exc:
            audit = []
            flash("Audit log unavailable: %s" % exc, "error")
        return render_template("admin_audit.html", audit=audit)

    # ------------------------------------------------------------ users
    @app.route("/admin/users", methods=["GET", "POST"])
    @admin_view
    def admin_users():
        if request.method == "POST":
            user = form("username").lower()
            if not USER_RE.match(user):
                flash("Usernames must match ^[a-z][a-z0-9_-]{1,31}$.", "error")
                return redirect(url_for("admin_users"))
            res = helper_call("user-add", None, user=user,
                              password=form("password") or None,
                              name=form("name") or None, email=form("email") or None,
                              project=form("project") or None, admin=checkbox("admin"),
                              must_change=checkbox("must_change"))
            if res:
                flash("Created %s (uid %s), home %s." % (user, res.get("uidNumber"), res.get("home")),
                      "ok")
                if res.get("initial_password"):
                    # Shown once on this page, never in the (cookie-stored) flash messages
                    slip = {"accounts": [{"user": user, "password": res["initial_password"]}],
                            "project": form("project") or None, "expires": None}
                    net = app.pihpc_cfg.cluster.get("attendee_net") or {}
                    return render_template("admin_event_slips.html", res=slip, net=net)
                return redirect(url_for("admin_user", user=user))
            return redirect(url_for("admin_users"))
        q = (request.args.get("q") or "").strip().lower()
        users = app.directory.list_users()
        if q:
            users = [u for u in users if q in u["uid"].lower() or q in (u["name"] or "").lower()
                     or q in (u["mail"] or "").lower()]
        admins = set((app.directory.get_group(app.pihpc_cfg.cluster.get("admin_group", "pihpc_admins"))
                      or {"members": []})["members"])
        projects = [g_ for g_ in app.directory.managed_groups() if g_["project"]]
        return render_template("admin_users.html", users=users, q=q, admins=admins, projects=projects)

    # ------------------------------------------------------------ event accounts
    @app.route("/admin/events", methods=["GET", "POST"])
    @admin_view
    def admin_events():
        projects = [g_ for g_ in app.directory.managed_groups() if g_["project"]]
        if request.method == "POST" and form("action") == "create":
            try:
                count = int(form("count", "0"))
            except ValueError:
                count = 0
            res = helper_call("user-bulk-add", None, prefix=form("prefix").lower(), count=count,
                              project=form("project") or None, expires=form("expires"),
                              must_change=checkbox("must_change"), _timeout=900)
            if res:
                flash("Created %d accounts. The passwords are shown only on this page: print "
                      "it now." % len(res["accounts"]), "ok")
                net = app.pihpc_cfg.cluster.get("attendee_net") or {}
                return render_template("admin_event_slips.html", res=res, net=net)
            return redirect(url_for("admin_events"))
        if request.method == "POST" and form("action") == "purge":
            try:
                grace = int(form("grace_days", "0"))
            except ValueError:
                grace = -1
            res = helper_call("users-purge-expired", None, grace_days=grace, dry_run=False,
                              _timeout=900)
            if res:
                flash("Deleted %d expired account(s) and their files: %s" % (
                    len(res["purged"]), ", ".join(res["purged"]) or "none"), "ok")
            return redirect(url_for("admin_events"))
        users = [u for u in app.directory.list_users() if u.get("expires")]
        today = datetime.date.today().isoformat()
        purge_days = int(app.pihpc_cfg.cluster.get("event_purge_days", 7))
        return render_template("admin_events.html", users=users, projects=projects, today=today,
                               purge_days=purge_days)

    @app.route("/admin/users/<user>")
    @admin_view
    def admin_user(user):
        if not USER_RE.match(user):
            abort(404)
        info = app.directory.get_user(user)
        if not info:
            abort(404)
        groups = app.directory.groups_of(user)
        all_groups = app.directory.managed_groups()
        assocs, slurm_err = [], None
        if app.pihpc_cfg.accounting:
            try:
                assocs = app.collector.slurm.user_assocs(user)
            except SlurmError as exc:
                slurm_err = str(exc)
        try:
            mfa = app.helper.call("mfa-verify", g.user, user=user).get("enrolled")
        except HelperError:
            mfa = None
        jobs = [j for j in app.collector.snapshot()["jobs"] if j["user"] == user]
        return render_template("admin_user.html", info=info, groups=groups, all_groups=all_groups,
                               assocs=assocs, slurm_err=slurm_err, mfa=mfa, jobs=jobs)

    @app.route("/admin/users/<user>/<action>", methods=["POST"])
    @admin_view
    def admin_user_action(user, action):
        if not USER_RE.match(user):
            abort(404)
        back = redirect(url_for("admin_user", user=user))
        # Lock, delete, password reset and MFA reset end the user's portal sessions
        if action in ("lock", "delete", "password", "mfa-reset"):
            app.sessions.revoke_user(user)
        if action == "lock":
            helper_call("user-mod", "Locked %s." % user, user=user, lock=True)
        elif action == "unlock":
            helper_call("user-mod", "Unlocked %s." % user, user=user, lock=False)
        elif action == "password":
            pw = request.form.get("password", "")
            if not pw:
                flash("Enter a new password.", "error")
            else:
                helper_call("user-passwd", "Password for %s reset." % user, user=user, password=pw,
                            must_change=checkbox("must_change"))
        elif action == "expires":
            helper_call("user-mod", "End date updated.", user=user, expires=form("expires"))
        elif action == "mfa-reset":
            helper_call("mfa-reset", "MFA for %s reset; they must enroll again." % user, user=user)
        elif action == "default-project":
            helper_call("user-mod", "Default project updated.", user=user,
                        default_project=form("project"))
        elif action == "profile":
            args = {"user": user}
            if form("name"):
                args["name"] = form("name")
            args["email"] = form("email")
            if form("shell"):
                args["shell"] = form("shell")
            helper_call("user-mod", "Profile updated.", **args)
        elif action == "membership":
            grp = form("group")
            op = form("op", "add")
            target = app.directory.get_group(grp)
            if not target or op not in ("add", "remove"):
                abort(400)
            sub, key = ("project-member", "project") if target["project"] else ("group-member", "group")
            helper_call(sub, "%s %s %s %s." % ("Added" if op == "add" else "Removed", user,
                                               "to" if op == "add" else "from", grp),
                        **{key: grp, "user": user, "action": op})
        elif action == "delete":
            if form("confirm") != user:
                flash("Type the username to confirm deletion.", "error")
                return back
            if helper_call("user-del", "Deleted %s." % user, user=user, purge=checkbox("purge")):
                return redirect(url_for("admin_users"))
        else:
            abort(404)
        return back

    # ------------------------------------------------------------ groups/projects
    @app.route("/admin/groups", methods=["GET", "POST"])
    @admin_view
    def admin_groups():
        if request.method == "POST":
            name = form("name").lower()
            kind = form("kind", "project")
            members = [m.strip() for m in form("members").replace(",", " ").split() if m.strip()]
            if not USER_RE.match(name) or any(not USER_RE.match(m) for m in members):
                flash("Names must match ^[a-z][a-z0-9_-]{1,31}$.", "error")
                return redirect(url_for("admin_groups"))
            if kind == "project":
                helper_call("project-add", "Project %s created (LDAP group, Slurm account, $CFS)." % name,
                            project=name, description=form("description") or None, members=members)
            else:
                helper_call("group-add", "Group %s created." % name, group=name,
                            description=form("description") or None, members=members)
            return redirect(url_for("admin_groups"))
        groups = app.directory.managed_groups()
        return render_template("admin_groups.html", groups=groups,
                               users=[u["uid"] for u in app.directory.list_users()])

    @app.route("/admin/groups/<name>", methods=["GET", "POST"])
    @admin_view
    def admin_group(name):
        if not USER_RE.match(name):
            abort(404)
        grp = app.directory.get_group(name)
        if not grp:
            abort(404)
        if request.method == "POST":
            op = form("op")
            if op in ("add", "remove"):
                user = form("user").lower()
                if not USER_RE.match(user):
                    flash("Invalid username.", "error")
                else:
                    sub, key = ("project-member", "project") if grp["project"] else ("group-member", "group")
                    helper_call(sub, "%s %s." % ("Added" if op == "add" else "Removed", user),
                                **{key: name, "user": user, "action": op})
            elif op == "delete":
                if form("confirm") != name:
                    flash("Type the group name to confirm deletion.", "error")
                elif helper_call("group-del", "Deleted %s." % name, group=name):
                    return redirect(url_for("admin_groups"))
            else:
                abort(400)
            return redirect(url_for("admin_group", name=name))
        jobs = [j for j in app.collector.snapshot()["jobs"] if j["account"] == name]
        return render_template("admin_group.html", grp=grp, jobs=jobs,
                               users=[u["uid"] for u in app.directory.list_users()],
                               admin_group=app.pihpc_cfg.cluster.get("admin_group", "pihpc_admins"))

    # ------------------------------------------------------------ jobs
    @app.route("/admin/jobs", methods=["GET", "POST"])
    @admin_view
    def admin_jobs():
        if request.method == "POST":
            jid = form("job_id")
            action = form("action")
            qos = form("qos") or None
            if not JOBID_RE.match(jid) or action not in ("cancel", "hold", "release", "requeue", "qos"):
                abort(400)
            if action == "qos" and (not qos or not QOS_RE.match(qos)):
                flash("Choose a QOS.", "error")
            elif helper_call("job-action", "Job %s: %s done." % (jid, action), job_id=jid,
                             action=action, qos=qos if action == "qos" else None):
                refresh_slurm()
            return redirect(url_for("admin_jobs", **request.args))
        st = app.collector.snapshot()
        jobs = st["jobs"]
        f_user = (request.args.get("user") or "").strip()
        f_state = (request.args.get("state") or "").strip().upper()
        if f_user:
            jobs = [j for j in jobs if j["user"] == f_user]
        if f_state:
            jobs = [j for j in jobs if j["state"] == f_state]
        return render_template("admin_jobs.html", jobs=jobs, history=st["history"][:50],
                               qos=st["qos"], f_user=f_user, f_state=f_state)

    # ------------------------------------------------------------ nodes
    @app.route("/admin/nodes", methods=["GET", "POST"])
    @admin_view
    def admin_nodes():
        if request.method == "POST":
            node = form("node")
            action = form("action")
            if not NODE_RE.match(node) or action not in ("drain", "resume"):
                abort(400)
            reason = form("reason") or None
            if action == "drain" and not reason:
                flash("A reason is required to drain a node.", "error")
            elif helper_call("node-action", "%s: %s done." % (node, action), node=node,
                             action=action, reason=reason if action == "drain" else None):
                refresh_slurm()
            return redirect(url_for("admin_nodes"))
        nodes = [n for n in app.collector.merged_nodes() if n.get("slurm")]
        return render_template("admin_nodes.html", nodes=nodes)
