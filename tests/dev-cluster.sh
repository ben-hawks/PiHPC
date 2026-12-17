#!/usr/bin/env bash
# dev-cluster.sh -- single-node PiHPC development environment in a plain
# container (no systemd). Daemons are started directly in the background and
# tracked by PID files under /run/pihpc-dev.
#
#   sudo tests/dev-cluster.sh install   # apt-get the packages (needs a network once)
#   sudo tests/dev-cluster.sh start     # PKI, munge, slapd, MariaDB, slurmdbd, slurmctld,
#                                       # slurmd, sssd, node-exporter, seed users, portal
#   sudo tests/dev-cluster.sh status
#   sudo tests/dev-cluster.sh stop      # stop everything this script started
#   sudo tests/dev-cluster.sh reset     # stop and wipe LDAP/Slurm/portal state
#   sudo tests/dev-cluster.sh portal    # (re)start only the portal (after code edits)
#
# Layout mirrors production (ARCHITECTURE.md): /etc/pihpc/{cluster.json,
# ldap-admin.secret,users.oath,ssh/user_ca,ca.crt}, /usr/local/sbin/pihpc-admin,
# portal as user "pihpc_portal" with the production sudo rule, Perlmutter-style
# /global/homes, /pscratch/sd and /global/cfs/cdirs.
#
# Differences from production (documented, deliberate):
#   * one container plays login01 (head/login) and nid0001 (slurmd, cpu+vis);
#     nid0002 is configured but has no slurmd, so it shows as down;
#   * proctrack/linuxproc + task/none instead of cgroup v2 (no systemd here);
#   * jobs need -C cpu|vis, as in production (job_submit.lua is installed);
#   * portal listens on plain HTTP 127.0.0.1:8099 without nginx, so cookies
#     are not marked Secure (cookie_secure=false in the dev portal.ini).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"
RUN=/run/pihpc-dev
LOG=/var/log/pihpc-dev
ETC=/etc/pihpc
BASE_DN="dc=pihpc,dc=internal"
ADMIN_DN="cn=admin,$BASE_DN"
PORTAL_PORT="${PORTAL_PORT:-8099}"
PORTAL_LIB=/usr/local/lib/pihpc/portal
HOST="$(hostname)"
NCPU="$(nproc)"
PY=/usr/bin/python3   # Debian's python3 with python3-flask/ldap3/waitress

PACKAGES="slurm-wlm slurmdbd mariadb-server munge slapd ldap-utils sssd-ldap sssd-tools
libnss-sss libpam-sss python3-flask python3-ldap3 python3-waitress
prometheus-node-exporter openssh-client openssl sudo curl"

# Dev-only credentials (printed at the end; also in /etc/pihpc/dev-users.txt)
DEV_ADMIN_PW="Admin-PiHPC-2026"
DEV_ALICE_PW="Wonderland-Pi-2026"
DEV_BOB_PW="Hammer-Time-2026"

say() { printf '\033[1;34m==>\033[0m %s\n' "$*"; }
die() { printf '\033[1;31mERROR:\033[0m %s\n' "$*" >&2; exit 1; }
need_root() { [[ $EUID -eq 0 ]] || die "run as root (sudo $0 $*)"; }

pid_alive() { [[ -f "$RUN/$1.pid" ]] && kill -0 "$(cat "$RUN/$1.pid")" 2>/dev/null; }

# bg NAME CMD... : start CMD in the background (it must stay in the foreground)
bg() {
    local name="$1"; shift
    if pid_alive "$name"; then echo "   $name already running (pid $(cat "$RUN/$name.pid"))"; return; fi
    setsid "$@" >>"$LOG/$name.log" 2>&1 < /dev/null &
    echo $! > "$RUN/$name.pid"
    echo "   started $name (pid $!)"
}

wait_for() {  # wait_for DESCRIPTION SECONDS CMD...
    local what="$1" secs="$2"; shift 2
    for _ in $(seq 1 "$((secs * 2))"); do
        if "$@" >/dev/null 2>&1; then return 0; fi
        sleep 0.5
    done
    die "timed out waiting for $what (see $LOG)"
}

secret() {  # secret FILE : create a random secret once
    [[ -s "$1" ]] || { umask 077; head -c 32 /dev/urandom | base64 | tr -d '/+=\n' | head -c 32 > "$1"; }
    cat "$1"
}

