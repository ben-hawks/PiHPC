# PiHPC user guide

Welcome! This guide takes you from "I have a laptop and a network cable" to "my first parallel
job ran on a supercomputer". You don't need any HPC experience. For a one-page version, see
[QUICKSTART-CARD.md](QUICKSTART-CARD.md).

## 1. What is PiHPC?

PiHPC is a small supercomputer built from 30 Raspberry Pis. It is set up like
a production supercomputer, scaled down to Pis:
- two **login nodes** (`login01` and `login02`, reached together as `login`) where you log
  in, edit and compile
- 28 **compute nodes** (`nid0001`–`nid0028`), each with 4 cores and 1 GB of memory, where your jobs run
- the **Slurm** batch scheduler, with QOS and node types (`-C cpu`) as on large systems
- shared filesystems for home, scratch and project files (`$HOME`, `$SCRATCH`, `$CFS`)
- a self-service **web portal** with multi-factor authentication (MFA)

The commands you learn here work almost unchanged on large Slurm systems. The cluster runs on its own
private network, with **no internet and no Wi-Fi**.

## 2. Connect your laptop

### 2.1 Plug in

1. Plug an Ethernet cable from your laptop into the small switch on your table. No
   Ethernet port? Ask the booth staff for a loaner USB-C Ethernet adapter.
2. Wait about 10 seconds. The cluster's head node (`head01`) gives your laptop an address by
   DHCP.

The table switches form the **attendee network**, `10.20.0.0/24`. It is separate from the
network the cluster's nodes use to talk to each other, and your laptop can't reach that one at
all. On the attendee network you see only three machines:

| Name | Address | What it is |
|---|---|---|
| `portal` (`head01`) | `10.20.0.1` | the web portal; also gives out addresses, names and time |
| `login01` | `10.20.0.2` | login node 1 (it also drives the booth monitor) |
| `login02` | `10.20.0.3` | login node 2 |

The name `login` points at both login nodes and picks one for you. All names also work with
the domain added, for example `portal.pihpc.internal`.

### 2.2 Check your address

Your wired connection should show:

| Setting | Value |
|---|---|
| IP address | `10.20.0.50` to `10.20.0.250` |
| Subnet mask | `255.255.255.0` |
| DNS server | `10.20.0.1` |
| Router / gateway | none |
| Search domain | `pihpc.internal` |

"No internet" on this connection is normal: the cluster has no internet. Because the cable
gives your laptop no gateway, you can **keep Wi-Fi on**: your internet traffic still goes over
Wi-Fi, and cluster traffic goes over the cable.

**Windows** (PowerShell):

```powershell
ipconfig
```

**macOS** (Terminal; the Ethernet adapter may be `en1`, `en5`, …):

```bash
ifconfig | grep "inet 10.20.0."
```

**Linux**:

```bash
ip -4 addr | grep "10.20.0."
```

Then check that you can reach the head node:

```bash
ping portal
```

If the name doesn't answer, try the address: `ping 10.20.0.1`. (Press Ctrl+C to stop it on
macOS and Linux.)

### 2.3 Open the portal

Open this in your browser:

**<https://portal/>**

Type the `https://` part. If the name doesn't work on your laptop (see
[Troubleshooting](#26-troubleshooting)), use the address instead: **<https://10.20.0.1/>**.
Both reach the same portal.

The first time, your browser warns that the connection is not private. That's because the
cluster signs its own certificates (there is no internet to reach a public authority). You can
either accept the warning for this site, or trust the cluster's certificate authority (CA) as
below.

### 2.4 Optional: trust the cluster CA

This removes the warnings and is needed if you use `sshproxy.sh` (section 4.3).

1. Download the CA certificate from **<http://10.20.0.1/ca.crt>** (plain `http`, so there is
   no warning), or on macOS/Linux run:

   ```bash
   curl -o pihpc-ca.crt http://10.20.0.1/ca.crt
   ```

   On Windows (PowerShell), use `curl.exe` with the same options.

