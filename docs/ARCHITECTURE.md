# PiHPC cluster architecture

PiHPC is a Raspberry Pi cluster for teaching, built on ORNL's Tiny Titan. People should be able to log in, submit jobs,
explore, and break things, in an environment that works like a production HPC centre. The design
follows **NERSC Perlmutter**, scaled down to Pis. Where we cut a corner (NFS instead of Lustre,
for example), we keep the user-facing interface the same.

Target hardware and OS: a Raspberry Pi 4 (8 GB, with a USB SSD) as the head node and Raspberry Pi 3B
or newer for login and compute nodes. Every node runs the same Raspberry Pi OS release (Bookworm or
Trixie) and the same architecture, 64-bit by default. Configuration lives in `/etc/pihpc`. Ansible
variables (`pihpc_*`) and helper commands (`pihpc-admin`, …) share the `pihpc` prefix. The cluster must work on a
**totally isolated network**, with no internet access after a one-time staging step.

## 1. Node roles

| Role      | Perlmutter analogue     | Services                                                                 |
|-----------|-------------------------|--------------------------------------------------------------------------|
| `head`    | management/service nodes| slurmctld, slurmdbd + MariaDB, OpenLDAP, NFS server, chrony server, dnsmasq, internal CA, SSH CA, rsyslog server, offline apt repo, web portal (nginx) |
| `login`   | `login01..40`           | user SSH entry point (password+OTP or sshproxy cert), Lmod, fail2ban, per-user resource limits |
| `vis`     | (vis / workflow nodes)  | slurmd in the `vis` partition; owns the display; runs the demo render rank |
| `compute` | `nid00xxxx`             | slurmd in the `cpu` partition; SSH only through `pam_slurm_adopt` |

Roles are Ansible inventory groups and can overlap. The default inventory is the 31-Pi travel build
([PACKING.md](PACKING.md)):

| Host       | Board        | Roles        | Cluster IP    | Attendee IP |
|------------|--------------|--------------|---------------|-------------|
| `head01`   | Pi 4, 8 GB   | head         | 10.10.0.1     | 10.20.0.1   |
| `login01`  | Pi 3B        | login, vis   | 10.10.0.2     | 10.20.0.2   |
| `login02`  | Pi 3B        | login        | 10.10.0.3     | 10.20.0.3   |
| `nid0001`  | Pi 3B        | compute      | 10.10.0.101   |             |
| …          |              | compute      | …             |             |
| `nid0028`  | Pi 3B        | compute      | 10.10.0.128   |             |

`inventory/small.yml` is a 9-Pi layout, where `login01` is head, login and vis and `nid0001`–`nid0008`
are compute. When the head and the login node are separate hosts, the head pushes the pam_oath
secrets file (`users.oath`) to each login node whenever `pihpc-admin` changes it. The push uses SSH
with a key that can only run a forced command that replaces that one file.

`/etc/hosts` gives service aliases, so configuration names services rather than machines:
`slurmctl`, `slurmdb`, `ldap`, `nfs`, `ntp`, `portal`, `repo`. Each resolves to the head node.
`login` resolves to every login node, like `perlmutter.nersc.gov`. The domain is `pihpc.internal`:
`.local` belongs to mDNS, and macOS and Linux laptops would not ask dnsmasq for it.

## 2. Networking (`pihpc_network_mode`)

* `isolated` (default): no route to the internet. Packages come from the head node's offline repo
  (§9). Time comes from the head's chrony in `local stratum 8` mode, seeded from the Ansible
  controller's clock on every run. DNS is dnsmasq on the head.
* `gateway`: the head is dual-homed. `wlan0` (or a USB NIC) faces the outside, and `eth0` is the
  private cluster network. The head NATs outbound traffic for package updates. Compute nodes are
  never reachable from outside.
* `flat`: every node sits on an existing LAN with a router. This is the simplest option, but the
  least realistic.

### Attendee network

People at the booth do not join the cluster network. Their laptops plug into table switches that
feed a separate **user switch**, on 10.20.0.0/24. Only `head01` and the login nodes join it, each
through a USB Ethernet adapter (`pihpc_user_iface`, `eth1`). It is on whenever the head has a
`pihpc_user_ip` in the inventory. It works in every `pihpc_network_mode`.