cmd_install() {
    need_root
    export DEBIAN_FRONTEND=noninteractive
    echo "slapd slapd/no_configuration boolean true" | debconf-set-selections
    apt-get update
    # shellcheck disable=SC2086
    apt-get install -y $PACKAGES
}

setup_dirs() {
    install -d -m 755 "$RUN" "$LOG" "$ETC" /var/log/pihpc /var/log/slurm \
        /global/homes /pscratch /pscratch/sd /global/cfs /global/cfs/cdirs /global/common/software
    install -d -m 700 /var/lib/pihpc "$ETC/ssh"
    chmod 1777 /pscratch/sd || true
    chmod 755 /pscratch/sd
    if ! grep -q "pihpc-dev" /etc/hosts; then
        echo "127.0.0.1 ldap slurmctl slurmdb portal repo nfs ntp login01 nid0001 # pihpc-dev" >> /etc/hosts
    fi
}

setup_pki() {
    local pki="$ETC/dev-pki"
    [[ -f "$ETC/ca.crt" && -f "$pki/ldap.crt" ]] && return
    say "Creating development CA and LDAP server certificate"
    install -d -m 700 "$pki"
    openssl req -x509 -newkey rsa:2048 -nodes -days 3650 -subj "/CN=PiHPC dev CA" \
        -keyout "$pki/ca.key" -out "$pki/ca.crt" 2>/dev/null
    openssl req -newkey rsa:2048 -nodes -subj "/CN=ldap" -keyout "$pki/ldap.key" -out "$pki/ldap.csr" 2>/dev/null
    printf 'subjectAltName=DNS:ldap,DNS:localhost,DNS:%s,IP:127.0.0.1\nextendedKeyUsage=serverAuth\n' "$HOST" > "$pki/ext.cnf"
    openssl x509 -req -in "$pki/ldap.csr" -CA "$pki/ca.crt" -CAkey "$pki/ca.key" -CAcreateserial \
        -days 3650 -extfile "$pki/ext.cnf" -out "$pki/ldap.crt" 2>/dev/null
    install -m 644 "$pki/ca.crt" "$ETC/ca.crt"
    chgrp openldap "$pki/ldap.key"; chmod 640 "$pki/ldap.key"; chmod 711 "$pki"
    printf 'BASE %s\nURI ldap://ldap\nTLS_CACERT %s/ca.crt\nTLS_REQCERT demand\n' "$BASE_DN" "$ETC" > /etc/ldap/ldap.conf
}

start_munge() {
    say "munge"
    if [[ ! -s /etc/munge/munge.key ]]; then
        dd if=/dev/urandom bs=1 count=1024 of=/etc/munge/munge.key 2>/dev/null
    fi
    chown munge:munge /etc/munge/munge.key; chmod 400 /etc/munge/munge.key
    install -d -o munge -g munge -m 755 /run/munge
    bg munged runuser -u munge -- /usr/sbin/munged -F
    wait_for munge 10 munge -n
}

