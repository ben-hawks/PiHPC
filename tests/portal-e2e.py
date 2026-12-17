"""End-to-end check of the PiHPC portal against the running dev cluster.

    sudo tests/dev-cluster.sh reset && sudo tests/dev-cluster.sh start
    sudo python3 tests/portal-e2e.py

Needs root (it submits jobs as the dev users with su) and a freshly reset
cluster: it enrolls alice and pihpcadm in MFA, so a second run without a
reset fails at enrollment. Exits non-zero if any check fails.
"""
import base64, datetime, hashlib, hmac, html, os, re, struct, subprocess, sys, tempfile, time
import requests

B = "http://127.0.0.1:8099"
PW = {"alice": "Wonderland-Pi-2026", "bob": "Hammer-Time-2026", "pihpcadm": "Admin-PiHPC-2026"}
failures = []
last_step = {}


def check(cond, what):
    print(("PASS " if cond else "FAIL ") + what)
    if not cond:
        failures.append(what)


def totp(secret, step=None):
    key = base64.b32decode(secret + "=" * (-len(secret) % 8))
    step = int(time.time() // 30) if step is None else step
    d = hmac.new(key, struct.pack(">Q", step), hashlib.sha1).digest()
    o = d[-1] & 15
    return "%06d" % ((struct.unpack(">I", d[o:o + 4])[0] & 0x7FFFFFFF) % 1000000)


def fresh_code(user, secret):
    """A code from a time step this user has not used yet (replay protection)."""
    while int(time.time() // 30) <= last_step.get(user, -1):
        time.sleep(1)
    step = int(time.time() // 30)
    last_step[user] = step
    return totp(secret, step)


def csrf(s, path="/account"):
    m = re.search(r'name="csrf_token" value="([^"]+)"', s.get(B + path).text)
    return m.group(1)


def flashes(text):
    return [html.unescape(re.sub("<[^>]+>", "", f)).strip()
            for f in re.findall(r'class="flash[^"]*"[^>]*>(.*?)</', text, re.S)]


def login(user, secret=None):
    s = requests.Session()
    tok = csrf(s, "/login")
    r = s.post(B + "/login", data={"username": user, "password": PW[user], "csrf_token": tok})
    if secret:
        check(r.url.endswith("/login/otp"), "%s: password accepted, OTP requested" % user)
        r = s.post(B + "/login/otp", data={"otp": fresh_code(user, secret), "csrf_token": csrf(s, "/login/otp")})
    check(r.url.rstrip("/").endswith("/account") and r.status_code == 200, "%s: logged in" % user)
    return s


def enroll(s, user):
    r = s.post(B + "/account/mfa/begin", data={"csrf_token": csrf(s)})
    secret = re.search(r'secret=([A-Z2-7]+)', html.unescape(r.text)).group(1)
    r = s.post(B + "/account/mfa/confirm", data={"code": fresh_code(user, secret), "csrf_token": csrf(s)})
    check(any("MFA enrolled" in f for f in flashes(r.text)), "%s: MFA enrolled" % user)
    return secret


def logout(s):
    s.post(B + "/logout", data={"csrf_token": csrf(s, "/")})


def sh(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True).stdout.strip()


# --- anonymous
r = requests.get(B + "/")
check(r.status_code == 200 and 'id="nodes"' in r.text, "status page served")
st = requests.get(B + "/api/status").json()
check(any(n.get("name") == "nid0001" for n in st.get("nodes", [])), "/api/status JSON has nodes")
check(requests.get(B + "/healthz").status_code == 200, "/healthz")
r = requests.get(B + "/admin", allow_redirects=False)
check(r.status_code in (302, 303) and "/login" in r.headers.get("Location", ""), "/admin redirects anonymous to login")
s = requests.Session()
r = s.post(B + "/login", data={"username": "alice", "password": "wrong", "csrf_token": csrf(s, "/login")})
check(r.status_code == 401, "wrong password rejected (401)")
r = s.post(B + "/login", data={"username": "alice", "password": PW["alice"]})
check(r.status_code in (400, 403), "POST without CSRF token rejected")

# --- alice: account, jobs, MFA, sshproxy
a = login("alice")
check(any(c.name == "pihpc_portal_session" for c in a.cookies), "session cookie is pihpc_portal_session")
check(a.get(B + "/admin").status_code == 403, "alice gets 403 on /admin")
jid = sh("su - alice -c 'sbatch --parsable -C cpu -t 5 --wrap \"sleep 300\"'")
time.sleep(2)
a.get(B + "/")
time.sleep(1)
r = a.post(B + "/account/job", data={"job_id": jid, "action": "cancel", "csrf_token": csrf(a)})
time.sleep(2)
check(sh("squeue -h -j %s -o %%T" % jid) in ("", "CANCELLED", "COMPLETING"), "alice cancels own job %s from portal" % jid)
bjid = sh("su - bob -c 'sbatch --parsable -C cpu -t 5 --wrap \"sleep 300\"'")
r = a.post(B + "/account/job", data={"job_id": bjid, "action": "cancel", "csrf_token": csrf(a)})
time.sleep(1)
check(sh("squeue -h -j %s -o %%T" % bjid) in ("PENDING", "RUNNING"), "alice cannot cancel bob's job %s" % bjid)
asecret = enroll(a, "alice")
logout(a)
a = login("alice", asecret)
r = a.post(B + "/account/sshproxy", data={"password": PW["alice"], "otp": fresh_code("alice", asecret),
                                          "csrf_token": csrf(a, "/account/sshproxy")})
cert = re.search(r"(ssh-ed25519-cert-v01@openssh.com [A-Za-z0-9+/=]+)", html.unescape(r.text))
check(r.status_code == 200 and cert is not None, "sshproxy issues an SSH certificate")
if cert:
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "alice-cert.pub")
        with open(path, "w") as fh:
            fh.write(cert.group(1) + "\n")
        info = sh("ssh-keygen -L -f " + path)
        check("alice" in info and "Valid:" in info, "certificate principal is alice")

# --- admin
d = login("pihpcadm")
r = d.get(B + "/admin")
check(r.url.endswith("/account") or "#mfa" in r.url or "requires multi-factor" in r.text,
      "admin without MFA session is sent to enroll")
dsecret = enroll(d, "pihpcadm")
logout(d)
d = login("pihpcadm", dsecret)
check(d.get(B + "/admin").status_code == 200, "admin dashboard with MFA session")
r = d.post(B + "/admin/users", data={"username": "carol", "name": "Carol Coder", "password": "Purple-Otter-Bench-61",
                                     "project": "m0002", "csrf_token": csrf(d, "/admin/users")})
check(r.url.endswith("/admin/users/carol"), "admin creates carol: " + " | ".join(flashes(r.text)))
check(sh("id -nG carol") .split().__contains__("m0002"), "carol exists via SSSD and is in m0002")
check("m0002" in sh("sacctmgr -nP show assoc user=carol format=account"), "carol has a Slurm association")
PW["carol"] = "Purple-Otter-Bench-61"
d.post(B + "/admin/users/carol/lock", data={"csrf_token": csrf(d, "/admin/users/carol")})
s = requests.Session()
r = s.post(B + "/login", data={"username": "carol", "password": PW["carol"], "csrf_token": csrf(s, "/login")})
check(r.status_code == 401, "locked carol cannot log in")
d.post(B + "/admin/users/carol/unlock", data={"csrf_token": csrf(d, "/admin/users/carol")})
login("carol")
r = d.post(B + "/admin/jobs", data={"job_id": bjid, "action": "hold", "csrf_token": csrf(d, "/admin/jobs")})
time.sleep(1)
check("held" in sh("squeue -h -j %s -o %%r" % bjid).lower() or sh("squeue -h -j %s -o %%T" % bjid) == "PENDING",
      "admin holds bob's job: " + " | ".join(flashes(r.text)))
d.post(B + "/admin/jobs", data={"job_id": bjid, "action": "cancel", "csrf_token": csrf(d, "/admin/jobs")})
r = d.post(B + "/admin/nodes", data={"node": "nid0001", "action": "drain", "reason": "e2e test",
                                     "csrf_token": csrf(d, "/admin/nodes")})
time.sleep(1)
check("drain" in sh("sinfo -h -n nid0001 -o %T | head -1"), "admin drains nid0001")
d.post(B + "/admin/nodes", data={"node": "nid0001", "action": "resume", "csrf_token": csrf(d, "/admin/nodes")})
time.sleep(1)
check("drain" not in sh("sinfo -h -n nid0001 -o %T | head -1"), "admin resumes nid0001")
r = d.get(B + "/admin/audit")
check(r.status_code == 200 and "carol" in r.text, "audit log shows the carol actions")
r = d.post(B + "/admin/users/carol/delete", data={"confirm": "carol", "csrf_token": csrf(d, "/admin/users/carol")})
time.sleep(1)
check(sh("getent passwd carol") == "", "admin deletes carol: " + " | ".join(flashes(r.text)))

# --- event accounts, must-change and expiry
soon = (datetime.date.today() + datetime.timedelta(days=2)).isoformat()
r = d.post(B + "/admin/events", data={"action": "create", "prefix": "ws", "count": "3", "project": "m0002",
                                      "expires": soon, "must_change": "1", "csrf_token": csrf(d, "/admin/events")})
slips = re.findall(r'<dt>Username</dt><dd class="mono">([^<]+)</dd>\s*<dt>Password</dt><dd class="mono">([^<]+)</dd>', r.text)
check(len(slips) == 3, "admin creates 3 event accounts and gets 3 slips: " + " | ".join(flashes(r.text)))
check("m0002" in sh("sacctmgr -nP show assoc user=ws01 format=account"), "ws01 has a Slurm association")
check(soon in d.get(B + "/admin/events").text, "event page lists the end date")
for u, p in slips:
    PW[u] = html.unescape(p)
w = login("ws01")
r = w.get(B + "/account")
check("Set a new password" in r.text, "ws01 sees the must-change banner")
r = w.get(B + "/account/sshproxy", allow_redirects=False)
check(r.status_code in (302, 303) and "/account" in r.headers.get("Location", ""),
      "ws01 cannot open sshproxy before changing the password")
r = requests.post(B + "/api/sshproxy", data="ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIK0wmN/Cr3JXqmLW7u+g9pTh+wBdK8sWkLcWdqDd2bbR x",
                  auth=("ws01", PW["ws01"] + "123456"))  # password + OTP
check(r.status_code == 401 and "new password" in r.text, "sshproxy API refuses a must-change account: " + r.text.strip())
r = w.post(B + "/account/password", data={"old_password": PW["ws01"], "new_password": "Teal-Kayak-Morning-44",
                                          "confirm_password": "Teal-Kayak-Morning-44", "csrf_token": csrf(w)})
check(any("Password changed" in f for f in flashes(r.text)) and "Set a new password" not in r.text,
      "ws01 changes the password; banner gone")
check(w.get(B + "/account/sshproxy").status_code == 200, "ws01 can open sshproxy afterwards")
past = (datetime.date.today() - datetime.timedelta(days=20)).isoformat()
r = d.post(B + "/admin/users/ws02/expires", data={"expires": past, "csrf_token": csrf(d, "/admin/users/ws02")})
check(past in d.get(B + "/admin/users/ws02").text, "admin moves ws02's last day into the past")
s = requests.Session()
r = s.post(B + "/login", data={"username": "ws02", "password": PW["ws02"], "csrf_token": csrf(s, "/login")})
check(r.status_code == 403, "expired ws02 cannot log in to the portal")
sh("sss_cache -E")
check("expired" in sh("su -s /bin/sh ws02 -c true 2>&1"), "sssd refuses expired ws02 (as on the login nodes)")
r = d.post(B + "/admin/events", data={"action": "purge", "grace_days": "7", "csrf_token": csrf(d, "/admin/events")})
time.sleep(1)
check(sh("getent passwd ws02") == "" and not os.path.exists("/global/homes/w/ws02"),
      "purge deletes ws02 and its home: " + " | ".join(flashes(r.text)))
check(sh("getent passwd ws03") != "", "purge keeps ws03, which has not ended")

print("\n%d failure(s)" % len(failures))
sys.exit(1 if failures else 0)
