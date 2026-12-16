# PiHPC user guide

Welcome! This guide takes you from "I have a laptop and a network cable" to "my first parallel
job ran on a supercomputer". You don't need any HPC experience. For a one-page version, see
[QUICKSTART-CARD.md](QUICKSTART-CARD.md).

## 1. What is PiHPC?

PiHPC is a small supercomputer built from 30 Raspberry Pis. It is set up like
NERSC's Perlmutter, scaled down to Pis:
- a **login node** (`login01`) where you log in, edit and compile
- 28 **compute nodes** (`nid0001`–`nid0028`), each with 4 cores and 1 GB of memory, where your jobs run
- the **Slurm** batch scheduler, with Perlmutter's QOS names and `-C cpu`
- Perlmutter's filesystem paths (`$HOME`, `$SCRATCH`, `$CFS`)
- an Iris-style **web portal** with multi-factor authentication (MFA)

The commands you learn here work almost unchanged on Perlmutter. The cluster runs on its own
private network, with **no internet and no Wi-Fi**.

## 2. Connect your laptop

### 2.1 Plug in

1. Plug an Ethernet cable from your laptop into one of the small switches on the tables. No
   Ethernet port? Use a USB-C or USB-A Ethernet adapter. The booth staff may have a spare.
2. Wait about 10 seconds. The cluster's head node (`head01`) gives your laptop an address by
   DHCP.

<!-- TODO: the table switches are not in the booth layout, the packing list or the BOM yet.
     docs/PACKING.md:89-93 and docs/packing/build.py:302 show only the core switch with
     ports 1-4 in use (cases A and B, head01, admin laptop). The core switch is a
     TL-SG108E (8 ports), so ports 5-8 are free for table switch uplinks; the BOM lists
     only 5 x 3 m Cat6 cables and no table switches. -->

### 2.2 Check your address

Your wired connection should show:

| Setting | Value |
|---|---|
| IP address | `10.10.0.200` to `10.10.0.250` |
| Subnet mask | `255.255.255.0` |
| DNS server | `10.10.0.1` |
| Router / gateway | none |
| Search domain | `pihpc.internal` |

"No internet" on this connection is normal: the cluster has no internet.

**Windows** (PowerShell):

```powershell
ipconfig
```

**macOS** (Terminal; the Ethernet adapter may be `en1`, `en5`, …):

```bash
ifconfig | grep "inet 10.10.0."
```

**Linux**:

```bash
ip -4 addr | grep "10.10.0."
```

Then check that you can reach the head node:

```bash
ping 10.10.0.1
```

(Press Ctrl+C to stop it on macOS and Linux.)

<!-- TODO: the attendee DHCP pool is pihpc_dhcp_pool 10.10.0.200-10.10.0.250
     (ansible/group_vars/all.yml:19), 51 addresses with 1 h leases
     (ansible/roles/head_services/templates/dnsmasq.conf.j2:25). That is enough for a few
     tables (about 50 laptops, minus the admin laptop), but laptops share the cluster's
     /24 with the nodes; there is no separate user subnet or VLAN. -->

### 2.3 Open the portal

Open this in your browser:

**<https://10.10.0.1/>**

Type the `https://` part. Inside the cluster the portal is also called `https://portal`, but
on many laptops that name doesn't work (see [Troubleshooting](#24-troubleshooting)), so the
address above is the reliable one.

<!-- TODO: the cluster domain is pihpc.internal (ansible/group_vars/all.yml:5). macOS and most
     Linux desktops send *.local lookups to mDNS, not to the cluster's DNS, so
     https://portal(.pihpc.internal) often fails from attendee laptops. Plain
     http://10.10.0.1 redirects to https://portal.pihpc.internal
     (ansible/roles/head_services/templates/nginx-repo.conf.j2:15,
     ansible/roles/portal/templates/nginx-portal.conf.j2:6), so it fails too. Consider a
     non-.local domain, or redirecting to https://10.10.0.1. -->

The first time, your browser warns that the connection is not private. That's because the
cluster signs its own certificates (there is no internet to reach a public authority). You can
either accept the warning for this site, or trust the cluster's certificate authority (CA) as
below.

### 2.4 Optional: trust the cluster CA

This removes the warnings and is needed if you use `sshproxy.sh` (section 4.3).

