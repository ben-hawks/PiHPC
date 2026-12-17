# PiHPC quick start

**A 30-Pi supercomputer, set up like a production HPC centre.** Wired only: the cluster has no Wi-Fi and no internet.
Full guide: `docs/USER-GUIDE.md`.

### 1. Connect

1. Plug an Ethernet cable into this table's switch. No port? Ask the staff for a USB-C
   Ethernet adapter.
2. Your laptop gets an address `10.20.0.50`–`10.20.0.250`. "No internet" on the cable is
   normal; **Wi-Fi can stay on** for the internet.
3. Open **https://portal/** (or **https://10.20.0.1/**) and accept the certificate warning, or
   trust the CA from `http://10.20.0.1/ca.crt`. Check it first against the fingerprint sign at
   the booth: `openssl x509 -noout -fingerprint -sha256 -in ca.crt`.
4. Optional, no SSH host-key prompts: get `http://10.20.0.1/ssh_known_hosts`, check
   `cut -d' ' -f3- ssh_known_hosts | ssh-keygen -l -E sha256 -f -` against the sign, and append it to
   `~/.ssh/known_hosts`.

No address or no portal? Disconnect your VPN, use IP addresses rather than names (portal
`10.20.0.1`, login `10.20.0.2`), and switch Ethernet back to DHCP. Then ask the staff.

### 2. Account and MFA

1. Ask the staff for a username and initial password.
2. Sign in on the portal. Under **My account**, change your password.
3. Click **Enroll an authenticator**, scan the QR code with any TOTP app, and confirm with a
   code.

### 3. Log in

```
ssh alice@login
```

Use your username. `login` picks one of two login nodes (`login01`, `login02`; same files on
both). Name doesn't work? Use `10.20.0.2`. Enter your password, then the 6-digit code. Or,
for a 24-hour key: on **My account**, click **Get a certificate**, save `pihpc` and
`pihpc-cert.pub` in `~/.ssh`, then:

```
ssh -i ~/.ssh/pihpc alice@login
```

### 4. First job

```
cp -r /global/common/software/examples/hello-mpi $SCRATCH/ && cd $SCRATCH/hello-mpi
```

```
make && sbatch hello.sbatch
```

```
sqs
```

```
cat hello-mpi-*.out && ./check.sh
```

### Remember

| | |
|---|---|
| Every job needs | `-C cpu`, plus a QOS: `-q debug` (30 min, 2 nodes) · `regular` (default, 4 h) · `shared` (1 node) · `interactive` (`salloc` only) |
| Interactive | `salloc -C cpu -q interactive -N 1 -t 30`, then `srun …`, then `exit` |
| Manage jobs | `sqs` · `sacct -j <id>` · `scancel <id>` · `showquota` · `pihpc-projects` |
| Files | `$HOME` backed up · `$SCRATCH` work here, purged after 14 days · 10 GiB quota for all your files · `$CFS/<project>` shared |
| SSH times out? | Too many quick reconnects: wait a minute. Back to a `tmux` session: `ssh` to `login01` or `login02` by name. |
| Be nice | Nothing heavy on the login node. Give nodes back. Copy your results home with `scp`. |

**Stuck? Ask anyone at the booth.**
