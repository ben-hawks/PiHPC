"""LDAP access for the portal.

* ``authenticate`` performs a simple bind as the user over StartTLS (the only
  thing the portal ever does with a user's password).
* Read-only lookups (user lists, group membership) use an anonymous bind, or a
  read-only bind DN if ``ldap.bind_dn`` / ``ldap.bind_password_file`` are set
  in cluster.json. All writes go through pihpc-admin, never through here.
"""

import datetime
import os
import re
import ssl
import threading
import time

import ldap3
from ldap3.utils.conv import escape_filter_chars

USER_RE = re.compile(r"^[a-z][a-z0-9_-]{1,31}$")

USER_ATTRS = ["uid", "cn", "uidNumber", "gidNumber", "homeDirectory", "loginShell",
              "shadowExpire", "mail", "departmentNumber", "shadowLastChange", "description"]
EXPIRY_STASH = "pihpc-expiry:"   # pihpc-admin keeps a locked account's expiry day here
GROUP_ATTRS = ["cn", "gidNumber", "memberUid", "description"]


class LdapError(RuntimeError):
    pass


def _first(entry, key, default=""):
    v = entry.get(key)
    if isinstance(v, list):
        return v[0] if v else default
    return default if v is None else v


class Directory:
    def __init__(self, config):
        self.cfg = config
        self._cache = {}
        self._lock = threading.Lock()

    # -- connections -------------------------------------------------------
    def _server(self):
        L = self.cfg.ldap
        tls = None
        ca = L.get("ca_cert")
        if ca and os.path.exists(ca):
            tls = ldap3.Tls(ca_certs_file=ca, validate=ssl.CERT_REQUIRED,
                            version=ssl.PROTOCOL_TLS_CLIENT)
        return ldap3.Server(L["uri"], get_info=ldap3.NONE, tls=tls, connect_timeout=5), tls

    def _connect(self, user=None, password=None):
        server, tls = self._server()
        conn = ldap3.Connection(server, user=user, password=password, auto_bind=False,
                                raise_exceptions=False, receive_timeout=10)
        try:
            conn.open()
        except Exception as exc:
            raise LdapError("cannot reach the directory server: %s" % exc)
        if conn.closed:
            raise LdapError("cannot reach the directory server")
        if tls is not None and self.cfg.ldap["uri"].startswith("ldap://"):
            if not conn.start_tls():
                raise LdapError("StartTLS to the directory server failed")
        elif self.cfg.ldap.get("require_tls", True) and self.cfg.ldap["uri"].startswith("ldap://") \
                and user is not None and not self.cfg.ldap.get("allow_plaintext", False):
            raise LdapError("refusing to send a password without TLS (no CA certificate configured)")
        return conn

    def _reader(self):
        L = self.cfg.ldap
        dn, pw = L.get("bind_dn"), None
        if dn and L.get("bind_password_file"):
            with open(L["bind_password_file"]) as fh:
                pw = fh.read().strip()
        conn = self._connect(dn, pw) if dn else self._connect()
        if not conn.bind():
            raise LdapError("directory bind failed")
        return conn

    # -- authentication ------------------------------------------------------
    def authenticate(self, user, password):
        """True if the user's password is correct (and the account not locked)."""
        if not USER_RE.match(user or "") or not password:
            return False  # empty password == unauthenticated bind: never accept
        conn = self._connect(self.cfg.user_dn(user), password)
        try:
            return bool(conn.bind())
        finally:
            try:
                conn.unbind()
            except Exception:
                pass

    # -- cached reads ----------------------------------------------------------
    def _cached(self, key, ttl, fn):
        now = time.time()
        with self._lock:
            hit = self._cache.get(key)
            if hit and now - hit[0] < ttl:
                return hit[1]
        val = fn()
        with self._lock:
            self._cache[key] = (now, val)
            if len(self._cache) > 500:
                self._cache.clear()
        return val

    def invalidate(self):
        with self._lock:
            self._cache.clear()

    def _search(self, base, flt, attrs):
        conn = self._reader()
        try:
            conn.search(base, flt, search_scope=ldap3.LEVEL, attributes=attrs)
            return [e.entry_attributes_as_dict for e in conn.entries]
        finally:
            conn.unbind()

    @staticmethod
    def _expires(e, expire):
        """Last day the account works (ISO date), or ''. shadowExpire is the day after."""
        day = None
        if expire not in ("", "1"):
            day = int(expire)
        else:
            for d in e.get("description", []) or []:
                if str(d).startswith(EXPIRY_STASH):
                    day = int(str(d)[len(EXPIRY_STASH):])
        if not day:
            return ""
        return (datetime.date(1970, 1, 1) + datetime.timedelta(days=day - 1)).isoformat()

    @classmethod
    def _user(cls, e):
        expire = str(_first(e, "shadowExpire", ""))
        return {
            "uid": _first(e, "uid"),
            "name": _first(e, "cn"),
            "uidNumber": int(_first(e, "uidNumber", 0) or 0),
            "gidNumber": int(_first(e, "gidNumber", 0) or 0),
            "home": _first(e, "homeDirectory"),
            "shell": _first(e, "loginShell"),
            "mail": _first(e, "mail"),
            "default_project": _first(e, "departmentNumber"),
            "locked": expire == "1",
            "must_change": str(_first(e, "shadowLastChange", "")) == "0",
            "expires": cls._expires(e, expire),
        }

    @staticmethod
    def _group(e):
        desc = _first(e, "description")
        return {
            "cn": _first(e, "cn"),
            "gidNumber": int(_first(e, "gidNumber", 0) or 0),
            "members": sorted(e.get("memberUid", []) or []),
            "description": desc[len("[project] "):] if desc.startswith("[project]") else desc,
            "project": desc.startswith("[project]"),
        }

    def list_users(self):
        def load():
            res = self._search(self.cfg.people_base, "(objectClass=posixAccount)", USER_ATTRS)
            return sorted((self._user(e) for e in res), key=lambda u: u["uid"])
        return self._cached("users", 15, load)

    def get_user(self, user):
        if not USER_RE.match(user or ""):
            return None
        flt = "(&(objectClass=posixAccount)(uid=%s))" % escape_filter_chars(user)
        res = self._search(self.cfg.people_base, flt, USER_ATTRS)
        return self._user(res[0]) if res else None

    def list_groups(self):
        def load():
            res = self._search(self.cfg.groups_base, "(objectClass=posixGroup)", GROUP_ATTRS)
            return sorted((self._group(e) for e in res), key=lambda g: g["cn"])
        return self._cached("groups", 15, load)

    def managed_groups(self):
        """Groups and projects in the managed GID range (not user-private groups)."""
        lo = int(self.cfg.cluster.get("project_gid_min", 60000))
        admin = self.cfg.cluster.get("admin_group", "pihpc_admins")
        return [g for g in self.list_groups() if g["gidNumber"] >= lo or g["cn"] == admin]

    def get_group(self, name):
        for g in self.list_groups():
            if g["cn"] == name:
                return g
        return None

    def groups_of(self, user):
        return [g for g in self.managed_groups() if user in g["members"]]

    def is_admin(self, user):
        def load():
            flt = "(&(objectClass=posixGroup)(cn=%s)(memberUid=%s))" % (
                escape_filter_chars(self.cfg.cluster.get("admin_group", "pihpc_admins")),
                escape_filter_chars(user))
            return bool(self._search(self.cfg.groups_base, flt, ["cn"]))
        return self._cached("admin:" + user, 30, load)