1. Download the CA certificate from **<https://10.10.0.1/ca.crt>**. Accept the warning once,
   or on macOS/Linux run:

   ```bash
   curl -k -o pihpc-ca.crt https://10.10.0.1/ca.crt
   ```

2. Compare its fingerprint with the one posted at the booth:

   ```bash
   openssl x509 -noout -fingerprint -sha256 -in pihpc-ca.crt
   ```

   <!-- TODO: the CA is only served over HTTPS (nginx-portal.conf.j2:19), so the first
        download can't be verified, and no fingerprint is published for attendees. Print
        the CA's SHA-256 fingerprint on the table card or a booth sign. -->

3. Trust it:
   - **Windows** (PowerShell, current user only):

     ```powershell
     certutil -user -addstore Root pihpc-ca.crt
     ```

   - **macOS**: double-click `pihpc-ca.crt`, add it to the *login* keychain, open it in
     Keychain Access, expand *Trust* and choose *Always Trust*.
   - **Linux** (system store; Firefox has its own, under Settings → Certificates):

     ```bash
     sudo cp pihpc-ca.crt /usr/local/share/ca-certificates/pihpc-ca.crt && sudo update-ca-certificates
     ```

Remove the certificate again after the event: a trusted CA can vouch for any website.

### 2.5 Troubleshooting

| Symptom | What to try |
|---|---|
| No `10.10.0.x` address | Check the cable and that the switch port light is on. Try another port or table. With a USB adapter, check the OS sees it (Windows: *Network Connections*; macOS: *System Settings → Network*). |
| A `169.254.x.x` address | DHCP didn't answer. Unplug, wait 5 seconds, plug back in. If it keeps happening, tell the staff. |
| Address OK, but the portal won't load | Use the IP address, `https://10.10.0.1/`, not a name. Make sure you typed `https://`. |
| Names like `portal` or `login01` don't resolve | Use the IP addresses: portal `10.10.0.1`, login node `10.10.0.2`. Your Wi-Fi's DNS may be answering instead of the cluster's; turning Wi-Fi off often fixes names. |
| Nothing at `10.10.0.x` answers | **Disconnect any VPN** (corporate VPNs often block local networks). Turn off Wi-Fi if the venue network also uses `10.10.0.x`. |
| You set a static IP before | Set the Ethernet connection back to automatic (DHCP). Please don't pick an address yourself: `10.10.0.1`–`10.10.0.128` belong to the cluster, and a clash takes a node offline for everyone. |
| Firewall software on your laptop | Allow outgoing connections to `10.10.0.1` (HTTPS) and `10.10.0.2` (SSH). |

You can keep Wi-Fi on: the cluster gives your laptop no gateway, so your internet traffic
still goes over Wi-Fi, and cluster traffic goes over the cable.

Please don't share your laptop's internet connection onto the cable, or run a DHCP server on
it. The cluster's nodes get their addresses over the same network.

## 3. Get an account

### 3.1 Ask the staff

Accounts are created by the booth staff in the portal's admin panel. Ask at the booth. You
get:
- a **username** (lower case, for example `alice`)
- an **initial password**, shown once to the staff member who creates it
- membership of a **project**, such as `m0001`, which is what your jobs are charged to

<!-- TODO: there is no bulk or self-service account creation; staff create accounts one at a
     time in the admin panel (portal/pihpc_portal/admin.py:82-101). Nothing in the repo
     expires or deletes event accounts afterwards. -->

### 3.2 First login on the portal

1. Open <https://10.10.0.1/> and click **Sign in**.
2. Enter your username and initial password. You land on **My account**.

### 3.3 Change your password

1. On **My account**, find **Change password**.
2. Enter your current password, then the new one twice. It needs at least 10 characters
   with 3 of: lower case, upper case, digit, symbol. A passphrase of 16 or more characters is
   also fine.
3. Click **Change password**.

<!-- TODO: "Require password change at first login" (must_change) sets shadowLastChange=0,
     but nothing seems to enforce it: the portal login (portal/pihpc_portal/views.py:125-161)
     doesn't check it, and sssd.conf.j2 sets no ldap_pwd_policy. Ask users to change it
     themselves, as above. -->

### 3.4 Set up MFA (required for SSH)

Like NERSC, PiHPC uses a one-time password (OTP) from an authenticator app on your phone.
Any TOTP app works: FreeOTP, Aegis, Google Authenticator, Microsoft Authenticator, or a
password manager. The app works offline, so your phone doesn't need to be on any network.