2. Check it before you trust it. Plain `http` can't prove where the file came from, so compare
   its fingerprint with the **fingerprint sign** at the booth (taped to the service case):

   ```bash
   openssl x509 -noout -fingerprint -sha256 -in pihpc-ca.crt
   ```

   On Windows (PowerShell), without `openssl`:

   ```powershell
   $c = New-Object System.Security.Cryptography.X509Certificates.X509Certificate2 "$PWD\pihpc-ca.crt"; [BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash($c.RawData))
   ```

   (It prints `-` where the sign has `:`.) If the fingerprint doesn't match the sign exactly,
   **stop** and tell the staff.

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

Once it is trusted, both `https://portal/` and `https://10.20.0.1/` load without a warning.

### 2.5 Optional: trust the login nodes' SSH keys

Every node's SSH host key is signed by the cluster's **SSH host CA**. Add that CA to your
laptop once, and SSH never asks "Are you sure you want to continue connecting?" for any login
node.

1. Download the line:

   ```bash
   curl -o ssh_known_hosts http://10.20.0.1/ssh_known_hosts
   ```

   (Windows: `curl.exe -o ssh_known_hosts http://10.20.0.1/ssh_known_hosts`.)

2. Compare its fingerprint with the SSH host CA fingerprint on the booth sign:

   ```bash
   cut -d' ' -f3- ssh_known_hosts | ssh-keygen -l -E sha256 -f -
   ```

   The file is one `@cert-authority` line, which `ssh-keygen` can't read whole, so this strips
   the first two fields and fingerprints the key itself. On Windows (PowerShell):

   ```powershell
   ((Get-Content ssh_known_hosts) -split ' ', 3)[2] | Set-Content hostca.pub
   ssh-keygen -l -E sha256 -f hostca.pub
   ```

   If it doesn't match exactly, stop and tell the staff.

3. Append it to your known hosts file:
   - **macOS and Linux**:

     ```bash
     mkdir -p ~/.ssh && cat ssh_known_hosts >> ~/.ssh/known_hosts
     ```

   - **Windows** (PowerShell):

     ```powershell
     mkdir $HOME\.ssh -Force; Get-Content ssh_known_hosts | Add-Content $HOME\.ssh\known_hosts
     ```

     (That file is `%USERPROFILE%\.ssh\known_hosts`.)

After that, `ssh alice@login` connects with no host-key prompt. Remove the line again after the
event.

### 2.6 Troubleshooting

| Symptom | What to try |
|---|---|
| No `10.20.0.x` address | Check the cable and that the switch port light is on. Try another port or table. With a USB adapter, check the OS sees it (Windows: *Network Connections*; macOS: *System Settings → Network*). |
| A `169.254.x.x` address | DHCP didn't answer. Unplug, wait 5 seconds, plug back in. If it keeps happening, tell the staff. |
| Address OK, but the portal won't load | Use the IP address, `https://10.20.0.1/`, instead of the name. Make sure you typed `https://`. |
| Names like `portal` or `login` don't resolve | Use the IP addresses: portal `10.20.0.1`, login nodes `10.20.0.2` (`login01`) and `10.20.0.3` (`login02`). Names only work when your laptop asks the cluster's DNS; your Wi-Fi's DNS or a VPN may be answering instead. Turning Wi-Fi off often fixes names. |
| Nothing at `10.20.0.x` answers | **Disconnect any VPN** (corporate VPNs often block local networks). Turn off Wi-Fi if the venue network also uses `10.20.0.x`: the two networks clash. |
| You set a static IP before | Set the Ethernet connection back to automatic (DHCP). If you really must set one, never use `10.20.0.1`–`10.20.0.49`: they belong to the cluster, and a clash takes the portal or a login node offline for everyone. |
| Firewall software on your laptop | Allow outgoing connections to `10.20.0.1` (HTTP and HTTPS) and `10.20.0.2`, `10.20.0.3` (SSH). |

Please don't share your laptop's internet connection onto the cable, or run a DHCP server on
it. Every other laptop at the booth gets its address over the same network.

## 3. Get an account

### 3.1 Ask the staff

Accounts are created by the booth staff in the portal's admin panel. Ask at the booth. You
get:
- a **username** (lower case, for example `alice`)
- an **initial password**, shown once to the staff member who creates it
- membership of a **project**, such as `m0001`, which is what your jobs are charged to

