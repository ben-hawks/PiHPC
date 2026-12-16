# PiHPC quick start

**A 30-Pi supercomputer, set up like NERSC Perlmutter.** Wired only: no Wi-Fi, no internet.
Full guide: `docs/USER-GUIDE.md`.

### 1. Connect

1. Plug an Ethernet cable (or a USB Ethernet adapter) into this table's switch.
2. Your laptop gets an address `10.10.0.200`–`10.10.0.250`. "No internet" is normal.
3. Open **https://10.10.0.1/** and accept the certificate warning (or trust
   `https://10.10.0.1/ca.crt`).

No address or no portal? Disconnect your VPN, use IP addresses rather than names, and switch
Ethernet back to DHCP. Then ask the staff.

<!-- TODO: add the cluster CA's SHA-256 fingerprint here so attendees can check /ca.crt. -->

### 2. Account and MFA

1. Ask the staff for a username and initial password.
2. Sign in on the portal. Under **My account**, change your password.
3. Click **Enroll an authenticator**, scan the QR code with any TOTP app, and confirm with a
   code.

### 3. Log in

```
ssh alice@10.10.0.2
```

Use your username. Enter your password, then the 6-digit code. Or, for a 24-hour key: on
**My account**, click **Get a certificate**, save `pihpc` and `pihpc-cert.pub` in `~/.ssh`,
then:

```
ssh -i ~/.ssh/pihpc alice@10.10.0.2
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
| Manage jobs | `sqs` · `sacct -j <id>` · `scancel <id>` · `showquota` |
| Files | `$HOME` small, backed up · `$SCRATCH` work here, purged after 14 days · `$CFS/<project>` shared |
| Be nice | Nothing heavy on the login node. Give nodes back. Copy your results home with `scp`. |

**Stuck? Ask anyone at the booth.**