1. On **My account**, find **Multi-factor authentication** and click **Enroll an
   authenticator**.
2. In the app, add an account and scan the QR code. No camera? Type the secret shown under
   the QR code (time-based, SHA1, 6 digits, 30 s).
3. Type the 6-digit code from the app and click **Confirm enrollment**. The QR code expires
   after a few minutes; if it does, start again.

From now on the portal asks for a code after your password. If you lose your phone, the
staff can reset your MFA.

## 4. Log in with SSH

You need an SSH client. Windows 10 and 11, macOS and Linux all have `ssh` built in: use
PowerShell on Windows, or Terminal on macOS and Linux.

The login node is **`login01`, at `10.10.0.2`**. There are three ways in. Pick one.

### 4.1 Password and one-time code

This needs MFA (section 3.4). Replace `alice` with your username:

```bash
ssh alice@10.10.0.2
```

1. The first time, SSH asks whether you trust the host. Type `yes`.
2. Enter your password, then the 6-digit code from your app when asked.

<!-- TODO: laptops can't verify login01's host key: the cluster's SSH host CA
     (@cert-authority line) is only installed on the nodes
     (ansible/roles/pki/tasks/main.yml:99-107). Publish that line on the portal so
     attendees can add it to ~/.ssh/known_hosts. -->

### 4.2 sshproxy certificate from the portal (easiest on Windows)

As at NERSC, sshproxy gives you an SSH certificate that is valid for 24 hours, so you type
your password and code once a day.

1. On **My account**, under **SSH access (sshproxy)**, click **Get a certificate**.
2. Enter your password and a one-time code. Leave the public key box empty, and click **Get
   certificate**.
3. Click **Download private key** (saves `pihpc`) and **Download certificate** (saves
   `pihpc-cert.pub`). The private key is shown only once. If your browser added `.txt` to
   either name, remove it.
4. Move both files into your `.ssh` folder and log in.

**Windows** (PowerShell):

```powershell
mkdir $HOME\.ssh -Force
```

```powershell
Move-Item $HOME\Downloads\pihpc, $HOME\Downloads\pihpc-cert.pub $HOME\.ssh\
```

```powershell
ssh -i $HOME\.ssh\pihpc alice@10.10.0.2
```

**macOS and Linux**:

```bash
mkdir -p ~/.ssh && mv ~/Downloads/pihpc ~/Downloads/pihpc-cert.pub ~/.ssh/ && chmod 600 ~/.ssh/pihpc
```

```bash
ssh -i ~/.ssh/pihpc alice@10.10.0.2
```

SSH finds `pihpc-cert.pub` automatically because it sits next to `pihpc`.

### 4.3 sshproxy.sh (macOS, Linux, WSL)

This is the NERSC way. The script creates the key on your laptop and sends only the public
key. It needs `bash` and `curl`, and the CA file from section 2.4.

1. Download the script:

   ```bash
   curl -fsSO --cacert pihpc-ca.crt https://10.10.0.1/sshproxy.sh && chmod +x sshproxy.sh
   ```

2. Get a certificate. At the prompt, type your password **immediately followed by** your
   6-digit code, with no space (for example `MyPassw0rd!123456`):

   ```bash
   ./sshproxy.sh -u alice -U https://10.10.0.1 -c pihpc-ca.crt
   ```

3. Log in:

   ```bash
   ssh -i ~/.ssh/pihpc alice@10.10.0.2
   ```

Run `./sshproxy.sh -h` for the other options. Without `-U`, the script uses `https://portal`,
which may not resolve on your laptop.

### 4.4 Optional: a shortcut

Add this to `~/.ssh/config` (Windows: `$HOME\.ssh\config`), with your username:

```
Host pihpc
    HostName 10.10.0.2
    User alice
    IdentityFile ~/.ssh/pihpc
```

Then you only need:

```bash
ssh pihpc
```

### 4.5 What you see

After logging in you see the "Tiny Titan" banner and a short summary:

