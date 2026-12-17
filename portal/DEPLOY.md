# Deploying the PiHPC portal and `pihpc-admin`

This is what the Ansible role (head node) has to provide. Everything below was
exercised in the single-node dev environment `tests/dev-cluster.sh`, which
installs the same files the same way. Read that script for a working example
of each step.

The portal runs **only on the head node** (`portal` alias). `pihpc-admin` must run
on the head, because it writes the NFS-exported home, scratch and CFS
directories locally, talks to slurmdbd with `sacctmgr`, and holds the SSH user
CA key.

## 1. Debian packages

All of these are in Debian bookworm and trixie (arm64 and armhf), so they go
into the offline repo. Nothing is installed with pip.

| Package | Why |
|---|---|
| `python3` (≥ 3.9) | runtime (bookworm 3.11, trixie 3.13) |
| `python3-flask` | web framework (bookworm 2.2, trixie 3.1; both tested APIs only) |
| `python3-ldap3` | LDAP bind/search (portal) and writes (pihpc-admin) |
| `python3-waitress` | WSGI server |
| `sudo` | the single privilege path to `pihpc-admin` |
| `openssh-client` | `ssh-keygen` (cert signing in pihpc-admin; key generation in the portal) |
| `slurm-client` | `squeue`, `sacct`, `scontrol`, `sacctmgr`, `sshare` (portal polls; pihpc-admin acts) |
| `munge` | already present on the head for Slurm; the portal user needs the munge socket |
| `sssd` (already on every node) | NSS for LDAP users: `runuser` in pihpc-admin and slurmctld uid lookups |
| `util-linux` | `runuser` (essential package) |
| `nginx` | TLS termination and reverse proxy (also serves the offline apt repo) |
| `prometheus-node-exporter` | **every node**; the portal scrapes it |

`python3-cryptography` is **not** needed (TOTP and QR codes are implemented with the stdlib).

## 2. Service user

```
useradd --system --home-dir /var/lib/pihpc_portal --create-home --shell /usr/sbin/nologin \
        --comment "PiHPC portal" pihpc_portal
```

* Local system account, **not** in LDAP and not in `pihpc_admins`. Do not add it to
  `adm`, `sudo`, `munge`, or `slurm`.