| Zone | Subnet | Who is on it | What it can reach |
|---|---|---|---|
| Cluster | 10.10.0.0/24, core switch | every node, the admin laptop | everything, per role |
| Attendee | 10.20.0.0/24, user switch | laptops, `head01`, login nodes | the head's HTTP/HTTPS, DNS, NTP and DHCP; SSH on the login nodes |

* **No routing.** IP forwarding stays off on the login nodes, and the head forwards only in
  `gateway` mode, from the cluster network out. A laptop has no route to 10.10.0.0/24.
* **DHCP** for laptops: 10.20.0.50–250, 4-hour leases, DNS and NTP from 10.20.0.1, and **no
  default route**, so laptops keep using the venue Wi-Fi for the internet.
* **DNS answers by network.** dnsmasq's `localise-queries` returns the address on the network the
  question came in on: `portal` is 10.20.0.1 to a laptop and 10.10.0.1 to a node, and `login`
  returns both login nodes' addresses on either side.
* **Firewall.** Rules that trust cluster addresses are bound to the cluster interface
  (`iifname`), so a laptop that spoofs a node address gets nothing. Login SSH is rate limited
  per source address (`pihpc_ssh_rate`, 10 new connections a minute, burst 20). The head's
  attendee interface accepts only web, DNS, NTP and DHCP, and its sshd allows only the admin
  groups.
* **Trust.** The head's certificate also names 10.20.0.1. Port 80 serves `/ca.crt` and
  `/ssh_known_hosts` (the SSH host CA as an `@cert-authority` line), and redirects everything
  else to HTTPS. Ansible writes a sign with both fingerprints to `secrets/booth-fingerprints.txt`
  so attendees can check what they downloaded.

Tested with network namespaces: a laptop gets a lease in the pool with no router option, names
resolve per network, the head drops SSH, Slurm and NFS from the attendee side and from a spoofed
node address, and one laptop is cut off after 21 quick SSH connections while nodes are not.

### Addressing

Every node gets static addressing through NetworkManager (`nmcli`). In `isolated` and `gateway` modes the head
also serves provisioning DHCP (dnsmasq) with a reservation per inventory host, keyed on the hostname set in
Raspberry Pi Imager, so freshly flashed nodes come up at their final address before Ansible ever runs.

## 3. Identity and access

* **LDAP** (OpenLDAP `slapd` on the head) is the single source of users and groups. Every node runs
  **SSSD** against it over StartTLS with the internal CA. UIDs and GIDs come from the managed range
  (users `20000+`, projects `60000+`) and match on every node.
* The admin account created by Raspberry Pi Imager (`pihpc_admin_user`, UID 1000) is local-only. It is
  used by Ansible and never by cluster users.
* **Projects**, as on NERSC: `m0001`, `m0002`, … Each is an LDAP posixGroup, a Slurm account
  (`sacctmgr`), and a `$CFS` directory. A user's default project is their default Slurm account.
* Admins are members of the LDAP group `pihpc_admins`. That group grants access to the admin portal and
  `sudo` on login nodes.
* **MFA**: TOTP via `pam_oath` on login nodes. The OATH secrets file is `/etc/pihpc/users.oath`,
  root-only, managed by `pihpc-admin`. Users enroll on the web portal, as on NERSC's Iris.
* **sshproxy**: modelled on NERSC's. A user authenticates to the portal with password + OTP and
  receives an SSH certificate valid for 24 hours, signed by the cluster's SSH user CA. Login nodes
  trust it through `TrustedUserCAKeys`. A client script `sshproxy.sh` is downloadable from the portal.
* **Must change password**: a password set by staff (new account or reset) sets `shadowLastChange=0`.
  Until the user sets their own, the portal allows only *My account*, `pihpc-admin ssh-sign` and
  `mfa-enroll` refuse, and SSH login is refused in the PAM account phase by `pihpc-pwcheck`
  (`pam_exec`, which also runs for certificate logins). `pihpc-pwcheck` fails open if LDAP is down.
