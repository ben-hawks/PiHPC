# PiHPC

PiHPC turns a stack of Raspberry Pis into a small cluster that behaves like a production HPC
centre. It has:
- login and compute nodes
- Slurm with QOS and accounting
- LDAP accounts with projects, and MFA
- a shared filesystem with home, scratch and project spaces
- Lmod modules and a catalogue of example jobs
- a self-service web portal
- the security layers a real centre runs

People can log in, submit jobs, explore and break things. The whole cluster runs on a network with
**no internet at all**, and the travel build packs into three Pelican cases for conferences. An
optional capture-the-flag competition runs on it too (see [Capture the flag](#capture-the-flag)).

PiHPC grew out of ORNL's [Tiny Titan](https://tinytitan.github.io/). Its demos,
[SPH](https://github.com/ben-hawks/sph) and [PiBrot](https://github.com/ben-hawks/pibrot), are
ported to current Raspberry Pi OS, built as modules and run as Slurm jobs. A gamepad-driven kiosk
plays them on the display node. See [CREDITS.md](CREDITS.md).

| Where | What |
|---|---|
| [`docs/USER-GUIDE.md`](docs/USER-GUIDE.md) | for attendees: connect over wired Ethernet, get an account, log in, run your first jobs |
| [`docs/QUICKSTART-CARD.md`](docs/QUICKSTART-CARD.md) | one-page table-top card: connect, log in, first job |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | node roles, networking, security layers, Slurm policy, portal, offline operation |
| [`docs/PACKING.md`](docs/PACKING.md) | the travel build: what goes in each Pelican case, wiring, power-on order, printable case cards |
| [`docs/SWITCHES.md`](docs/SWITCHES.md) | one-time setup of the managed switches: admin password, fixed address, firmware |
| [`hardware/3d/`](hardware/3d/) | 3D-printed parts (stack bases, switch clamps, SD box, optional blade racks) |
| [`hardware/plate/`](hardware/plate/) | laser-cut mounting plate for the compute cases: DXF, STEP, drawing, ordering from SendCutSend or JLCCNC |
| [`examples/`](examples/) | 14 example jobs across domains (MPI, HPL, CFD, MD, DFT, genomics, ML, I/O) |
| [`portal/`](portal/) | the web portal: status dashboard, My account, admin panel; [`portal/DEPLOY.md`](portal/DEPLOY.md) |
| [`tools/`](tools/) | `pihpc-admin` (the portal's root helper), `sshproxy.sh`, `check-packages.py` |
| [`legacy/`](legacy/) | the original Tiny Titan bash scripts, kept for reference (they target Raspbian Wheezy) |

Configuration lives in `/etc/pihpc`. Internal names use the `pihpc` prefix: the Ansible variables
(`pihpc_*`), the helper commands (`pihpc-admin`, `pihpc-nodecheck`, `pihpc-kiosk`), the service
accounts (`pihpc_portal`, `pihpc_demo`) and the admin group (`pihpc_admins`).

## What you need

The [bill of materials](https://docs.google.com/spreadsheets/d/1WoIKSOMwwB7V7aRelYJfuqoVnJ1hs5d2IcMVOwVw-K8/edit)
lists every part with a link and a price. The default inventory
([`ansible/inventory/hosts.yml`](ansible/inventory/hosts.yml)) is the 31-Pi travel build:

| Host | Board | Role | Cluster address | Attendee address |
|---|---|---|---|---|
| `head01` | Pi 4, 8 GB, with a USB SSD and an RTC HAT | Slurm controller and accounting, LDAP, NFS, CA, portal, apt repo | 10.10.0.1 | 10.20.0.1 |
| `login01` | Pi 3B | login node and the demo kiosk (`vis`) | 10.10.0.2 | 10.20.0.2 |
| `login02` | Pi 3B | login node | 10.10.0.3 | 10.20.0.3 |
| `nid0001`–`nid0028` | Pi 3B | compute | 10.10.0.101–128 | |

Attendees' laptops join a separate network (10.20.0.0/24) through table switches, and reach only
the portal and the login nodes; see [ARCHITECTURE.md](docs/ARCHITECTURE.md#attendee-network). It
is on when the head has a `pihpc_user_ip`; `small.yml` leaves it off.

[`ansible/inventory/small.yml`](ansible/inventory/small.yml) is a 9-Pi layout. There, one Pi is
head, login and kiosk, and 8 are compute nodes. Use it with `-i inventory/small.yml`.

You also need an Ethernet switch, a microSD card per Pi, and a computer to run Ansible on (the
*controller*), which can be the head Pi itself. A display and a USB gamepad for the kiosk are
optional.

## 1. Flash every Pi

Use **Raspberry Pi Imager**. Flash the same image on every Pi: **Raspberry Pi OS Lite (64-bit),
Bookworm or Trixie**. The Pi 3B runs the 64-bit OS, and every node must use the same release and
architecture, because software in `/global/common/software` is built once and shared.

In Imager's OS customisation, set:

| Setting           | Value                                                            |
|-------------------|------------------------------------------------------------------|
| Hostname          | `head01`, `login01`, `nid0001`, … exactly as in the inventory    |
| Username/password | `sysadmin` (this is `pihpc_admin_user`) and a strong password       |
| SSH               | enabled, **public-key only**, with your controller's public key  |
| Wireless LAN      | head node only, if it uses Wi-Fi as its uplink                   |

Label each card and board with its hostname. On the road, a node's identity is its SD card (see
[Swapping in a hot spare](docs/PACKING.md#swapping-in-a-hot-spare)).

## 2. Choose a network mode

Set `pihpc_network_mode` in [`ansible/group_vars/all.yml`](ansible/group_vars/all.yml):

| Mode       | Use it when                                                                          |
|------------|--------------------------------------------------------------------------------------|
| `isolated` | *(default)* The cluster switch connects to nothing else. The head serves packages, DNS, time and provisioning DHCP. |
| `gateway`  | The head has a second link (`wlan0` or a USB NIC) to the outside and NATs the cluster. |
| `flat`     | Every Pi sits on an existing LAN that has a router. Set `pihpc_flat_gateway` and adjust the IPs. |

Check the other settings in `group_vars/all.yml` too: cluster name and domain, subnet, QOS limits,
`pihpc_initial_admins` and `pihpc_initial_projects`.

## 3. Prepare the controller

```bash
sudo apt install ansible git
```

```bash
git clone https://github.com/ben-hawks/PiHPC.git && cd PiHPC/ansible
```

```bash
ansible-galaxy collection install -r requirements.yml -p collections
```

The playbooks also need the demo sources next to the PiHPC checkout (`pihpc_sources_dir`):

```bash
git -C .. clone -b modernize https://github.com/ben-hawks/sph.git SPH && git -C .. clone -b modernize https://github.com/ben-hawks/pibrot.git PiBrot
```

Generated secrets (CA keys, service passwords, the repository signing key, initial admin
passwords) are written to `ansible/secrets/`. Back that directory up. It is git-ignored.

## 4. Stage the offline repository (once, with internet)

Connect **only the head node** to the internet: Wi-Fi, or its Ethernet port on your home router.
Then run:

```bash
ANSIBLE_HOST_KEY_CHECKING=false ansible-playbook stage.yml -e pihpc_bootstrap=true
```

This downloads every package the cluster will ever need, including the full dependency closure for
the example jobs, into a signed apt repository at `/srv/pihpc/repo` on the head. Re-run it
whenever you add packages or want updates.

## 5. Build the cluster

0. **Managed switches.** Give each one its admin password and fixed address first
   ([docs/SWITCHES.md](docs/SWITCHES.md)). Skip this for unmanaged switches and set
   `pihpc_switches: []`.

1. **Head first.** Move the head's Ethernet to the cluster switch (keep Wi-Fi if you use
   `gateway`), then run:

   ```bash
   ANSIBLE_HOST_KEY_CHECKING=false ansible-playbook site.yml --limit head -e pihpc_bootstrap=true
   ```

   The head now has its static address `10.10.0.1` and serves DNS, time and provisioning DHCP.
   In `isolated` mode it serves packages from its own repository.

2. **Everything else.** Power on the other Pis on the cluster switch. The head hands each one its
   reserved address by hostname, so they come up at `pihpc_ip`. Then run:

   ```bash
   ANSIBLE_HOST_KEY_CHECKING=false ansible-playbook site.yml
   ```

   In `flat` mode your router assigns the first addresses, so add `-e pihpc_bootstrap=true` to
   reach the nodes by their mDNS names (`nid0001.local`) until they move to `pihpc_ip`.

3. **Trust the cluster's host CA.** Every host key is now signed, so you can drop
   `ANSIBLE_HOST_KEY_CHECKING=false`:

   ```bash
   ssh sysadmin@10.10.0.1 grep cert-authority /etc/ssh/ssh_known_hosts >> ~/.ssh/known_hosts
   ```

`site.yml` is idempotent. Re-run it after any change to the inventory or `group_vars`.

Use `--tags` / `--limit` for partial runs. Use `-e pihpc_upgrade=true` to upgrade every node, from the
offline repository when `isolated`.

### Adding or replacing a node

Add it to `inventory/hosts.yml`, flash it with the same image and hostname, then run the whole
playbook:

```bash
ansible-playbook site.yml
```

Slurm, NFS exports, DHCP reservations, `/etc/hosts`, host-based SSH trust and every node's firewall
set all derive from the inventory, so every node needs the update, not just the head and the new
node (otherwise, for example, old nodes' firewalls drop MPI traffic from the new one). A re-imaged
node gets a new host certificate automatically. Facts are cached in `ansible/.facts/`, so later
runs with `--limit` still write the real hardware of nodes outside the limit into `slurm.conf`.

## 6. First login

After every power-on, an admin checks the head's clock with `sudo pihpc-settime` (a Pi has no
battery-backed clock, and an isolated cluster has no NTP upstream). The travel build's head has
a Waveshare RTC WatchDog HAT (B) with a DS3231 clock (`pihpc_head_rtc: ds3231` in
`inventory/hosts.yml`), so this is only a check; without an RTC you set the time each time. See
[ARCHITECTURE.md](docs/ARCHITECTURE.md#clock).


1. Open `https://10.10.0.1/` (or `https://portal` from a cluster node). To avoid certificate
   warnings, import the cluster CA (`/etc/pihpc/ca.crt` on any node) into your browser. Sign in as an admin from
   `pihpc_initial_admins`. The initial password is in `ansible/secrets/initial-password-<user>`, and
   you must change it.
2. Enroll MFA (TOTP) on the portal, then create users and projects in the admin panel. For an
   event, create a project just for its accounts (not `m0001`: everyone in a project can read
   its `$CFS`), then use **Admin → Event accounts** to make a batch of accounts
   (`ws01`, `ws02`, …) with an end date, and print the slips. Users must set their own password
   at first login. The accounts stop working after the end date and are deleted, with their
   files, 7 days later.
3. Users log in as on any HPC cluster. Use the password plus the OTP:

   ```bash
   ssh alice@login01
   ```

   Or get a 24-hour SSH certificate with `sshproxy.sh` (download it from the portal):

   ```bash
   ./sshproxy.sh -u alice
   ```

   ```bash
   ssh -i ~/.ssh/pihpc alice@login01
   ```

4. Then work as on a production cluster:

   ```bash
   module avail; cp -r /global/common/software/examples/hello-mpi $SCRATCH/ && cd $SCRATCH/hello-mpi
   ```

   ```bash
   sbatch -C cpu -q debug -N 2 hello.sbatch
   ```

   ```bash
   sqs
   ```

## What runs where

| Host           | Role(s)  | Main services                                                         |
|----------------|----------|-----------------------------------------------------------------------|
| `head01`       | head     | slurmctld, slurmdbd/MariaDB, slapd, NFS, dnsmasq (DNS, DHCP), chrony (time from the RTC HAT), rsyslog, internal CA, nginx + portal, apt repo |
| `login01`      | login, vis | SSH entry (password + OTP, or sshproxy certificate), Lmod, fail2ban, slurmd in the `vis` partition, kiosk |
| `nid0001-0028` | compute  | slurmd, `pam_slurm_adopt`, SSSD, NFS client, node_exporter            |

Every node runs node_exporter, SSSD, nftables, auditd and chrony. Roles are inventory groups and
can overlap: in `small.yml` one host is `head`, `login` and `vis`.

## Capture the flag

PiHPC can host a capture-the-flag competition in which attendees play as ordinary cluster users.
It has 38 challenges in three tracks: *Cluster 101* (using Slurm and an HPC cluster), *It's not
the cluster, it's you* (problems users cause with their own configuration and jobs) and *Your
secrets, your responsibility* (what other users can see, and how to protect your work). Players
use a `ctf` command on the login nodes; the scoreboard is at `https://portal/ctf/`.

The challenge descriptions are public in
[shv_ctf_27_challenges](https://github.com/ben-hawks/shv_ctf_27_challenges). The engine, the
checkers and the solutions are in a private repository, which the Ansible role comes from. With
that repository checked out next to PiHPC, set `pihpc_ctf_enabled: true` and run `site.yml`; the
last play adds the CTF to the head and login nodes. It is off by default.

## Development checks

Run these from the repository root:

```bash
ansible-lint ansible/site.yml ansible/stage.yml && yamllint ansible
```

```bash
ansible-playbook -i ansible/inventory/hosts.yml ansible/site.yml --syntax-check
```

```bash
ANSIBLE_CONFIG=ansible/ansible.cfg ansible-playbook -i ansible/inventory/hosts.yml tests/render-templates.yml
```

```bash
python3 tools/check-packages.py
```

```bash
cd portal && python3 -m unittest discover -s tests
```

```bash
sudo tests/dev-cluster.sh reset && sudo tests/dev-cluster.sh start
```

```bash
sudo python3 tests/portal-e2e.py
```

```bash
python3 docs/packing/build.py --pdf
```

The template render writes every role template for every host to `tests/rendered/`, without
touching a machine. `check-packages.py` confirms that every package the roles install is staged
for offline use. `dev-cluster.sh` runs a one-machine cluster (Slurm, LDAP, SSSD, munge,
node-exporter and the portal) with the production job-submission rules. `portal-e2e.py` then
drives the portal against it: logins, MFA enrollment, sshproxy certificates, job cancel/hold,
and the admin user, node and audit pages. Reset the cluster before each run. `build.py` regenerates the packing
diagrams and the printable case cards.

## Credits and licence

PiHPC is built on ORNL's Tiny Titan. See [CREDITS.md](CREDITS.md) for who made what, and the
licence notes for the demos and example inputs.