* It must be able to run the Slurm client commands. Plain munge auth is enough.
  If you set `PrivateData=jobs,usage` in slurm.conf, the portal only sees its own
  jobs. Leave `PrivateData` unset (production centres usually show everyone's jobs too).

## 3. Files

| Path | Owner / mode | Content |
|---|---|---|
| `/usr/local/lib/pihpc/portal/pihpc_portal/` | root:root, dirs 0755, files 0644 | copy of `portal/pihpc_portal/` (no `__pycache__`) |
| `/usr/local/sbin/pihpc-admin` | root:root **0755** | copy of `tools/pihpc-admin` (shebang `#!/usr/bin/python3 -I`) |
| `/usr/local/share/pihpc/sshproxy.sh` | root:root 0644 | copy of `tools/sshproxy.sh`, served at `/sshproxy.sh` |
| `/etc/pihpc/cluster.json` | root:root 0644 | ARCHITECTURE.md §7 schema (optional extra keys below) |
| `/etc/pihpc/portal.ini` | root:root 0644 | portal settings (below) |
| `/etc/pihpc/portal.secret` | **root:pihpc_portal 0640** | ≥ 32 random bytes, e.g. `head -c 48 /dev/urandom \| base64` |
| `/etc/pihpc/ldap-admin.secret` | root:root **0600** | LDAP `admin_dn` password (single line) |
| `/etc/pihpc/users.oath` | root:root **0600** | pam_oath users file; create empty |
| `/etc/pihpc/ssh/user_ca` (+ `.pub`) | root:root **0600** (dir 0700) | `ssh-keygen -t ed25519 -N '' -f …/user_ca` |
| `/etc/pihpc/ca.crt` | root:root 0644 | internal CA; enables StartTLS to slapd |
| `/var/log/pihpc/` | root:adm 0750 | `audit.log` (0640) is created by pihpc-admin |
| `/var/lib/pihpc/` | root:root 0700 | pihpc-admin state: `mfa-state.json` (replay/failure counters), `mfa-pending.json` |
| `/etc/sudoers.d/pihpc_portal` | root:root 0440 | the rule in §4. Validate with `visudo -cf` |
| `/etc/systemd/system/pihpc_portal.service` | root:root 0644 | §6 |
| `/etc/logrotate.d/pihpc-audit` | root:root 0644 | §8 |

`pihpc-admin` also uses `/run/lock/pihpc-admin.lock` (created automatically)
and `/etc/skel` (copied into new homes).

### `cluster.json` keys used beyond the §7 example (all optional)

| Key | Default | Meaning |
|---|---|---|
| `portal_user` | `pihpc_portal` | the only sudo user whose `--caller` pihpc-admin trusts |
| `uid_max` | `project_gid_min - 1` | top of the managed user UID range (user-private GID = UID) |
| `gid_max` | `99999` | top of the managed group/project GID range |
| `admin_requires_mfa` | `true` | admin pages need a session established with an OTP |
| `password_min_length` | `10` | password policy (also needs 3 character classes, or 16+ characters) |
| `mfa_issuer` | `PiHPC` | issuer label in authenticator apps |
| `ldap.bind_dn`, `ldap.bind_password_file` | anonymous | read-only bind for the portal's searches, if slapd forbids anonymous reads |
| `ldap.allow_plaintext` | `false` | the portal refuses to send passwords over `ldap://` without `ca_cert` |

Every node in `nodes[]` needs an `ip` (or a resolvable `name`). The portal
scrapes `http://<ip>:<node_exporter_port>/metrics` and uses the node with
role `head` for filesystem usage of `paths.*`.

### `/etc/pihpc/portal.ini`

```ini
[portal]
listen = 127.0.0.1
port = 8080
threads = 4
cookie_secure = true        ; TLS is terminated by nginx
trusted_proxies = 1         ; exactly one proxy (nginx) in front: trust its X-Forwarded-*
slurm_interval = 10         ; squeue/scontrol poll (s), served from cache
metrics_interval = 10       ; node-exporter scrape (s)
sacct_interval = 60
history_minutes = 30        ; sparkline length
public_show_job_details = false   ; anonymous visitors see the queue without user/job names
login_max_failures = 5      ; per user and address, per window
login_window_seconds = 300
login_ip_max_failures = 20  ; per address, any users
login_user_max_failures = 30 ; per user, from any address
```

The rest of the keys and their defaults are in `pihpc_portal/config.py`
(`PORTAL_DEFAULTS`). `PIHPC_PORTAL_CONFIG` or `--config` select another file.

## 4. Sudo rule (exact)

```
# /etc/sudoers.d/pihpc_portal
Defaults:pihpc_portal !requiretty
pihpc_portal ALL=(root) NOPASSWD: /usr/local/sbin/pihpc-admin *
```

The portal calls `sudo -n /usr/local/sbin/pihpc-admin <sub> --caller <user> --json-args -`
and sends the JSON arguments on **stdin**, so passwords and OTPs never appear in
`ps` or the sudo log. `sudo`'s `env_reset` default must stay on; pihpc-admin trusts
`SUDO_USER`.

Optional: you can also let `pihpc_admins` members run the helper on the head
(`%pihpc_admins ALL=(root) /usr/local/sbin/pihpc-admin *`). In that case pihpc-admin
ignores `--caller` and acts as `SUDO_USER`.

## 5. What pihpc-admin enforces (so the role must not weaken it)

* Must run as root (exit 3 otherwise). Only `portal_user` may name a different `--caller`.
* Admin-only subcommands re-check `memberUid` of `admin_group` in LDAP, and that
  the caller is not locked.
* Self-service subcommands check that the caller is the target user. `ssh-sign`
  re-verifies the password with an LDAP bind and the TOTP. A self password
  change verifies the old password.
* Strict JSON-argument validation (unknown keys are rejected). Subprocesses use
  argument lists only, with a fixed `PATH`.
* It refuses to touch names or ids present in the local `/etc/passwd` or
  `/etc/group`, or outside `[uid_min, uid_max]` and `[project_gid_min, gid_max]`.
  It refuses to delete `admin_group`, to lock or delete yourself, or to remove
  yourself from `admin_group`.
* Every call that changes state, plus every refused one, is appended to
  `/var/log/pihpc/audit.log` (JSON lines, secrets redacted). It is also
  sent to syslog (`authpriv`), which rsyslog forwards.
* Lock = `shadowExpire: 1` + `!` prefix on `userPassword` (so LDAP binds fail).
  For SSH certificates to stop working on a locked account, SSSD on login nodes
  must enforce `shadowExpire`:
  `access_provider = ldap`, `ldap_access_order = expire`,
  `ldap_account_expire_policy = shadow`. sshd runs the PAM account phase for
  certificate logins too (`UsePAM yes`).
* `user-add` waits until the new user resolves through SSSD before it creates
  the Slurm association. If it didn't, slurmctld would store the association
  with uid "nobody" and the user couldn't submit. **sssd must be running on the
  head.** `sss_cache` (package `sssd-tools`) is used to flush caches if present.

## 6. systemd unit

```ini
# /etc/systemd/system/pihpc_portal.service
[Unit]
Description=PiHPC web portal
After=network-online.target slapd.service slurmctld.service
Wants=network-online.target

[Service]
Type=simple
User=pihpc_portal
Group=pihpc_portal
Environment=PYTHONPATH=/usr/local/lib/pihpc/portal
Environment=PYTHONDONTWRITEBYTECODE=1
Environment=PIHPC_PORTAL_CONFIG=/etc/pihpc/portal.ini
ExecStart=/usr/bin/python3 -m pihpc_portal
Restart=on-failure
RestartSec=5
# Memory: about 40-60 MB RSS; cap it on a 1 GB Pi 3B+.
MemoryMax=200M
TasksMax=64
UMask=0077
PrivateTmp=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
# AF_NETLINK: sudo sends audit messages over netlink.
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6 AF_NETLINK
# DO NOT set NoNewPrivileges=, ProtectSystem=, ProtectHome=, ReadOnlyPaths= or
# RestrictSUIDSGID=: pihpc-admin runs through sudo (setuid) inside this unit's
# mount namespace and must write /etc/pihpc, /var/lib/pihpc,
# /var/log/pihpc, /global/homes, /pscratch and /global/cfs.

[Install]
WantedBy=multi-user.target
```

Health check: `curl -fs http://127.0.0.1:8080/healthz` → `ok`.

## 7. nginx (TLS termination, reverse proxy)

```nginx
server {
    listen 80;
    server_name portal portal.pihpc.internal;
    location /pihpc/ { root /srv; autoindex on; }   # offline apt repo (plain http by design)
    location / { return 301 https://$host$request_uri; }
}
server {
    listen 443 ssl;
    server_name portal portal.pihpc.internal;
    ssl_certificate     /etc/pihpc/pki/portal.crt;   # signed by the internal CA
    ssl_certificate_key /etc/pihpc/pki/portal.key;
    ssl_protocols TLSv1.2 TLSv1.3;
    client_max_body_size 64k;
    server_tokens off;

    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_set_header Host              $host;
        proxy_set_header X-Forwarded-For   $remote_addr;   # overwrite, don't append
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Forwarded-Host  $host;
        proxy_set_header X-Forwarded-Port  $server_port;
        proxy_read_timeout 90s;          # pihpc-admin calls may take a few seconds
    }
}
```

The portal sets CSP, X-Frame-Options, nosniff, Referrer-Policy,
Permissions-Policy and COOP itself. It also sends HSTS when
`X-Forwarded-Proto` is `https`. The login rate limiter keys on the client
address, so `X-Forwarded-For` must be set by nginx as above and
`trusted_proxies = 1`. In `gateway` mode, only 443 (and 22 on login nodes) may
be exposed by nftables. The backend port 8080 listens on 127.0.0.1 only.

## 8. Other pieces the role should install

* **Audit log rotation** `/etc/logrotate.d/pihpc-audit`:
  `/var/log/pihpc/audit.log { weekly rotate 52 compress missingok notifempty create 0640 root adm }`
  The portal reads only the newest 1 MB (via `pihpc-admin audit-log`).
* **Throttling metric** on every node: a systemd timer, every 30 s, that writes
  `pihpc_throttled <decimal vcgencmd get_throttled bitmask>` to
  `/var/lib/prometheus/node-exporter/pihpc.prom` (atomically via a temp
  file and `mv`). Start node-exporter with
  `--collector.textfile.directory=/var/lib/prometheus/node-exporter`. The
  portal also understands `node_hwmon_in_lcrit_alarm_volts` (rpi_volt
  under-voltage) without it.
* **node-exporter reachability**: nftables must allow tcp/9100 from the head to every node.
* **SSH CA on login nodes**: copy `/etc/pihpc/ssh/user_ca.pub` to
  `/etc/ssh/pihpc_user_ca.pub` and set
  `TrustedUserCAKeys /etc/ssh/pihpc_user_ca.pub`. Principals = username
  (the default), certificate key ID `<user>@<cluster_name>`, validity
  `ssh_cert_validity`.
* **pam_oath on login nodes** (`usersfile=/etc/pihpc/users.oath window=1 digits=6`).
  The file is maintained on the head by pihpc-admin (atomic replace, 0600). If a
  login node is not the head, sync it root-to-root (for example a root-only
  rsync on a short timer). Never export it over NFS.
* **CA for clients**: publish `/etc/pihpc/ca.crt` (e.g. at
  `https://portal/ca.crt` through nginx) so `sshproxy.sh -c ca.crt` can verify
  the portal on an isolated network.

## 9. Running and testing by hand

```
sudo -u pihpc_portal env PYTHONPATH=/usr/local/lib/pihpc/portal python3 -m pihpc_portal --config /etc/pihpc/portal.ini
cd TinySetup/portal && python3 -m unittest discover -s tests     # unit tests (stdlib unittest)
sudo TinySetup/tests/dev-cluster.sh start                          # full single-node dev cluster
```