init_slapd() {
    [[ -f /etc/ldap/slapd.d/.pihpc-dev ]] && return
    say "Initialising slapd (cn=config, $BASE_DN)"
    local pw rootpw tmp
    pw="$(secret "$ETC/ldap-admin.secret")"; chmod 600 "$ETC/ldap-admin.secret"
    rootpw="$(slappasswd -s "$pw")"
    rm -rf /etc/ldap/slapd.d/* /var/lib/ldap/*
    install -d -o openldap -g openldap -m 750 /etc/ldap/slapd.d /var/lib/ldap /run/slapd
    tmp="$(mktemp)"
    cat > "$tmp" <<EOF
dn: cn=config
objectClass: olcGlobal
cn: config
olcPidFile: /run/slapd/slapd.pid
olcArgsFile: /run/slapd/slapd.args
olcTLSCACertificateFile: $ETC/ca.crt
olcTLSCertificateFile: $ETC/dev-pki/ldap.crt
olcTLSCertificateKeyFile: $ETC/dev-pki/ldap.key
olcTLSProtocolMin: 3.3
olcLogLevel: none

dn: cn=module{0},cn=config
objectClass: olcModuleList
cn: module{0}
olcModulePath: /usr/lib/ldap
olcModuleLoad: back_mdb

dn: cn=schema,cn=config
objectClass: olcSchemaConfig
cn: schema

include: file:///etc/ldap/schema/core.ldif
include: file:///etc/ldap/schema/cosine.ldif
include: file:///etc/ldap/schema/nis.ldif
include: file:///etc/ldap/schema/inetorgperson.ldif

dn: olcDatabase={-1}frontend,cn=config
objectClass: olcDatabaseConfig
objectClass: olcFrontendConfig
olcDatabase: {-1}frontend
olcSizeLimit: 2000
olcAccess: {0}to * by dn.exact=gidNumber=0+uidNumber=0,cn=peercred,cn=external,cn=auth manage by * break

dn: olcDatabase={0}config,cn=config
objectClass: olcDatabaseConfig
olcDatabase: {0}config
olcAccess: {0}to * by dn.exact=gidNumber=0+uidNumber=0,cn=peercred,cn=external,cn=auth manage by * break

dn: olcDatabase={1}mdb,cn=config
objectClass: olcDatabaseConfig
objectClass: olcMdbConfig
olcDatabase: {1}mdb
olcDbDirectory: /var/lib/ldap
olcDbMaxSize: 104857600
olcSuffix: $BASE_DN
olcRootDN: $ADMIN_DN
olcRootPW: $rootpw
olcDbIndex: objectClass eq
olcDbIndex: uid,memberUid,cn eq
olcDbIndex: uidNumber,gidNumber eq
olcAccess: {0}to * by dn.exact=gidNumber=0+uidNumber=0,cn=peercred,cn=external,cn=auth manage by * break
olcAccess: {1}to attrs=userPassword by anonymous auth by * none
olcAccess: {2}to attrs=shadowLastChange by * read
olcAccess: {3}to * by * read
EOF
    slapadd -n0 -F /etc/ldap/slapd.d -l "$tmp"
    rm -f "$tmp"
    chown -R openldap:openldap /etc/ldap/slapd.d /var/lib/ldap
    touch /etc/ldap/slapd.d/.pihpc-dev
    SLAPD_SEED=1
}

start_slapd() {
    say "slapd"
    init_slapd
    install -d -o openldap -g openldap -m 755 /run/slapd
    bg slapd /usr/sbin/slapd -d 0 -h "ldap:/// ldapi:///" -u openldap -g openldap -F /etc/ldap/slapd.d
    wait_for slapd 15 ldapsearch -Q -Y EXTERNAL -H ldapi:/// -b cn=config -s base
    if [[ "${SLAPD_SEED:-0}" == 1 ]]; then
        ldapadd -Q -Y EXTERNAL -H ldapi:/// >/dev/null <<EOF
dn: $BASE_DN
objectClass: dcObject
objectClass: organization
dc: pihpc
o: PiHPC

dn: ou=people,$BASE_DN
objectClass: organizationalUnit
ou: people

dn: ou=groups,$BASE_DN
objectClass: organizationalUnit
ou: groups

# As in production (ldap_server role): fixed GID below the project range
dn: cn=pihpc_admins,ou=groups,$BASE_DN
objectClass: posixGroup
cn: pihpc_admins
gidNumber: 59000
description: Cluster administrators
EOF
    fi
    wait_for "LDAP StartTLS" 10 ldapsearch -x -ZZ -H ldap://ldap -b "$BASE_DN" -s base
}

start_mariadb() {
    say "MariaDB"
    install -d -o mysql -g mysql -m 755 /run/mysqld
    if [[ ! -d /var/lib/mysql/mysql ]]; then
        mariadb-install-db --user=mysql --datadir=/var/lib/mysql >/dev/null
    fi
    bg mariadb /usr/sbin/mariadbd --user=mysql --datadir=/var/lib/mysql \
        --socket=/run/mysqld/mysqld.sock --bind-address=127.0.0.1 --innodb-buffer-pool-size=64M
    wait_for mariadb 30 mariadb -e "select 1"
    local pw
    pw="$(secret "$ETC/dev-slurmdb.secret")"
    mariadb -e "CREATE DATABASE IF NOT EXISTS slurm_acct_db;
        CREATE USER IF NOT EXISTS 'slurm'@'localhost' IDENTIFIED BY '$pw';
        ALTER USER 'slurm'@'localhost' IDENTIFIED BY '$pw';
        GRANT ALL ON slurm_acct_db.* TO 'slurm'@'localhost'; FLUSH PRIVILEGES;"
}

write_slurm_conf() {
    install -d -m 755 /etc/slurm
    install -d -o slurm -g slurm -m 755 /var/spool/slurmctld /var/log/slurm
    install -d -m 755 /var/spool/slurmd
    cat > /etc/slurm/slurm.conf <<EOF
# PiHPC development slurm.conf (generated by tests/dev-cluster.sh)
ClusterName=pihpc
SlurmctldHost=$HOST(127.0.0.1)
SlurmUser=slurm
AuthType=auth/munge
CredType=cred/munge
StateSaveLocation=/var/spool/slurmctld
SlurmdSpoolDir=/var/spool/slurmd
SlurmctldPidFile=/run/slurmctld.pid
SlurmdPidFile=/run/slurmd.pid
SlurmctldLogFile=/var/log/slurm/slurmctld.log
SlurmdLogFile=/var/log/slurm/slurmd.log
# Production uses proctrack/cgroup + task/cgroup,task/affinity (cgroup v2); not available here.
ProctrackType=proctrack/linuxproc
TaskPlugin=task/none
ReturnToService=2
SlurmdTimeout=60
SchedulerType=sched/backfill
SelectType=select/cons_tres
SelectTypeParameters=CR_Core_Memory
DefMemPerCPU=256
PriorityType=priority/multifactor
PriorityWeightQOS=10000
PriorityWeightFairshare=1000
AccountingStorageType=accounting_storage/slurmdbd
AccountingStorageHost=localhost
AccountingStorageEnforce=associations,limits,qos
JobAcctGatherType=jobacct_gather/linux
JobCompType=jobcomp/none
# Same submission policy as production (-C cpu|vis required, QOS rules).
JobSubmitPlugins=lua
EnforcePartLimits=ALL
MpiDefault=none
Licenses=display:1
NodeName=nid0001 NodeHostname=$HOST NodeAddr=127.0.0.1 CPUs=$NCPU RealMemory=3000 Features=cpu,vis State=UNKNOWN
# nid0002 has no slurmd in the dev container: give it a port nothing listens on so it shows as down.
NodeName=nid0002 NodeAddr=127.0.0.2 Port=6899 CPUs=4 RealMemory=900 Features=cpu State=UNKNOWN
PartitionName=cpu Nodes=nid[0001-0002] Default=YES MaxTime=04:00:00 State=UP
PartitionName=vis Nodes=nid0001 MaxTime=02:00:00 State=UP
EOF
    sed 's/{{ pihpc_slurm_default_qos }}/regular/g' \
        "$REPO/ansible/roles/slurm/templates/job_submit.lua.j2" > /etc/slurm/job_submit.lua
    chmod 644 /etc/slurm/job_submit.lua
    # $SCRATCH, $CFS etc., as the login role sets them on every node
    cat > /etc/profile.d/pihpc.sh <<'PROFILE'
if [ "$(id -u)" -ge 20000 ]; then
    u0=$(printf %.1s "$USER")
    export SCRATCH=/pscratch/sd/$u0/$USER
    export CFS=/global/cfs/cdirs
    export NERSC_HOST=pihpc
    export PIHPC_CLUSTER=pihpc
fi
PROFILE
    local pw
    pw="$(cat "$ETC/dev-slurmdb.secret")"
    cat > /etc/slurm/slurmdbd.conf <<EOF
AuthType=auth/munge
DbdHost=localhost
SlurmUser=slurm
StorageType=accounting_storage/mysql
StorageHost=localhost
StorageUser=slurm
StoragePass=$pw
StorageLoc=slurm_acct_db
LogFile=/var/log/slurm/slurmdbd.log
PidFile=/run/slurmdbd.pid
EOF
    chown slurm:slurm /etc/slurm/slurmdbd.conf; chmod 600 /etc/slurm/slurmdbd.conf
}

start_slurm() {
    say "Slurm (slurmdbd, slurmctld, slurmd)"
    write_slurm_conf
    bg slurmdbd /usr/sbin/slurmdbd -D
    wait_for slurmdbd 30 sacctmgr -n show cluster
    if ! sacctmgr -nP show cluster format=Cluster | grep -qx pihpc; then
        sacctmgr -i add cluster pihpc >/dev/null
    fi
    # Perlmutter-style QOS (ARCHITECTURE.md section 6)
    qos() { local n="$1"; shift
        sacctmgr -nP show qos "$n" format=Name | grep -qx "$n" || sacctmgr -i add qos "$n" >/dev/null
        sacctmgr -i modify qos "$n" set "$@" >/dev/null || true; }
    qos debug Priority=1000 MaxWall=00:30:00 MaxTRESPerJob=node=2 MaxJobsPerUser=2 "Description=debug: 30 min, 2 nodes"
    qos regular Priority=100 MaxWall=04:00:00 "Description=regular: default, whole nodes"
    qos interactive Priority=1000 MaxWall=02:00:00 MaxJobsPerUser=2 "Description=interactive: salloc only"
    qos shared Priority=100 MaxWall=04:00:00 MaxTRESPerJob=node=1 "Description=shared: cores shared, 1 node"
    qos premium Priority=10000 MaxWall=04:00:00 "Description=premium: admin-granted"
    sacctmgr -i modify account where name=root cluster=pihpc set qos=debug,regular,interactive,shared,premium defaultqos=regular >/dev/null || true
    bg slurmctld /usr/sbin/slurmctld -D
    wait_for slurmctld 30 scontrol ping
    bg slurmd /usr/sbin/slurmd -D -N nid0001
    wait_for "slurmd registration" 30 bash -c "sinfo -h -n nid0001 -o %T | grep -Eqv 'unk|down'"
    scontrol update NodeName=nid0001 State=RESUME >/dev/null 2>&1 || true
    scontrol update NodeName=nid0002 State=DOWN Reason="dev container: no slurmd for this node" >/dev/null 2>&1 || true
}

start_sssd() {
    say "sssd (NSS for LDAP users, as on every node)"
    cat > /etc/sssd/sssd.conf <<EOF
[sssd]
services = nss, pam
domains = pihpc

[domain/pihpc]
id_provider = ldap
auth_provider = ldap
access_provider = ldap
# as in production (sssd.conf.j2): locked and expired accounts are refused
ldap_access_order = expire
ldap_account_expire_policy = shadow
ldap_uri = ldap://ldap
ldap_search_base = $BASE_DN
ldap_schema = rfc2307
ldap_id_use_start_tls = true
ldap_tls_reqcert = demand
ldap_tls_cacert = $ETC/ca.crt
cache_credentials = false
entry_cache_timeout = 30
min_id = 20000
EOF
    chmod 600 /etc/sssd/sssd.conf
    rm -f /var/lib/sss/db/* 2>/dev/null || true
    install -d -m 755 /var/lib/sss/pipes /var/lib/sss/pipes/private 2>/dev/null || true
    bg sssd /usr/sbin/sssd -i --logger=stderr
    sleep 2
}

start_exporter() {
    say "prometheus-node-exporter"
    local tf=/var/lib/prometheus/node-exporter
    install -d -m 755 "$tf"
    # The Ansible role installs a timer writing vcgencmd get_throttled here; 0 = healthy.
    printf '# HELP pihpc_throttled vcgencmd get_throttled bitmask\n# TYPE pihpc_throttled gauge\npihpc_throttled 0\n' > "$tf/pihpc.prom"
    bg node-exporter runuser -u prometheus -- /usr/bin/prometheus-node-exporter \
        --web.listen-address=127.0.0.1:9100 --collector.textfile.directory="$tf"
    wait_for node-exporter 15 curl -fs http://127.0.0.1:9100/metrics
}

install_portal() {
    say "Portal files, service user, sudo rule"
    id pihpc_portal >/dev/null 2>&1 || useradd --system --home-dir /var/lib/pihpc_portal --create-home \
        --shell /usr/sbin/nologin --comment "PiHPC portal" pihpc_portal
    install -m 755 -o root -g root "$REPO/tools/pihpc-admin" /usr/local/sbin/pihpc-admin
    install -d -m 755 /usr/local/share/pihpc
    install -m 644 "$REPO/tools/sshproxy.sh" /usr/local/share/pihpc/sshproxy.sh
    rm -rf "$PORTAL_LIB"; install -d -m 755 "$PORTAL_LIB"
    cp -r "$REPO/portal/pihpc_portal" "$PORTAL_LIB/"
    find "$PORTAL_LIB" -name __pycache__ -prune -exec rm -rf {} +
    chmod -R a+rX,go-w "$PORTAL_LIB"
    cat > /etc/sudoers.d/pihpc_portal <<'EOF'
# PiHPC portal: its only privilege is the pihpc-admin helper.
Defaults:pihpc_portal !requiretty
pihpc_portal ALL=(root) NOPASSWD: /usr/local/sbin/pihpc-admin *
EOF
    chmod 440 /etc/sudoers.d/pihpc_portal
    visudo -cf /etc/sudoers.d/pihpc_portal >/dev/null
    [[ -s "$ETC/portal.secret" ]] || { head -c 48 /dev/urandom | base64 > "$ETC/portal.secret"; }
    chown root:pihpc_portal "$ETC/portal.secret"; chmod 640 "$ETC/portal.secret"
    [[ -f "$ETC/ssh/user_ca" ]] || ssh-keygen -q -t ed25519 -N '' -C "pihpc user CA (dev)" -f "$ETC/ssh/user_ca"
    chmod 600 "$ETC/ssh/user_ca"
    [[ -f "$ETC/users.oath" ]] || install -m 600 /dev/null "$ETC/users.oath"
    cat > "$ETC/cluster.json" <<EOF
{
  "cluster_name": "pihpc",
  "domain": "pihpc.internal",
  "nodes": [
    {"name": "login01", "ip": "127.0.0.1", "roles": ["head", "login"]},
    {"name": "nid0001", "ip": "127.0.0.1", "roles": ["compute", "vis"]},
    {"name": "nid0002", "ip": "127.0.0.2", "roles": ["compute"]}
  ],
  "ldap": {"uri": "ldap://ldap", "base_dn": "$BASE_DN", "admin_dn": "$ADMIN_DN",
           "users_ou": "ou=people", "groups_ou": "ou=groups", "ca_cert": "$ETC/ca.crt"},
  "uid_min": 20000, "project_gid_min": 60000, "admin_group": "pihpc_admins",
  "paths": {"homes": "/global/homes", "scratch": "/pscratch/sd", "cfs": "/global/cfs/cdirs",
            "software": "/global/common/software"},
  "node_exporter_port": 9100,
  "oath_file": "$ETC/users.oath",
  "ssh_user_ca_key": "$ETC/ssh/user_ca", "ssh_cert_validity": "+24h",
  "slurm": {"accounting": true}
}
EOF
    chmod 644 "$ETC/cluster.json"
    cat > "$ETC/portal.ini" <<EOF
[portal]
listen = 127.0.0.1
port = $PORTAL_PORT
# Development only: plain HTTP without nginx in front.
cookie_secure = false
trusted_proxies = 0
slurm_interval = 5
metrics_interval = 5
sacct_interval = 15
EOF
    chmod 644 "$ETC/portal.ini"
    touch /var/log/pihpc/audit.log; chmod 640 /var/log/pihpc/audit.log
}

padmin() {  # run pihpc-admin as root, tolerate "already exists"
    local out
    if out="$(/usr/local/sbin/pihpc-admin "$1" --json-args "$2" 2>&1)"; then echo "   pihpc-admin $1: $out"
    else case "$out" in *"already exists"*) echo "   pihpc-admin $1: exists";; *) echo "   pihpc-admin $1 FAILED: $out" >&2;; esac; fi
}

seed() {
    say "Seeding groups, projects and users through pihpc-admin"
    padmin project-add '{"project":"m0001","description":"Intro to HPC (class project)"}'
    padmin project-add '{"project":"m0002","description":"SPH demo development"}'
    padmin user-add "{\"user\":\"pihpcadm\",\"name\":\"PiHPC Admin\",\"password\":\"$DEV_ADMIN_PW\",\"admin\":true,\"project\":\"m0001\"}"
    padmin user-add "{\"user\":\"alice\",\"name\":\"Alice Analyst\",\"email\":\"alice@pihpc.internal\",\"password\":\"$DEV_ALICE_PW\",\"project\":\"m0001\"}"
    padmin user-add "{\"user\":\"bob\",\"name\":\"Bob Builder\",\"password\":\"$DEV_BOB_PW\",\"project\":\"m0001\"}"
    padmin project-member '{"project":"m0002","user":"alice","action":"add"}'
    umask 077
    printf 'pihpcadm %s (admin)\nalice %s\nbob %s\n' "$DEV_ADMIN_PW" "$DEV_ALICE_PW" "$DEV_BOB_PW" > "$ETC/dev-users.txt"
    sss_cache -E 2>/dev/null || true
}

start_portal() {
    say "Portal on http://127.0.0.1:$PORTAL_PORT"
    if pid_alive portal; then kill "$(cat "$RUN/portal.pid")"; sleep 1; fi
    rm -f "$RUN/portal.pid"
    bg portal runuser -u pihpc_portal -- env PYTHONPATH="$PORTAL_LIB" PYTHONDONTWRITEBYTECODE=1 \
        PIHPC_PORTAL_CONFIG="$ETC/portal.ini" $PY -m pihpc_portal
    wait_for portal 20 curl -fs "http://127.0.0.1:$PORTAL_PORT/healthz"
}

cmd_start() {
    need_root
    for c in slapd slurmctld slurmdbd munged mariadbd sssd prometheus-node-exporter; do
        command -v "$c" >/dev/null || [[ -x /usr/sbin/$c ]] || die "$c missing; run: $0 install"
    done
    setup_dirs
    setup_pki
    start_munge
    start_slapd
    start_mariadb
    start_slurm
    start_sssd
    start_exporter
    install_portal
    seed
    start_portal
    say "Dev cluster is up"
    sinfo
    echo "Users: $(tr '\n' ';' < "$ETC/dev-users.txt")"
    echo "Portal: http://127.0.0.1:$PORTAL_PORT   logs: $LOG/"
}

cmd_portal() { need_root; install_portal; start_portal; }

cmd_stop() {
    need_root
    for name in portal node-exporter sssd slurmd slurmctld slurmdbd mariadb slapd munged; do
        if pid_alive "$name"; then
            local pid; pid="$(cat "$RUN/$name.pid")"
            kill "$pid" 2>/dev/null || true
            for _ in $(seq 1 20); do kill -0 "$pid" 2>/dev/null || break; sleep 0.5; done
            kill -9 "$pid" 2>/dev/null || true
            echo "   stopped $name"
        fi
        rm -f "$RUN/$name.pid"
    done
}

cmd_status() {
    for name in munged slapd mariadb slurmdbd slurmctld slurmd sssd node-exporter portal; do
        if pid_alive "$name"; then printf '  %-14s running (pid %s)\n' "$name" "$(cat "$RUN/$name.pid")"
        else printf '  %-14s stopped\n' "$name"; fi
    done
}

cmd_reset() {
    need_root
    cmd_stop
    rm -rf /etc/ldap/slapd.d/* /etc/ldap/slapd.d/.pihpc-dev /var/lib/ldap/* /var/spool/slurmctld/* /var/lib/pihpc/*
    rm -f "$ETC/users.oath" /var/log/pihpc/audit.log "$ETC/dev-users.txt"
    install -d -m 755 "$RUN" "$LOG" /run/mysqld
    chown mysql:mysql /run/mysqld
    if [[ -d /var/lib/mysql/slurm_acct_db ]]; then
        bg mariadb /usr/sbin/mariadbd --user=mysql --datadir=/var/lib/mysql --socket=/run/mysqld/mysqld.sock
        wait_for mariadb 30 mariadb -e "select 1"
        mariadb -e "DROP DATABASE IF EXISTS slurm_acct_db"
        cmd_stop
    fi
    rm -rf /global/homes/* /pscratch/sd/* /global/cfs/cdirs/*
    echo "State wiped. Run: $0 start"
}

case "${1:-}" in
    install) cmd_install ;;
    start) cmd_start ;;
    stop) cmd_stop ;;
    status) cmd_status ;;
    reset) cmd_reset ;;
    portal) cmd_portal ;;
    *) sed -n '2,20p' "$0"; exit 2 ;;
esac
