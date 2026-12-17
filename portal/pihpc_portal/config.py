"""Configuration loading for the PiHPC portal.

Two files are read:

* ``/etc/pihpc/cluster.json`` -- the cluster description written by Ansible
  (ARCHITECTURE.md section 7). Shared with pihpc-admin and other tools.
* ``/etc/pihpc/portal.ini`` -- portal-only settings (listen address, cookie
  flags, poll intervals). Optional; every key has a default.

``PIHPC_PORTAL_CONFIG`` may point at an alternative portal.ini (development).
"""

import configparser
import json
import os

DEFAULT_PORTAL_INI = "/etc/pihpc/portal.ini"

CLUSTER_DEFAULTS = {
    "cluster_name": "pihpc",
    "domain": "pihpc.internal",
    "nodes": [],
    "ldap": {
        "uri": "ldap://ldap",
        "base_dn": "dc=pihpc,dc=internal",
        "admin_dn": "cn=admin,dc=pihpc,dc=internal",
        "users_ou": "ou=people",
        "groups_ou": "ou=groups",
        "ca_cert": "/etc/pihpc/ca.crt",
    },
    "uid_min": 20000,
    "project_gid_min": 60000,
    "admin_group": "pihpc_admins",
    "paths": {
        "homes": "/global/homes",
        "scratch": "/pscratch/sd",
        "cfs": "/global/cfs/cdirs",
        "software": "/global/common/software",
    },
    "node_exporter_port": 9100,
    "oath_file": "/etc/pihpc/users.oath",
    "ssh_user_ca_key": "/etc/pihpc/ssh/user_ca",
    "ssh_cert_validity": "+24h",
    "slurm": {"accounting": True},
}

PORTAL_DEFAULTS = {
    "cluster_json": "/etc/pihpc/cluster.json",
    "listen": "127.0.0.1",
    "port": "8080",
    "threads": "4",
    "secret_file": "/etc/pihpc/portal.secret",
    # Cookies are Secure by default because nginx terminates TLS in front of us.
    # Only the dev environment (plain http on 127.0.0.1) turns this off.
    "cookie_secure": "true",
    "session_hours": "8",
    # Number of reverse proxies in front of waitress whose X-Forwarded-* we trust.
    "trusted_proxies": "1",
    "sudo": "/usr/bin/sudo",
    "pihpc_admin": "/usr/local/sbin/pihpc-admin",
    "helper_timeout": "60",
    "slurm_interval": "10",
    "metrics_interval": "10",
    "sacct_interval": "60",
    "history_minutes": "30",
    "sacct_hours": "24",
    "scrape_timeout": "2",
    # auto | yes | no : use Slurm's --json output.
    "slurm_json": "auto",
    # When false, anonymous visitors see the queue without user/job names.
    "public_show_job_details": "false",
    "login_max_failures": "5",
    "login_window_seconds": "300",
    "login_ip_max_failures": "20",
    "login_user_max_failures": "30",
    "require_mfa": "false",
    "portal_title": "PiHPC",
    "sshproxy_script": "",
}


def _merge(base, override):
    out = dict(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


class Config:
    def __init__(self, portal_ini=None):
        self.portal_ini = portal_ini or os.environ.get("PIHPC_PORTAL_CONFIG", DEFAULT_PORTAL_INI)
        parser = configparser.ConfigParser(interpolation=None)
        parser.read_dict({"portal": PORTAL_DEFAULTS})
        if os.path.exists(self.portal_ini):
            parser.read(self.portal_ini)
        self._p = parser["portal"]
        self.cluster = self._load_cluster(self._p["cluster_json"])

    @staticmethod
    def _load_cluster(path):
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except FileNotFoundError:
            data = {}
        return _merge(CLUSTER_DEFAULTS, data)

    def get(self, key):
        return self._p.get(key)

    def getint(self, key):
        return self._p.getint(key)

    def getfloat(self, key):
        return self._p.getfloat(key)

    def getbool(self, key):
        return self._p.getboolean(key)

    # Convenience accessors -------------------------------------------------
    @property
    def ldap(self):
        return self.cluster["ldap"]

    @property
    def people_base(self):
        return "%s,%s" % (self.ldap["users_ou"], self.ldap["base_dn"])

    @property
    def groups_base(self):
        return "%s,%s" % (self.ldap["groups_ou"], self.ldap["base_dn"])

    def user_dn(self, user):
        return "uid=%s,%s" % (user, self.people_base)

    @property
    def nodes(self):
        return self.cluster.get("nodes", [])

    @property
    def accounting(self):
        return bool(self.cluster.get("slurm", {}).get("accounting", True))

    def read_secret(self):
        with open(self.get("secret_file"), "rb") as fh:
            secret = fh.read().strip()
        if len(secret) < 32:
            raise RuntimeError("portal secret in %s is too short (need >= 32 bytes)"
                               % self.get("secret_file"))
        return secret