* **Event accounts** have an end date: `shadowExpire` is the day after the last day. SSSD
  (`ldap_account_expire_policy = shadow`) refuses expired accounts, and the portal and `ssh-sign`
  check it too, because an LDAP bind ignores it. Locking an account sets `shadowExpire=1` and keeps
  the real end date in `description: pihpc-expiry:<day>` until unlock. Admins create them in bulk
  on the portal's *Event accounts* page (`user-bulk-add`: `ws01`, `ws02`, … with printable
  slips). A daily timer on the head (`pihpc-account-purge`, 04:15) runs `users-purge-expired`,
  which deletes accounts whose end date is more than `pihpc_event_purge_days` (7) days past,
  with their `$HOME` and `$SCRATCH`. Admins, the kiosk user and accounts without an end date are never purged.

## 4. Security layers

| Layer              | Implementation                                                                 |
|--------------------|--------------------------------------------------------------------------------|
| Perimeter          | Compute and head services are reachable only on the cluster network. Attendees reach only SSH on the login nodes and HTTPS (portal), from their own network. In `gateway` mode the same two are exposed outside. |
| Host firewall      | nftables on every node with default-drop input and per-role service allow lists from the cluster subnet, bound to the cluster interface. Per-source SSH rate limit on login nodes. |
| SSH                | No root login; key/cert auth everywhere. Password + OTP only on login nodes. Compute nodes allow users only through `pam_slurm_adopt`. fail2ban on login nodes. Host keys are signed by the SSH host CA (no TOFU prompts). |
| Auth transport     | Internal CA. LDAP StartTLS required by SSSD; portal HTTPS (nginx).             |
| Slurm              | munge authentication; cgroup v2 confinement (cores + memory); `job_submit.lua` policy; accounting enforcement (`associations,limits,qos`). |
| Storage            | NFSv4 with `root_squash`. Client mounts use `nosuid,nodev`. Software (`/global/common/software`) is read-only on clients. |
| Login node         | `hidepid=invisible` on `/proc`; systemd per-user slice limits (CPU 200%, memory 512M by default) so nobody can monopolise the login node. |
| Audit/logging      | auditd on all nodes; rsyslog forwards to the head (`/var/log/remote/<host>/`). |
| Patching           | `unattended-upgrades` in `flat`/`gateway` modes. In `isolated` mode: re-run `stage.yml` while the head has internet, then `site.yml -e pihpc_upgrade=true` upgrades every node from the offline repo. |
| Portal             | Unprivileged service user. Privileged actions go through `pihpc-admin` with a fixed sudo rule. CSRF tokens, secure cookies, login rate limiting, and an audit log of admin actions. |

## 5. Storage (Perlmutter-style paths, NFS from the head)