```
 * You are on a LOGIN node. Build and submit here; run on compute nodes:
       sbatch -C cpu -q debug job.sh        salloc -C cpu -q interactive -N 1 -t 30
 * File systems:  $HOME (small, backed up)   $SCRATCH (fast, PURGED after 14 days)
                  $CFS/<project> (project space)
 * Software:      module avail     module load sph      examples in /global/common/software/examples
 * Your queue:    sqs        Usage/projects: showquota, sshare        Portal: https://portal.pihpc.internal
 Nodes (alloc/idle/other/total): 0/28/0/28    Jobs running: 0  pending: 0
```

The last line is live: how many nodes are busy and how many jobs are queued. (From your
laptop, use `https://10.10.0.1/` for the portal.)

### 4.6 If SSH fails

| Message | Cause and fix |
|---|---|
| `Permission denied (publickey,keyboard-interactive,hostbased)` | Wrong password or code, or MFA not enrolled yet. Enroll on the portal, or use sshproxy. |
| The certificate stopped working | It lasts 24 hours. Get a new one (section 4.2 or 4.3). |
| `Connection timed out` after several failed tries | After 5 failures in 10 minutes, your laptop is blocked for 30 minutes. Ask the staff. |
| `UNPROTECTED PRIVATE KEY FILE` | Run `chmod 600 ~/.ssh/pihpc` (macOS/Linux). On Windows, ask the staff. |

<!-- TODO: the SSH rate limit on login01 is not per source address:
     "tcp dport 22 ct state new limit rate over 10/minute burst 20 packets drop"
     (ansible/roles/firewall/templates/nftables.conf.j2:73) applies to the whole booth. A
     room of attendees logging in at the same moment will see dropped connections; they
     should just retry. Consider a per-source meter. -->

## 5. Filesystems

| Variable | Path | Use it for |
|---|---|---|
| `$HOME` | `/global/homes/<first letter>/<user>` | scripts, source code, small results. Backed up nightly. |
| `$SCRATCH` | `/pscratch/sd/<first letter>/<user>` | running jobs, big or temporary files. **Purged**: files not used for 14 days are deleted. |
| `$CFS` | `/global/cfs/cdirs/<project>` | files shared with your project, e.g. `$CFS/m0001` |
| | `/global/common/software` | software and the example jobs (read-only) |

They are shared, so every node sees the same files. Work in `$SCRATCH`:

```bash
cd $SCRATCH
```

See how much you use and which projects and QOS you have:

```bash
showquota
```

<!-- TODO: there are no hard storage quotas; showquota reports usage only
     (ansible/roles/login/templates/showquota.j2). examples/README.md:87 mentions a
     "small quota" on $HOME. -->

## 6. Running jobs

You never run real work on the login node. You ask **Slurm** for compute nodes, and it runs
your job when they are free. Each user on the login node is limited to 2 cores and 512 MB of
memory.

### 6.1 Software: modules

```bash
module list
```

```bash
module avail
```

`openmpi` is loaded for you when you log in. Other modules: `mpich`, `sph` and `pibrot` (the
demos).

<!-- TODO: examples load modules that the software role doesn't install: python
     (image-filter, ml-sweep, bio-variants, nbody plots), lammps, espresso, bio, hdf5.
     ansible/roles/software/templates/ has only openmpi, mpich and demo_app modulefiles;
     examples/modules.md specifies the missing ones. Those examples fail at
     "module load" until the modulefiles exist. -->

### 6.2 The two rules

On PiHPC, as on Perlmutter, you choose:
1. **A node type with `-C`**: `-C cpu` (compute nodes) or `-C vis` (the visualisation node).
   This is **required**. You don't choose a partition.
2. **A QOS with `-q`**. If you leave it out, you get `regular`.

| QOS | Max time | Limits | Use it for |
|---|---|---|---|
| `debug` | 30 min | 2 nodes per job, 2 running jobs per user | quick tests: **start here** |
| `regular` | 4 h | whole nodes | the default; bigger runs |
| `interactive` | 2 h | 1 job per user; `salloc` and `srun` only | working live on a node |
| `shared` | 4 h | 1 node; you get only the cores and memory you ask for | small single-node jobs |
| `premium` | 4 h | granted by admins | |

Except in `shared`, you always get whole nodes: 4 cores and about 1 GB of memory per node.

### 6.3 Batch jobs: `sbatch`

A batch script is a shell script with `#SBATCH` lines at the top:

```bash
#!/bin/bash
#SBATCH -q debug
#SBATCH -C cpu
#SBATCH -N 2
#SBATCH --ntasks-per-node=4
#SBATCH -t 00:05:00
srun hostname
```

