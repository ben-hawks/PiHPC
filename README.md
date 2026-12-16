# TinySetup

TinySetup turns a stack of Raspberry Pis into **Tiny Titan**: a small cluster that behaves like a
production HPC centre. It is modelled on NERSC's Perlmutter. You get login and compute nodes,
Slurm with QOS and accounting, LDAP accounts with projects, MFA, a shared filesystem at Perlmutter's
paths, Lmod modules, an Iris-style web portal, and the security layers a real centre runs. It works
on a network with **no internet at all**.

The original Tiny Titan demos ([SPH](https://github.com/AdamSimpson/SPH) and
[PiBrot](https://github.com/AdamSimpson/PiBrot)) are built as modules and run as Slurm jobs. A
gamepad-driven kiosk on the display node runs them.

The old bash scripts (`pi_setup.sh`, `pi_post_setup.sh`, …) are kept in [`legacy/`](legacy/) for
reference. They target Raspbian Wheezy and no longer work on current Raspberry Pi OS.

* **Design:** [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) covers node roles, networking, the
  security layers, Slurm policy, the portal and offline operation.
* **Example jobs:** [`examples/`](examples/) has jobs across several domains that users can copy
  and run.
* **Portal:** [`portal/`](portal/) has the status dashboard, admin panel and self-service.

## What you need

* 2 or more Raspberry Pis, model **3B+ or newer** (Pi 4/5 recommended for the head node), each with
  a microSD card. The default inventory is 9 Pis: `login01` and `nid0001`–`nid0008`.
* An Ethernet switch, plus a display and a USB gamepad for the demo kiosk (optional).
* A computer to run Ansible on (the *controller*). This can be the head Pi itself.

## 1. Flash every Pi

Use **Raspberry Pi Imager**. Flash the same image on every Pi: **Raspberry Pi OS Lite (64-bit),
Bookworm or Trixie**. For the head node (`login01`) on a Pi 4/5 you may use the desktop image so
the kiosk has a screen, but don't log into a desktop session on it.

In Imager's OS customisation, set:

| Setting           | Value                                                            |
|-------------------|------------------------------------------------------------------|
| Hostname          | `login01`, `nid0001`, … exactly as in `ansible/inventory/hosts.yml` |
| Username/password | `sysadmin` (this is `tt_admin_user`) and a strong password       |
| SSH               | enabled, **public-key only**, with your controller's public key  |
| Wireless LAN      | head node only, if it uses Wi-Fi as its uplink                   |

## 2. Choose a network mode

Set `tt_network_mode` in [`ansible/group_vars/all.yml`](ansible/group_vars/all.yml):

| Mode       | Use it when                                                                          |
|------------|--------------------------------------------------------------------------------------|
| `isolated` | *(default)* The cluster switch connects to nothing else. The head serves packages, DNS, time and provisioning DHCP. |
| `gateway`  | The head has a second link (`wlan0` or a USB NIC) to the outside and NATs the cluster. |
| `flat`     | Every Pi sits on an existing LAN that has a router. Set `tt_flat_gateway` and adjust the IPs. |

Check the other settings in `group_vars/all.yml` too: cluster name and domain, subnet, QOS limits,
`tt_initial_admins` and `tt_initial_projects`.

## 3. Prepare the controller

```bash
sudo apt install ansible git
```

```bash
git clone https://github.com/ben-hawks/TinySetup.git && cd TinySetup/ansible
```

```bash
ansible-galaxy collection install -r requirements.yml -p collections
```

The playbooks also need the demo sources next to `TinySetup` (`tt_sources_dir`):

```bash
git -C .. clone -b modernize https://github.com/ben-hawks/SPH.git && git -C .. clone -b modernize https://github.com/ben-hawks/PiBrot.git
```

Generated secrets (CA keys, service passwords, the repository signing key, initial admin
passwords) are written to `ansible/secrets/`. Back that directory up. It is git-ignored.

## 4. Stage the offline repository (once, with internet)

Connect **only the head node** to the internet: Wi-Fi, or its Ethernet port on your home router.
Then run:

```bash
ANSIBLE_HOST_KEY_CHECKING=false ansible-playbook stage.yml -e tt_bootstrap=true
```

This downloads every package the cluster will ever need, including the full dependency closure for
the example jobs, into a signed apt repository at `/srv/tinytitan/repo` on the head. Re-run it
whenever you add packages or want updates.

## 5. Build the cluster

1. **Head first.** Move the head's Ethernet to the cluster switch (keep Wi-Fi if you use
   `gateway`), then run:

   ```bash
   ANSIBLE_HOST_KEY_CHECKING=false ansible-playbook site.yml --limit head -e tt_bootstrap=true
   ```

   The head now has its static address `10.10.0.1` and serves DNS, time and provisioning DHCP.
   In `isolated` mode it serves packages from its own repository.

2. **Everything else.** Power on the other Pis on the cluster switch. The head hands each one its
   reserved address by hostname, so they come up at `tt_ip`. Then run:

   ```bash
   ANSIBLE_HOST_KEY_CHECKING=false ansible-playbook site.yml
   ```

   In `flat` mode your router assigns the first addresses, so add `-e tt_bootstrap=true` to
   reach the nodes by their mDNS names (`nid0001.local`) until they move to `tt_ip`.

3. **Trust the cluster's host CA.** Every host key is now signed, so you can drop
   `ANSIBLE_HOST_KEY_CHECKING=false`:

   ```bash
   ssh sysadmin@10.10.0.1 grep cert-authority /etc/ssh/ssh_known_hosts >> ~/.ssh/known_hosts
   ```

`site.yml` is idempotent. Re-run it after any change to the inventory or `group_vars`.

Use `--tags` / `--limit` for partial runs. Use `-e tt_upgrade=true` to upgrade every node, from the
offline repository when `isolated`.

### Adding or replacing a node

Add it to `inventory/hosts.yml`, flash it with the same image and hostname, then run:

```bash
ansible-playbook site.yml --limit head,<newnode>
```

Slurm, NFS exports, DHCP reservations and firewall sets all derive from the inventory. A re-imaged
node gets a new host certificate automatically.

## 6. First login

1. Open `https://10.10.0.1/` (or `https://portal` from a cluster node). To avoid certificate
   warnings, import the cluster CA (`/etc/tinytitan/ca.crt` on any node) into your browser. Sign in as an admin from
   `tt_initial_admins`. The initial password is in `ansible/secrets/initial-password-<user>`, and
   you must change it.
2. Enroll MFA (TOTP) on the portal, then create users and projects in the admin panel.
3. Users log in like on Perlmutter. Use the password plus the OTP:

   ```bash
   ssh alice@login01
   ```

   Or get a 24-hour SSH certificate with `sshproxy.sh` (download it from the portal):

   ```bash
   ./sshproxy.sh -u alice
   ```

   ```bash
   ssh -i ~/.ssh/tinytitan alice@login01
   ```

4. Then work as you would on Perlmutter:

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

| Host           | Role(s)             | Main services                                                         |
|----------------|---------------------|-----------------------------------------------------------------------|
| `login01`      | head, login, vis    | slurmctld, slurmdbd/MariaDB, slapd, NFS, dnsmasq, chrony, rsyslog, nginx + portal, apt repo, kiosk |
| `nid0001-0008` | compute             | slurmd, `pam_slurm_adopt`, SSSD, NFS client, node_exporter            |

To split the head from the login node, give them different hosts in the inventory's `head`,
`login` and `vis` groups.

## Development checks

Run these from `TinySetup/`:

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

The template render writes every role template for every host to `tests/rendered/`, without
touching a machine. `check-packages.py` confirms that every package the roles install is staged
for offline use.
