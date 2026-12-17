# Managed switches

The travel build has three managed switches on the cluster network:

| Name | Address | Model | Where | Ports |
|---|---|---|---|---|
| `sw-core` | 10.10.0.11 | TP-Link TL-SG108E | service case | 1 case A, 2 case B, 3 `head01`, 4 staff laptop, 5 spare |
| `sw-cab-a` | 10.10.0.12 | TP-Link SG2218 (or TL-SG2218) | compute case A | 1–16 boards, SFP 17 uplink to core port 1 |
| `sw-cab-b` | 10.10.0.13 | TP-Link SG2218 (or TL-SG2218) | compute case B | 1–15 boards, 16 uplink to core port 2 |

The user switch and the four table switches are unmanaged and need no setup.

PiHPC uses no VLANs or other switch features: the cluster and attendee networks stay apart
because they use separate switches and cables. Out of the box the managed switches work as plain
switches. The setup below is about who can get into them. A switch's admin page can mirror
ports, so whoever logs in can see cluster traffic that is not encrypted, such as NFS. Left with
its default login and an address on the cluster network, any job could do that.

Do this once, at home, before the first trip, and again after a factory reset.

## What Ansible does

- `pihpc_switches` in `ansible/group_vars/all.yml` lists the names and addresses above. Change
  them there if yours differ; a run stops if an address is outside the cluster network, inside
  `pihpc_dhcp_pool`, or already used. Set `pihpc_switches: []` for unmanaged switches.
- The names resolve for staff: `sw-core.pihpc.internal` and so on.
- Every node users can log in to or run jobs on (all but a dedicated head) refuses to open
  connections to those addresses, and blocks the TL-SG108E's broadcast management protocol
  (UDP 29808 and 29809), so no job or login session can reach an admin page. IPv6 is off on the nodes' cluster interface, so the switches'
  link-local addresses are out of reach as well.
- It generates the switches' admin password (below) in `ansible/secrets/switch_admin`. Ansible
  cannot log in to the switches: you type the password in yourself.

The firewall only covers the addresses in `pihpc_switches`. A switch that is still asking for an
address by DHCP gets one from the head's pool instead, which nodes *can* reach. That is why each
switch gets a fixed address below.

## Before you start

- The password: from `ansible/`, run `ansible head01 -m debug -a var=pihpc_switch_password`.
  It runs on the laptop and does not touch the head. The first time, it generates the password
  and saves it in `ansible/secrets/switch_admin`; after that it prints the same one. Keep it with
  the rest of `ansible/secrets`.
- Firmware: the cluster has no internet, so download the latest firmware for each model (and the
  matching hardware version, printed on the label) from TP-Link's support site on the laptop.
- A laptop with wired Ethernet and one patch cable.

## Set up each switch

Do one switch at a time, with nothing else plugged into it.

1. **Reset it.** With the switch powered, hold the Reset button for about 10 seconds until the
   lights flash. This makes sure no earlier setting is left.
2. **Connect.** Cable the laptop to any RJ45 port and give the laptop the address
   `192.168.0.10/24`. TP-Link's usual factory address is `192.168.0.1`, with user and password
   `admin`; the label on the switch shows the real defaults if they differ. Open
   `http://192.168.0.1` in a browser.
3. **Change the admin password** to the one in `ansible/secrets/switch_admin`. Newer firmware
   asks for this at the first login. Keep the user name `admin`.
4. **Update the firmware** (System Tools, Firmware Upgrade). The switch restarts. Log in again.
5. **Set the fixed address** (System, IP Setting): DHCP off, address from the table above,
   netmask `255.255.255.0`, gateway `10.10.0.1`. Save. The page stops answering at the old
   address; set the laptop to `10.10.0.199/24` (outside the DHCP pool) and open `http://10.10.0.11` (or `.12`, `.13`).
6. **Turn off what PiHPC does not use:**
   - SG2218: leave it in standalone mode (no Omada controller or cloud management), turn off
     Telnet and SNMP, and keep SSH and HTTPS for management if you want them; turn off plain HTTP
     once HTTPS works.
   - TL-SG108E: it has no settings to turn off. Its web page is plain HTTP and its setup
     utility sends the password over the network unencrypted, so log in to it only from the
     staff laptop on core port 4 or directly cabled, never from a node.
7. **Let ports come up at once.** PiHPC has no loops between switches, so spanning tree only
   adds a delay before a newly powered Pi can talk. On the SG2218, turn spanning tree off, or set
   ports 1–16 as edge ports. The TL-SG108E has no spanning tree to change. Then run the
   cold-start test in [PACKING.md](PACKING.md#before-the-first-trip).
8. **Save the configuration.** On the SG2218, *Save Config* (top right), or the settings are lost
   at the next power cycle. The TL-SG108E saves as it goes.
9. **Label it** with its name and address.

## Check it

With the cluster up and the switches in their cases:

```bash
# from the staff laptop on core switch port 4: each admin page answers
curl -sI http://sw-core.pihpc.internal | head -1
curl -skI https://sw-cab-a.pihpc.internal | head -1
curl -skI https://sw-cab-b.pihpc.internal | head -1
```

```bash
# from a login node, as a user: refused at once
curl -m 5 -sI http://sw-core.pihpc.internal || echo "blocked, as it should be"
```

```bash
# on the head: no switch holds a DHCP lease (it would mean it lost its fixed address)
cat /var/lib/misc/dnsmasq.leases
```

The staff laptop gets its address from the head's DHCP pool when it is plugged into core port 4.

## If a switch is replaced or reset

Repeat the steps above. Until it has its fixed address, a reset switch asks for DHCP and gets a
pool address that nodes can reach: set it up before the cluster is open to users.

## The SFP uplink in case A

`sw-cab-a` uplinks through a TP-Link TL-SM331T RJ45 module in SFP slot 17. TP-Link does not list
that module as tested with the SG2218, so check it while you have the switch out: plug the module
in, cable it to the laptop, and look for a link light. If there is none, use the fallback in
[PACKING.md](PACKING.md#wiring-inside-a-compute-case).