Use `srun` to start parallel programs, never `mpirun`. Submit with:

```bash
sbatch job.sh
```

Slurm answers `Submitted batch job 1234`. The output goes to `slurm-1234.out` in the
directory you submitted from, unless the script sets `-o`.

You can also put the options on the command line:

```bash
sbatch -C cpu -q debug -N 2 job.sh
```

### 6.4 Interactive jobs: `salloc` and `srun`

Ask for a node for 30 minutes:

```bash
salloc -C cpu -q interactive -N 1 -t 30
```

When you see `Granted job allocation`, your shell is still on the login node, but `srun`
now runs commands on your compute node:

```bash
srun -n 4 hostname
```

When you are done, **give the node back**:

```bash
exit
```

### 6.5 Watching and managing jobs

| Command | What it does |
|---|---|
| `sqs` | your jobs in the queue |
| `sqs -a` | everyone's jobs |
| `squeue --me` | your jobs, plain Slurm |
| `sinfo` | node states (`idle`, `alloc`, `drain`, …) |
| `sacct -j 1234` | a job's state and exit code, also after it ended |
| `scancel 1234` | cancel job 1234 |
| `sshare` | your project's fairshare |

The portal's **My account** page also lists your jobs (with Cancel, Hold and Release
buttons) and your finished jobs from the last 7 days. The status page at
<https://10.10.0.1/> shows every node's load and temperature.

### 6.6 Common errors

| You see | Fix |
|---|---|
| `Job submission failed: a node type is required. Add '-C cpu' (compute nodes) or '-C vis' (visualization node) to your sbatch/salloc/srun options.` | Add `-C cpu`. |
| `Job submission failed: partitions are chosen for you from -C; remove the -p/--partition option.` | Remove `-p`. |
| `Job submission failed: request either -C cpu or -C vis, not both.` | Choose one. |
| `Job submission failed: unknown constraint '…'. Valid node types: cpu, vis.` | Use `cpu` or `vis`. |
| `Job submission failed: the interactive QOS is for salloc/srun. Use -q debug or -q regular for batch jobs.` | Use `-q debug` with `sbatch`. |
| `Job violates accounting/QOS policy (job submit limit, user's size and/or time limits)` | You asked for more than the QOS allows, e.g. 3 nodes or 1 hour in `debug`. See the table in 6.2. |
| `Invalid qos specification` | That QOS isn't available to you (e.g. `premium`). |
| Job stays `PD` with reason `Resources` or `Priority` | The nodes are busy. Wait, or ask for fewer nodes or less time. |
| Job stays `PD` with reason `QOSMaxJobsPerUserLimit` | You already have the maximum running in that QOS. Wait or cancel one. |
| `module: command not found` or a module is "unknown" | Log out and back in, or check `module avail`. |

### 6.7 The vis node and the demos

The monitor at the booth is driven by the **vis** node (`login01`). It plays two demos, SPH
(fluid particles) and PiBrot (a Mandelbrot zoom), which you control with the gamepads. Each
demo is an ordinary Slurm job: one rank draws on the vis node and the others compute on the
`cpu` nodes. Look for `demo-sph` or `demo-pibrot` in:

```bash
sqs -a
```

Only one job at a time can use the display (it is a Slurm licence called `display`). The kiosk
normally holds it, so **ask the staff** before trying to run a demo yourself. When the display
is free, the command is:

```bash
module load sph
```

```bash
srun -q interactive -C vis -n 1 -L display : -q interactive -C cpu -N 2 --ntasks-per-node=4 sph
```

<!-- TODO: the kiosk submits each demo with the demo QOS (priority 9000, 12 h limit) on ALL
     idle compute nodes (ansible/roles/kiosk/templates/pihpc-kiosk.j2:19-33). While a demo
     runs, attendee jobs pend with reason Resources until someone exits it. Consider
     capping the kiosk at a few nodes during hands-on sessions. Also unconfirmed: whether
     the two components of this heterogeneous srun both fit in the interactive QOS's
     1-job-per-user limit. -->

## 7. Your first jobs

### 7.1 Hello, MPI (2 nodes, 8 ranks)

1. Copy the example to your scratch space and go there:

   ```bash
   cp -r /global/common/software/examples/hello-mpi $SCRATCH/
   ```

   ```bash
   cd $SCRATCH/hello-mpi
   ```