| Path                            | Env var    | Notes                                              |
|---------------------------------|------------|----------------------------------------------------|
| `/global/homes/<u0>/<user>`     | `$HOME`    | `<u0>` = first letter of the username. Small, backed up (nightly rsync snapshot on head, 7 kept, root-owned so they don't count against quotas). |
| `/pscratch/sd/<u0>/<user>`      | `$SCRATCH` | Purged: files not accessed in `pihpc_scratch_purge_days` (default 14) are deleted. |
| `/global/cfs/cdirs/<project>`   | `$CFS`     | Project space, group-owned, setgid.                |
| `/global/common/software`       |            | Read-only on clients. Holds Lmod modulefiles and apps (`sph`, `pibrot`). |

**Quotas.** `$HOME` and `$SCRATCH` are on the same head file system, so one kernel user quota
(`usrquota`, set up by `nfs/tasks/quota.yml`) covers both: `pihpc_quota_soft_gb` 10 /
`pihpc_quota_hard_gb` 12 GiB and 200k/250k files, with the default 7-day grace. A 10-minute
timer (`pihpc-quota-sync`) gives users without limits the default, and writes each user's numbers to
`/global/common/software/pihpc/quota/<user>` (mode 0640, group = the user), because NFSv4 clients
have no `rquotad` to ask. `showquota` on the login nodes reads that file. Limits an admin sets by
hand with `setquota` are left alone. If the kernel lacks quota support, the play warns and
`showquota` reports usage only.

## 6. Slurm (as users experience it on Perlmutter)

* `ClusterName=pihpc`. slurmctld and slurmdbd run on the head. Every node in `vis` or `compute` runs slurmd.
* Users choose a **QOS** (`-q`) and a **constraint** (`-C`), not a partition. `job_submit.lua` maps
  `-C cpu` → partition `cpu` and `-C vis` → partition `vis`. A job with no constraint is rejected
  with a Perlmutter-style message.

| QOS          | Max wall | Limits                                 | Notes                         |
|--------------|----------|----------------------------------------|-------------------------------|
| `debug`      | 30 min   | 2 nodes/job, 2 jobs/user                | high priority                  |
| `regular`    | 4 h      |                                        | default; whole nodes (exclusive) |
| `interactive`| 2 h      | 2 jobs/user (hetjob parts count), `salloc`/`srun` only | high priority                  |
| `shared`     | 4 h      | ≤ 1 node, cores shared with other jobs  | not exclusive                  |
| `premium`    | 4 h      | admin-granted                           | highest priority               |

* Accounting runs through slurmdbd: associations, QOS limits and fairshare (`sshare`), and `sacct` history.
* cgroup v2 (`proctrack/cgroup`, `task/cgroup,task/affinity`, `ConstrainRAMSpace`). Raspberry Pi
  OS needs `cgroup_enable=memory` in `cmdline.txt`; Ansible sets it.
* `pam_slurm_adopt` on compute nodes.
* Node health check (`HealthCheckProgram`): drains a node that is under-voltage, thermally
  throttled (`vcgencmd get_throttled`), missing mounts, or over temperature.
* MPI: **Open MPI with PMIx**, launched with `srun` as on Perlmutter. MPICH is available as an
  alternate module. Modules: `openmpi` (default), `mpich`, `sph`, `pibrot`, and thin modules
  for the Debian-packaged software the example jobs use: `python`, `lammps`, `espresso`, `bio`,
  `hdf5` (see `examples/modules.md`).
* License `display:1` on the vis node. The interactive demos (SPH, PiBrot) are heterogeneous jobs:
  the render rank runs on `vis` with `-L display`, and the compute ranks run on `cpu`. You can see
  them in `squeue` next to everyone else's work.
* Helper commands, as at NERSC: `sqs` (formatted queue), `showquota` (usage and quota), and the
  `iris`-style `pihpc-projects` (projects with descriptions, default project, default QOS,
  CPU-hours used and fairshare).

## 7. Web portal (head, nginx → waitress on 127.0.0.1:8080)

* **Status** (public, read-only): node states and utilisation (CPU, memory, temperature, load,
  throttling from `prometheus-node-exporter` on every node), queue, recent jobs, partitions and QOS,
  and filesystem usage. This plays the role of the NERSC status page.
* **My account** (login: LDAP password + OTP): my jobs (cancel), my projects and usage, MFA
  enrollment, sshproxy certificate, password change.
* **Admin** (`pihpc_admins` members): users (create, lock, unlock, delete, reset password/MFA), groups and
  projects (create, add/remove members, Slurm account), event accounts (bulk create with printable
  slips, end dates, purge), jobs (cancel, hold, release, requeue,
  change QOS), and nodes (drain/resume with reason). Every admin action is written to the audit log.
* The app runs as user `pihpc_portal`. Its only privilege is `sudo /usr/local/sbin/pihpc-admin <subcommand>`.
* It is built (`portal/pihpc_portal`, Flask on waitress) and installed by the `portal` role. That role
  sets up the service user, the sudo rule, a hardened systemd unit, the nginx TLS site (which also
  serves `/ca.crt`), audit log rotation, and the `users.oath` push to login nodes.
  [`portal/DEPLOY.md`](../portal/DEPLOY.md) has the details.
* Node metrics come from `prometheus-node-exporter` on every node. A 30-second timer also writes
  `vcgencmd get_throttled` to the textfile collector (`pihpc_throttled`), so the status page
  shows under-voltage and thermal throttling.

### `pihpc-admin` contract (root helper, JSON in and out)

`pihpc-admin <subcommand> --caller <user> --json-args -` reads its arguments as JSON on stdin, so
passwords never appear in `ps`. It prints one JSON object to stdout. Exit codes: 0 success, 1 failed,
2 invalid arguments, 3 denied. On failure it prints `{"error": "..."}`. Every change and every
refusal is appended to `/var/log/pihpc/audit.log` and sent to syslog. It reads `/etc/pihpc/cluster.json` and the LDAP
admin secret `/etc/pihpc/ldap-admin.secret` (root 0600).

Subcommands: `user-add`, `user-mod`, `user-del`, `user-passwd`, `group-add`, `group-del`,
`group-member`, `project-add`, `project-member`, `mfa-enroll`, `mfa-verify`, `mfa-reset`,
`ssh-sign`, `user-bulk-add`, `users-purge-expired`, `job-action` (`cancel|hold|release|requeue|qos`), `node-action` (`drain|resume`), `audit-log`.

### `/etc/pihpc/cluster.json` (written by Ansible, read by the portal and tools)

```json
{
  "cluster_name": "pihpc",
  "domain": "pihpc.internal",
  "nodes": [{"name": "head01", "ip": "10.10.0.1", "roles": ["head"]},
            {"name": "login01", "ip": "10.10.0.2", "roles": ["login","vis"]},
            {"name": "nid0001", "ip": "10.10.0.101", "roles": ["compute"]}],
  "ldap": {"uri": "ldap://ldap", "base_dn": "dc=pihpc,dc=internal",
           "admin_dn": "cn=admin,dc=pihpc,dc=internal",
           "users_ou": "ou=people", "groups_ou": "ou=groups", "ca_cert": "/etc/pihpc/ca.crt"},
  "uid_min": 20000, "project_gid_min": 60000, "admin_group": "pihpc_admins",
  "paths": {"homes": "/global/homes", "scratch": "/pscratch/sd", "cfs": "/global/cfs/cdirs",
            "software": "/global/common/software"},
  "node_exporter_port": 9100,
  "oath_file": "/etc/pihpc/users.oath",
  "ssh_user_ca_key": "/etc/pihpc/ssh/user_ca", "ssh_cert_validity": "+24h",
  "slurm": {"accounting": true},
  "demo_user": "pihpc_demo", "event_purge_days": 7,
  "attendee_net": {"portal": "10.20.0.1", "login": ["10.20.0.2", "10.20.0.3"]}
}
```

## 8. Demo kiosk

The vis node shows the SPH and PiBrot demos fullscreen through KMS (no desktop). The service user
`pihpc_demo` runs `pihpc-kiosk`. It loops: submit the demo as a heterogeneous Slurm job, wait for it, read the
program-menu choice from `PIHPC_NEXT_FILE`, and run the next demo. The compute part of each demo is capped at `pihpc_kiosk_max_nodes` (4), so
attendee jobs keep the rest of the cluster. Choosing "terminal" stops the loop and
leaves the console login. Pressing the gamepad Guide/Back button on the idle console restarts it.

## 9. Offline / isolated operation

1. `ansible-playbook stage.yml` runs once with internet access, usually on the head node. It downloads
   every package needed by every role into `/srv/pihpc/repo`. The result is a flat apt repo with
   `Packages.gz`, built with `dpkg-scanpackages`.
2. In `isolated` mode, every node's only apt source is `http://repo/pihpc ./`, served by nginx on the head.
3. Application sources (SPH, PiBrot, portal) are copied from the Ansible controller. Nothing is
   cloned from the internet.
4. The portal and docs use no CDNs. Fonts and JS are vendored or system fonts.

## 10. Repositories

* `PiHPC` (this repository, formerly TinySetup): Ansible (`ansible/`), portal (`portal/`),
  cluster tools (`tools/`), example jobs (`examples/`), printed parts (`hardware/3d/`), docs.
* `SPH`, `PiBrot`: the demo applications, built with `make PLATFORM=kms` and installed under
  `/global/common/software/<app>/<version>` with Lmod modulefiles.