At workshops and conferences the staff usually print accounts in advance: each attendee gets
a **slip** with the username, a one-time password and the last day the account works. Event
accounts end automatically after that day (see [8. Etiquette, limits and help](#8-etiquette-limits-and-help)).

### 3.2 First login on the portal

1. Open <https://portal/> (or <https://10.20.0.1/>) and click **Sign in**.
2. Enter your username and initial password. You land on **My account**.

### 3.3 Change your password

1. On **My account**, find **Change password**.
2. Enter your current password, then the new one twice. It needs at least 10 characters
   with 3 of: lower case, upper case, digit, symbol. A passphrase of 16 or more characters is
   also fine.
3. Click **Change password**.

**You must change the initial password before you can do anything else.** Until you do, the
portal shows only **My account**, refuses SSH certificates, and SSH login says
`Your password was set by the staff. Set your own at https://portal/ first`. The same applies
after the staff reset your password.

Change your password on the portal only. `passwd` on a login node doesn't work here: as at many
centres, passwords are changed on the account portal. Changing it signs out your other portal
sessions.

### 3.4 Set up MFA (required for SSH)

Like many HPC centres, PiHPC uses a one-time password (OTP) from an authenticator app on your phone.
Any TOTP app works: FreeOTP, Aegis, Google Authenticator, Microsoft Authenticator, or a
password manager. The app works offline, so your phone doesn't need to be on any network.

1. On **My account**, find **Multi-factor authentication** and click **Enroll an
   authenticator**.
2. In the app, add an account and scan the QR code. No camera? Type the secret shown under
   the QR code (time-based, SHA1, 6 digits, 30 s).
3. Type the 6-digit code from the app and click **Confirm enrollment**. The QR code expires
   after a few minutes; if it does, start again.

Then sign out and sign in again: from now on the portal asks for a code after your password.
You need MFA for SSH certificates too (section 4.2). If you lose your phone, the staff can reset
your MFA.

## 4. Log in with SSH

You need an SSH client. Windows 10 and 11, macOS and Linux all have `ssh` built in: use
PowerShell on Windows, or Terminal on macOS and Linux.

There are two login nodes, `login01` (`10.20.0.2`) and `login02` (`10.20.0.3`). Connect to
**`login`** and it picks one for you, as a big centre's login address does. If names don't work on
your laptop, use `10.20.0.2` instead of `login`.

Your files in `$HOME` and `$SCRATCH` are the same on both login nodes. Running programs and
`tmux` or `screen` sessions live on one node, though: to get back to a `tmux` session, log in
to that node by name (`ssh alice@login01` or `ssh alice@login02`), not to `login`. The banner
and your prompt show which node you are on.

You can't log in to the head node (`portal`); it is for the staff only.

There are three ways in. Pick one.

### 4.1 Password and one-time code

This needs MFA (section 3.4). Replace `alice` with your username:

```bash
ssh alice@login
```

1. If you did section 2.5, SSH doesn't ask about the host. Otherwise, the first time, SSH asks
   whether you trust the host: do section 2.5 instead of typing `yes` blindly.
2. Enter your password, then the 6-digit code from your app when asked.

### 4.2 sshproxy certificate from the portal (easiest on Windows)

sshproxy gives you an SSH certificate that is valid for 24 hours, so you type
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
ssh -i $HOME\.ssh\pihpc alice@login
```

**macOS and Linux**:

```bash
mkdir -p ~/.ssh && mv ~/Downloads/pihpc ~/Downloads/pihpc-cert.pub ~/.ssh/ && chmod 600 ~/.ssh/pihpc
```

```bash
ssh -i ~/.ssh/pihpc alice@login
```

SSH finds `pihpc-cert.pub` automatically because it sits next to `pihpc`.

### 4.3 sshproxy.sh (macOS, Linux, WSL)

This is the safer way. The script creates the key on your laptop and sends only the public
key. It needs `bash` and `curl`, and the CA file from section 2.4.

1. Download the script:

   ```bash
   curl -fsSO --cacert pihpc-ca.crt https://portal/sshproxy.sh && chmod +x sshproxy.sh
   ```

2. Get a certificate. At the prompt, type your password **immediately followed by** your
   6-digit code, with no space (for example `MyPassw0rd!123456`):

   ```bash
   ./sshproxy.sh -u alice -U https://portal -c pihpc-ca.crt
   ```

3. Log in:

   ```bash
   ssh -i ~/.ssh/pihpc alice@login
   ```

If the name `portal` doesn't resolve on your laptop, use `https://10.20.0.1` in both commands
instead (the portal's certificate covers the address too). Run `./sshproxy.sh -h` for the
other options.

### 4.4 Optional: a shortcut

Add this to `~/.ssh/config` (Windows: `$HOME\.ssh\config`), with your username:

```
Host pihpc
    HostName login
    User alice
    IdentityFile ~/.ssh/pihpc
    ControlMaster auto
    ControlPath ~/.ssh/cm-%r@%h:%p
    ControlPersist 10m
```

Then you only need:

```bash
ssh pihpc
```

If names don't work on your laptop, use `HostName 10.20.0.2` instead. The `Control…` lines
reuse one connection for later `ssh` and `scp` commands, so you type your code less often and
don't trip the connection limit (section 4.6). Windows' built-in SSH doesn't support them:
leave those three lines out there.

### 4.5 What you see

After logging in you see the PiHPC banner and a short summary:

```
 * You are on a LOGIN node. Build and submit here; run on compute nodes:
       sbatch -C cpu -q debug job.sh        salloc -C cpu -q interactive -N 1 -t 30
 * File systems:  $HOME (small, backed up)   $SCRATCH (fast, PURGED after 14 days)
                  $CFS/<project> (project space)   quota 10 GiB for all your files
 * Software:      module avail     module load sph      examples in /global/common/software/examples
 * Your queue:    sqs        Usage/projects: showquota, pihpc-projects        Portal: https://portal.pihpc.internal
 Nodes (alloc/idle/other/total): 0/28/0/28    Jobs running: 0  pending: 0
```

The last line is live: how many nodes are busy and how many jobs are queued. (From your
laptop, use `https://portal/` or `https://10.20.0.1/` for the portal.)

### 4.6 If SSH fails

| Message | Cause and fix |
|---|---|
| `Permission denied (publickey,keyboard-interactive,hostbased)` | Wrong password or code, or MFA not enrolled yet. Enroll on the portal, or use sshproxy. |
| The certificate stopped working | It lasts 24 hours. Get a new one (section 4.2 or 4.3). |
| `Connection timed out` after several failed tries | After 5 failures in 10 minutes, your laptop is blocked for 30 minutes. Ask the staff. |
| `UNPROTECTED PRIVATE KEY FILE` | Run `chmod 600 ~/.ssh/pihpc` (macOS/Linux). On Windows, ask the staff. |
| `ssh` suddenly times out after many quick reconnects | Each laptop may open about 10 new SSH connections a minute to the login nodes. Wait a minute and try again. The `ControlMaster` lines in section 4.4 avoid this. |
| `REMOTE HOST IDENTIFICATION HAS CHANGED` or a host-key prompt for `login` | Do section 2.5. If you typed `yes` for `login` before, run `ssh-keygen -R login` first. |
| `Could not resolve hostname login` | Use `10.20.0.2` (`login01`) or `10.20.0.3` (`login02`). See section 2.6. |

## 5. Filesystems

| Variable | Path | Use it for |
|---|---|---|
| `$HOME` | `/global/homes/<first letter>/<user>` | scripts, source code, small results. Backed up nightly. |
| `$SCRATCH` | `/pscratch/sd/<first letter>/<user>` | running jobs, big or temporary files. **Purged**: files neither read nor changed for 14 days are deleted. |
| `$CFS` | `/global/cfs/cdirs` (your project's space is `$CFS/<project>`) | files shared with your project, e.g. `$CFS/m0001` |
| | `/global/common/software` | software and the example jobs (read-only) |

They are shared, so every node sees the same files. Work in `$SCRATCH`:

```bash
cd $SCRATCH
```

See how much you use and which projects and QOS you have:

```bash
showquota
```

You have one **quota of 10 GiB and 200,000 files** for everything you own on the cluster's
storage: `$HOME`, `$SCRATCH` and the files you create in `$CFS` project directories all count,
because they live on the same disk. Past 10 GiB you have 7 days to tidy up; at 12 GiB, or
after the 7 days, writing fails with `Disk quota exceeded`. `showquota` shows where you stand
(the numbers are refreshed every 10 minutes).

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

Also available: `python` (with NumPy, SciPy, matplotlib and mpi4py), `hdf5`, `lammps`,
`espresso` (Quantum ESPRESSO) and `bio` (BWA, samtools, bcftools). `module help <name>` says
what each one gives you.

### 6.2 The two rules

On PiHPC, as on most production systems, you choose:
1. **A node type with `-C`**: `-C cpu` (compute nodes) or `-C vis` (the visualisation node).
   This is **required**. You don't choose a partition.
2. **A QOS with `-q`**. If you leave it out, you get `regular`.

| QOS | Max time | Limits | Use it for |
|---|---|---|---|
| `debug` | 30 min | 2 nodes per job, 2 running jobs per user | quick tests: **start here** |
| `regular` | 4 h | whole nodes | the default; bigger runs |
| `interactive` | 2 h | 2 jobs per user (a two-part `srun` counts as 2); `salloc` and `srun` only | working live on a node |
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
| `scontrol hold 1234` / `scontrol release 1234` | keep a pending job from starting, or let it go |
| `scontrol update job=1234 TimeLimit=00:10:00` | shorten a pending job's time limit |

You can't change a job's QOS, partition or node type (`-C`) after you submit it: you get
`Job update refused: … Cancel the job and submit it again`. Do just that.

The portal's **My account** page also lists your jobs (with Cancel, Hold and Release
buttons) and your finished jobs from the last 7 days. The status page at
<https://portal/> shows every node's load and temperature.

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

The monitor at the booth is driven by the **vis** node, which is also `login01`. A job with
`-C vis` runs on that login node, so a heavy one slows down everyone logged in there; if
`login01` feels slow, use `login02`. It plays two demos, SPH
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

Both parts of this command use the `interactive` QOS, and each counts as a job, so it uses
both of your 2 interactive jobs. Close any other `salloc` first. The kiosk demos themselves
use at most 4 compute nodes, so the rest stay free for attendees.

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
scp -i ~/.ssh/pihpc alice@login:/pscratch/sd/a/alice/hello-mpi/*.out .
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
  logged. Section [9](#9-what-other-users-can-see) says what other users can see.
- Exploring and breaking things is welcome, but only inside your own account.

**What happens to your account and files after the event.** Event accounts stop working
after the last day printed on your slip. 7 days later, the account, its `$HOME` and its
`$SCRATCH` are **deleted** for good. The nightly snapshots of `$HOME` on the head node roll
over within a week after that, so nothing is kept. Copy what you want before the end (see
[7.](#7-your-first-jobs) for `scp`). Staff and long-term accounts have no end date.

### Getting help

- **Booth staff** can create accounts, reset passwords and MFA, unblock your laptop, and
  explain any error.
- The **portal status page** (<https://portal/>) shows whether nodes are up or busy.
- `man sbatch`, `man srun` and `module help <name>` work on the login node.
- Every example has a `README.md` that explains the science and the Slurm options.
- After the event, the Slurm documentation (slurm.schedmd.com) and your own centre's user
  documentation describe the same commands.

## 9. What other users can see

PiHPC is a shared system, set up like a real HPC centre.
Like those systems it is open by default in some places and private in others. This
section says which, so you can decide what to put where.

### 9.1 Slurm: your jobs are public, your environment is not

PiHPC sets no `PrivateData` in `slurm.conf`, so every user can see every job, as at most centres.

| Anyone can see | Only you (and admins) can see |
|---|---|
| `squeue`: user, job name, state, nodes, pending reason | the job's environment variables |
| `scontrol show job <id>`: `Command` (script path), `WorkDir`, `StdOut`/`StdErr` paths, `Comment`, account, QOS, resources | the batch script itself (`scontrol write batch_script <id>`) |
| `sacct -j <id> -o SubmitLine`: the **complete `sbatch`/`salloc` command line**, including `--export=VAR=value`, `--comment` and script arguments | |

Try it on one of your own jobs: `sacct -j <id> -o JobID,User,SubmitLine%120`.

**Do:** pass secrets through a file only you can read (`chmod 600`), read at run time.
**Don't:** put passwords or tokens in job names, comments, `--export=...=value`, script
arguments, or the script itself (scripts get copied, shared and committed).
`--export=NONE` keeps your login environment out of a job; it does not hide the command line.

### 9.2 Processes

On the login nodes `/proc` is mounted with `hidepid`: `ps` and `top` show only your own
processes. **Compute nodes don't do this**: in the `shared` QOS several users' jobs run on
one node, and anyone with a job there can see every process's command line. Never put a
secret in a command's arguments (`mysql -pSECRET`, `curl -u user:SECRET`); let the tool
prompt or read a file. Remember that interactive commands are also saved in
`~/.bash_history`.

### 9.3 File systems

| Path | Created as | Who can get in |
|---|---|---|
| `$HOME` (`/global/homes/<x>/<user>`) | `drwx------` | only you |
| `$SCRATCH` (`/pscratch/sd/<x>/<user>`) | `drwx------` | only you |
| `$CFS/<project>` | `drwxrws---` `root:<project>` (setgid) | every member of the project, read **and write** |
| `/tmp` on login and compute nodes | `drwxrwxrwt` | shared by everyone on that node |

* The parent directories (`/global/homes/<x>/`) are listable, so user names are not secret.
* A `chmod` on your `$HOME` or `$SCRATCH` applies to every user on the cluster.
  `chmod 755` (or `chmod -R a+rX ~`) makes everything below readable: SSH keys, cloud
  credentials, shell history. `chmod 711` hides file *names* but not files whose name can
  be guessed (`.netrc`, `.aws/credentials`, `.pgpass`, ...) or learned from Slurm
  (`WorkDir`, `StdOut`).
* **umask.** Login sessions get `umask 0002` (Debian's default for users with a private
  group), and batch jobs inherit the umask of the shell that ran `sbatch`. New files are
  then group-writable: harmless in your private directories (the group is just you), but
  in a setgid `$CFS` directory that group is your whole project. Put `umask 027` (or
  `077`) in `~/.bashrc` if you want new files private by default, and share deliberately.
* There are no ACLs to share with one person: NFSv4 clients don't support `setfacl`.
  Share through your project's `$CFS`, or ask staff for a project.
* NFS uses `root_squash`: root on a client node cannot read your files over NFS. Cluster
  admins on the head node still can, as on any system; don't store what you wouldn't
  give the staff.
* `/tmp` is shared per node and not cleaned per job. Use `mktemp` (creates `600` files),
  or better `$SCRATCH`, and never fixed names like `/tmp/out.txt`.
* `$SCRATCH` is purged and `$HOME` is backed up nightly by the staff: secrets belong in
  `$HOME` with mode `600`, not in scratch.

### 9.4 SSH keys and certificates

Logins use your password and OTP, or a 24-hour **sshproxy certificate**, and PiHPC ignores `~/.ssh/authorized_keys`
for users, so a stolen key can't log in *here*. Keys for GitHub and other systems still
live in `~/.ssh`: keep the directory `700`, private keys `600`, and use a passphrase
(`ssh-keygen -p -f <key>`). Never copy a shared or deploy key into your account.

### 9.5 The network

Traffic between cluster nodes, including your files over NFS, is not encrypted, as on most
clusters. Other users cannot read it: capturing traffic needs root on a node, and only staff can
log in to the network switches. Encrypt anything sensitive yourself before you copy it here, and
use `ssh` or `scp`, never plain-text tools, from your laptop.

### 9.6 Check yourself

```bash
ls -ld ~ $SCRATCH                                     # want drwx------
find ~ $SCRATCH -perm -o+r -not -type l | head        # world-readable files
find ~ -maxdepth 2 \( -name '.netrc' -o -name '.pgpass' -o -name 'credentials' -o -name 'id_*' \) -not -name '*.pub' -perm /077 -ls
ls -l ~/.bash_history                                 # want -rw-------
umask                                                 # 0002 by default here
sacct -X -S now-7days -o JobID,SubmitLine%150         # what others can read about your jobs
git log -p --all | grep -i -E 'password|token|secret' # in your repositories
```

If a secret did leak: **revoke or rotate it first**, then clean up (permissions, history,
git), and tell the owner of the service.