2. Compile it on the login node:

   ```bash
   make
   ```

3. Look at the batch script. It uses `-q debug`, `-C cpu`, 2 nodes and 4 ranks per node:

   ```bash
   cat hello.sbatch
   ```

4. Submit it:

   ```bash
   sbatch hello.sbatch
   ```

5. Watch it until it leaves the queue (usually under a minute):

   ```bash
   sqs
   ```

6. Read the output. Replace `1234` with your job number:

   ```bash
   cat hello-mpi-1234.out
   ```

   You see one "Hello from rank" line per rank, on two different nodes.

7. Check the result:

   ```bash
   ./check.sh
   ```

   It prints `PASS: hello-mpi (8 ranks, …)`.

8. See what Slurm recorded:

   ```bash
   sacct -j 1234
   ```

### 7.2 How fast is memory? (`stream`, shared QOS)

This one runs on part of a single node, so it doesn't hold whole nodes.

```bash
cp -r /global/common/software/examples/stream $SCRATCH/ && cd $SCRATCH/stream
```

```bash
make
```

```bash
sbatch stream.sbatch
```

When `sqs` shows it has finished:

```bash
./check.sh
```

The output file `stream-<jobid>.out` shows the memory bandwidth with 1, 2 and 4 threads.
Does it double when you double the threads? Read `README.md` in the folder for why not.

### 7.3 More examples

There are 14 examples in `/global/common/software/examples/`, from MPI scaling to molecular
dynamics and genomics. Each has a `README.md`. A good order is hello-mpi → pi-scaling →
stream → pingpong → heat2d.

```bash
ls /global/common/software/examples/
```

### 7.4 Taking results home

From your laptop (not the login node), copy files back with `scp`. `$SCRATCH` is
`/pscratch/sd/<first letter>/<user>`:

```bash
scp -i ~/.ssh/pihpc alice@10.10.0.2:/pscratch/sd/a/alice/hello-mpi/*.out .
```

## 8. Etiquette, limits and help

The cluster is shared by everyone at the booth, and it has only 28 small nodes.

- **Don't run programs on the login node.** Compile and submit there, and run with `sbatch`,
  `salloc` or `srun`. The login node limits each user to 2 cores and 512 MB.
- **Start small.** Use `-q debug` with short time limits (`-t 00:05:00`). Use `-q shared` for
  single-node jobs.
- **Give nodes back.** Type `exit` when you finish with `salloc`. Cancel jobs you don't need
  with `scancel`.
- **Copy anything you want to keep** to your laptop before you leave. Files in `$SCRATCH` are
  deleted after 14 days unused, and the cluster is packed up after the event.
- **Keep your password and OTP to yourself**, even on a teaching cluster. All activity is
  logged.
- Exploring and breaking things is welcome, but only inside your own account.

<!-- TODO: the repo has no documented policy for wiping accounts and data after an event;
     only the 14-day $SCRATCH purge (pihpc_scratch_purge_days) and nightly home snapshots
     on head01 exist. State the real policy here once there is one. -->

<!-- TODO: attendee laptops get addresses inside pihpc_cluster_subnet (10.10.0.0/24), so
     the firewall's "admin SSH only from inside the cluster subnet" rule
     (ansible/roles/firewall/templates/nftables.conf.j2:76-77) also admits laptops to SSH
     on head01 and every compute node. head01's sshd trusts sshproxy certificates
     (ansible/roles/access/templates/sshd-pihpc.conf.j2:14,25) and, unlike compute nodes
     (pam-sshd-compute.j2:6), has no pam_access rule, so any user with a certificate can
     log in to head01. Management services (LDAP, NFS, Slurm, munge, node-exporter) are
     correctly limited to @cluster_nodes (nftables.conf.j2:54,69). Users should only reach
     the portal (443) and login01 (22). -->

### Getting help

- **Booth staff** can create accounts, reset passwords and MFA, unblock your laptop, and
  explain any error.
- The **portal status page** (<https://10.10.0.1/>) shows whether nodes are up or busy.
- `man sbatch`, `man srun` and `module help <name>` work on the login node.
- Every example has a `README.md` that explains the science and the Slurm options.
- After the event, NERSC's documentation (docs.nersc.gov) describes the same commands on
  Perlmutter.
