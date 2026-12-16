"""Slurm data collection and normalisation.

Slurm's JSON output changed shape between the versions we care about:

* 22.05 (Debian bookworm): plain integers, ``job_state`` is a string, node
  ``state`` is a lower-case string with a separate ``state_flags`` list,
  ``features`` are comma-separated strings, sacct ``state.current`` is a string.
* 23.02/23.11 (Ubuntu 24.04): many integers become
  ``{"set": true, "infinite": false, "number": N}``, ``job_state`` and node
  ``state`` become lists (``["IDLE", "DRAIN"]``), features become lists.
* 24.05/24.11 (Debian trixie): like 23.11; ``scontrol --json`` and
  ``sinfo --json`` are both supported, a few more fields are wrapped.

Everything below turns those shapes into plain dicts with stable keys, so the
rest of the portal never looks at raw Slurm output. When ``--json`` is not
supported (or the serializer plugin is missing) we fall back to parseable text
output (``scontrol show ... -o``, ``squeue -o``, ``sacct -P``), which has been
stable for many releases.
"""

import json
import math
import re
import subprocess
import time

INF = math.inf

BASE_NODE_STATES = ("DOWN", "ERROR", "ALLOCATED", "MIXED", "IDLE", "FUTURE", "UNKNOWN")


# ---------------------------------------------------------------------------
# Primitive normalisers
# ---------------------------------------------------------------------------

def num(value, default=None):
    """Return a plain number from any Slurm number representation.

    ``{"set": false}`` -> default; ``{"infinite": true}`` -> math.inf;
    strings that look numeric are converted; "UNLIMITED"/"INFINITE" -> inf.
    """
    if value is None:
        return default
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        # Slurm <= 22.05 emits raw C sentinels: INFINITE / NO_VAL (32 and 64 bit)
        if value in (0xFFFFFFFF, 0xFFFFFFFFFFFFFFFF):
            return INF
        if value in (0xFFFFFFFE, 0xFFFFFFFFFFFFFFFE):
            return default
        return value
    if isinstance(value, float):
        return value
    if isinstance(value, dict):
        if value.get("infinite"):
            return INF
        if value.get("set") is False:
            return default
        if "number" in value:
            return num(value["number"], default)
        return default
    if isinstance(value, str):
        text = value.strip()
        if text.upper() in ("UNLIMITED", "INFINITE"):
            return INF
        if text in ("", "N/A", "None", "(null)"):
            return default
        try:
            return int(text)
        except ValueError:
            try:
                return float(text)
            except ValueError:
                return default
    return default


def finite(value, default=None):
    """Like num() but maps infinity to ``default`` (JSON cannot carry inf)."""
    n = num(value, default)
    if isinstance(n, float) and math.isinf(n):
        return default
    return n


def strlist(value):
    """Return a list of strings from a list, a comma string, or None."""
    if value is None:
        return []
    if isinstance(value, str):
        return [v for v in (s.strip() for s in value.split(",")) if v]
    if isinstance(value, (list, tuple)):
        out = []
        for v in value:
            if isinstance(v, str):
                out.extend(strlist(v))
            elif v is not None:
                out.append(str(v))
        return out
    return [str(value)]


def states(value):
    """Upper-case list of state tokens from str / list / 'A+B' forms."""
    out = []
    for item in strlist(value):
        for tok in re.split(r"[+|]", item):
            tok = tok.strip().upper()
            if tok:
                out.append(tok)
    return out


def first_state(value, default="UNKNOWN"):
    s = states(value)
    return s[0] if s else default


def ts(value):
    """Unix timestamp or None (0 / unset mean 'not yet')."""
    n = finite(value)
    if n is None or n <= 0:
        return None
    return int(n)


def parse_slurm_time(text):
    """Slurm ISO time ('2024-05-01T10:00:00') -> unix ts; 'Unknown' -> None."""
    if not text or text in ("Unknown", "None", "N/A"):
        return None
    try:
        return int(time.mktime(time.strptime(text, "%Y-%m-%dT%H:%M:%S")))
    except ValueError:
        return None


def parse_duration(text):
    """Slurm duration '[D-]HH:MM:SS' / 'MM:SS' -> seconds. UNLIMITED -> None."""
    if text is None:
        return None
    text = str(text).strip()
    if not text or text.upper() in ("UNLIMITED", "INFINITE", "INVALID", "N/A", "PARTITION_LIMIT"):
        return None
    days = 0
    if "-" in text:
        d, text = text.split("-", 1)
        try:
            days = int(d)
        except ValueError:
            return None
    parts = text.split(":")
    try:
        parts = [int(float(p)) for p in parts]
    except ValueError:
        return None
    while len(parts) < 3:
        parts.insert(0, 0)
    h, m, s = parts[-3:]
    return days * 86400 + h * 3600 + m * 60 + s


def fmt_duration(seconds):
    if seconds is None:
        return ""
    seconds = int(seconds)
    days, rem = divmod(seconds, 86400)
    h, rem = divmod(rem, 3600)
    m, s = divmod(rem, 60)
    if days:
        return "%d-%02d:%02d:%02d" % (days, h, m, s)
    return "%d:%02d:%02d" % (h, m, s)


def fmt_minutes(minutes):
    if minutes is None:
        return "UNLIMITED"
    return fmt_duration(int(minutes) * 60)


# ---------------------------------------------------------------------------
# Nodes
# ---------------------------------------------------------------------------

def node_display_state(tokens):
    """Map Slurm state tokens to (sinfo-style label, colour category).

    Categories: idle, mixed, alloc, drain, down, unknown, future.
    """
    toks = set(tokens)
    base = next((s for s in tokens if s in BASE_NODE_STATES), "UNKNOWN")
    suffix = "*" if "NOT_RESPONDING" in toks else ""
    busy = base in ("ALLOCATED", "MIXED") or "COMPLETING" in toks
    if "POWERED_DOWN" in toks or "POWER_DOWN" in toks:
        return "powered_down" + suffix, "down"
    if base == "DOWN":
        if "DRAIN" in toks:
            return "down" + suffix, "down"
        return "down" + suffix, "down"
    if base == "ERROR":
        return "error" + suffix, "down"
    if "DRAIN" in toks:
        return ("draining" if busy else "drained") + suffix, "drain"
    if "FAIL" in toks:
        return "fail" + suffix, "drain"
    if base == "FUTURE":
        return "future", "future"
    if suffix:
        return base.lower()[:5] + suffix, "down"
    if base == "ALLOCATED":
        label = "alloc"
    elif base == "MIXED":
        label = "mixed"
    elif base == "IDLE":
        label = "idle"
    else:
        label = base.lower()
    if "COMPLETING" in toks:
        label = "completing" if base != "MIXED" else "mixed"
    if "RESERVED" in toks or "MAINTENANCE" in toks:
        label += "(resv)"
    cat = {"IDLE": "idle", "MIXED": "mixed", "ALLOCATED": "alloc"}.get(base, "unknown")
    return label, cat


def normalise_node(raw):
    tokens = states(raw.get("state")) + states(raw.get("state_flags"))
    label, cat = node_display_state(tokens)
    cpu_load = finite(raw.get("cpu_load"))
    features = raw.get("active_features", raw.get("features"))
    return {
        "name": raw.get("name") or raw.get("hostname"),
        "state": label,
        "state_cat": cat,
        "state_tokens": tokens,
        "cpus": finite(raw.get("cpus"), 0),
        "alloc_cpus": finite(raw.get("alloc_cpus"), 0) or 0,
        "cpu_load": (cpu_load / 100.0) if cpu_load is not None else None,
        "real_memory": finite(raw.get("real_memory"), 0),
        "alloc_memory": finite(raw.get("alloc_memory"), 0) or 0,
        "free_memory": finite(raw.get("free_mem", raw.get("free_memory"))),
        "partitions": strlist(raw.get("partitions")),
        "features": strlist(features),
        "reason": raw.get("reason") or "",
        "reason_set_by": raw.get("reason_set_by_user") or "",
        "reason_time": ts(raw.get("reason_changed_at")),
        "boot_time": ts(raw.get("boot_time")),
        "arch": raw.get("architecture") or "",
    }


def normalise_nodes_json(doc):
    return [normalise_node(n) for n in doc.get("nodes", [])]


_KV_KEY = re.compile(r"(?:^|\s)([A-Za-z][A-Za-z0-9_:/.]*)=")


def parse_kv_line(line):
    """Parse ``scontrol show ... -o`` one-line Key=Value output.

    Values may contain spaces (Reason=...), so we split on the positions of
    ``Key=`` tokens rather than on whitespace.
    """
    out = {}
    matches = list(_KV_KEY.finditer(line))
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(line)
        out[m.group(1)] = line[m.end():end].strip()
    return out


def normalise_node_kv(kv):
    """Map scontrol -o node fields onto the JSON-ish raw shape, then normalise."""
    load = kv.get("CPULoad")
    reason = kv.get("Reason", "")
    reason_by = ""
    m = re.match(r"^(.*?)\s*\[([^@\]]+)@([^\]]+)\]$", reason)
    if m:
        reason, reason_by = m.group(1), m.group(2)
    raw = {
        "name": kv.get("NodeName"),
        "state": kv.get("State", "UNKNOWN"),
        "cpus": kv.get("CPUTot"),
        "alloc_cpus": kv.get("CPUAlloc"),
        "cpu_load": None,
        "real_memory": kv.get("RealMemory"),
        "alloc_memory": kv.get("AllocMem"),
        "free_mem": kv.get("FreeMem"),
        "partitions": kv.get("Partitions"),
        "active_features": kv.get("ActiveFeatures"),
        "reason": reason,
        "reason_set_by_user": reason_by,
        "boot_time": parse_slurm_time(kv.get("BootTime")),
        "architecture": kv.get("Arch"),
    }
    node = normalise_node(raw)
    try:
        node["cpu_load"] = float(load) if load not in (None, "N/A") else None
    except ValueError:
        node["cpu_load"] = None
    return node


def parse_nodes_text(text):
    return [normalise_node_kv(parse_kv_line(l)) for l in text.splitlines() if l.strip().startswith("NodeName=")]


# ---------------------------------------------------------------------------
# Jobs (squeue)
# ---------------------------------------------------------------------------

def _reason(value):
    return "" if not value or value == "None" else str(value)


def job_display_id(raw):
    jid = finite(raw.get("job_id"))
    arr_job = finite(raw.get("array_job_id"))
    arr_task = finite(raw.get("array_task_id"))
    het_id = finite(raw.get("het_job_id"))
    het_off = finite(raw.get("het_job_offset"))
    if arr_job and arr_task is not None:
        return "%d_%d" % (arr_job, arr_task)
    if arr_job and raw.get("array_task_string"):
        return "%d_[%s]" % (arr_job, raw.get("array_task_string"))
    if het_id and het_off is not None:
        return "%d+%d" % (het_id, het_off)
    return str(jid) if jid is not None else "?"


def normalise_job(raw, now=None):
    now = now or time.time()
    state = first_state(raw.get("job_state"))
    start = ts(raw.get("start_time"))
    limit = num(raw.get("time_limit"))
    limit_min = None if limit is None or (isinstance(limit, float) and math.isinf(limit)) else int(limit)
    elapsed = None
    if state in ("RUNNING", "COMPLETING", "SUSPENDED") and start:
        elapsed = max(0, int(now - start))
    nodes = raw.get("nodes") or ""
    if isinstance(nodes, list):
        nodes = ",".join(nodes)
    cpus = finite(raw.get("cpus"))
    if cpus is None:
        cpus = finite(raw.get("num_cpus"))
    node_count = finite(raw.get("node_count"))
    if node_count is None:
        node_count = finite(raw.get("num_nodes"))
    return {
        "job_id": finite(raw.get("job_id")),
        "id": job_display_id(raw),
        "name": raw.get("name") or "",
        "user": raw.get("user_name") or raw.get("user") or "",
        "account": raw.get("account") or "",
        "partition": raw.get("partition") or "",
        "qos": raw.get("qos") or "",
        "state": state,
        "state_tokens": states(raw.get("job_state")),
        "reason": _reason(raw.get("state_reason")),
        "nodes": nodes if state not in ("PENDING",) else "",
        "node_count": node_count or 0,
        "cpus": cpus or 0,
        "time_limit_min": limit_min,
        "time_limit": fmt_minutes(limit_min),
        "submit_time": ts(raw.get("submit_time")),
        "start_time": start,
        "end_time": ts(raw.get("end_time")),
        "elapsed": elapsed,
        "elapsed_str": fmt_duration(elapsed) if elapsed is not None else "",
        "licenses": raw.get("licenses") or "",
        "het_job_id": finite(raw.get("het_job_id")),
    }


# squeue's default (text) view only lists these; --json also returns finished
# jobs that slurmctld still holds in memory (MinJobAge), so filter them out.
ACTIVE_JOB_STATES = {"PENDING", "RUNNING", "SUSPENDED", "COMPLETING", "CONFIGURING",
                     "REQUEUED", "REQUEUE_HOLD", "REQUEUE_FED", "RESIZING", "STOPPED",
                     "SIGNALING", "STAGE_OUT", "RESV_DEL_HOLD", "SPECIAL_EXIT"}


def normalise_jobs_json(doc, now=None, active_only=True):
    jobs = [normalise_job(j, now) for j in doc.get("jobs", [])]
    if active_only:
        jobs = [j for j in jobs if j["state"] in ACTIVE_JOB_STATES]
    return jobs


SQUEUE_TEXT_FIELDS = ["job_id", "id", "user_name", "account", "partition", "qos",
                      "job_state", "state_reason", "nodes", "node_count", "cpus",
                      "time_limit", "submit_time", "start_time", "name"]
# %A job id, %i display id, ..., %l time limit, %V submit, %S start, %j name (last:
# names may contain the separator).
SQUEUE_TEXT_FORMAT = "%A|%i|%u|%a|%P|%q|%T|%r|%N|%D|%C|%l|%V|%S|%j"


def parse_squeue_text(text, now=None):
    jobs = []
    for line in text.splitlines():
        if not line.strip():
            continue
        parts = line.split("|", len(SQUEUE_TEXT_FIELDS) - 1)
        if len(parts) != len(SQUEUE_TEXT_FIELDS):
            continue
        rec = dict(zip(SQUEUE_TEXT_FIELDS, parts))
        limit_s = parse_duration(rec["time_limit"])
        raw = {
            "job_id": rec["job_id"],
            "name": rec["name"],
            "user_name": rec["user_name"],
            "account": rec["account"],
            "partition": rec["partition"],
            "qos": rec["qos"],
            "job_state": rec["job_state"],
            "state_reason": "" if rec["state_reason"] == "None" else rec["state_reason"],
            "nodes": rec["nodes"],
            "node_count": rec["node_count"],
            "cpus": rec["cpus"],
            "time_limit": {"infinite": True} if limit_s is None else limit_s // 60,
            "submit_time": parse_slurm_time(rec["submit_time"]),
            "start_time": parse_slurm_time(rec["start_time"]),
        }
        job = normalise_job(raw, now)
        job["id"] = rec["id"]
        jobs.append(job)
    return jobs


# ---------------------------------------------------------------------------
# Job history (sacct)
# ---------------------------------------------------------------------------

def normalise_exit_code(value):
    """sacct exit_code -> 'rc:signal' string like sacct's ExitCode column."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        rc = finite(value.get("return_code"), 0) or 0
        sig = value.get("signal") or {}
        signo = finite(sig.get("id") if isinstance(sig, dict) else sig, 0) or 0
        return "%d:%d" % (rc, signo)
    return str(value)


def normalise_sacct_job(raw):
    st = raw.get("state") or {}
    if isinstance(st, dict):
        state = first_state(st.get("current"))
        reason = _reason(st.get("reason"))
    else:
        state = first_state(st)
        reason = ""
    t = raw.get("time") or {}
    limit = num(t.get("limit"))
    limit_min = None if limit is None or (isinstance(limit, float) and math.isinf(limit)) else int(limit)
    elapsed = finite(t.get("elapsed"))
    req = raw.get("required") or {}
    cpus = finite(req.get("CPUs"))
    if cpus is None:
        cpus = finite(req.get("cpus"))
    alloc_nodes = raw.get("allocation_nodes")
    jid = finite(raw.get("job_id"))
    disp = str(jid)
    arr = raw.get("array") or {}
    arr_task = finite(arr.get("task_id"))
    arr_job = finite(arr.get("job_id"))
    if arr_job and arr_task is not None:
        disp = "%d_%d" % (arr_job, arr_task)
    het = raw.get("het") or {}
    het_id = finite(het.get("job_id"))
    het_off = finite(het.get("job_offset"))
    if het_id and het_off is not None:
        disp = "%d+%d" % (het_id, het_off)
    return {
        "job_id": jid,
        "id": disp,
        "name": raw.get("name") or "",
        "user": raw.get("user") or "",
        "account": raw.get("account") or "",
        "partition": raw.get("partition") or "",
        "qos": raw.get("qos") or "",
        "state": state,
        "reason": reason,
        "nodes": raw.get("nodes") or "",
        "node_count": finite(alloc_nodes, 0) or 0,
        "cpus": cpus or 0,
        "time_limit": fmt_minutes(limit_min),
        "submit_time": ts(t.get("submission")),
        "start_time": ts(t.get("start")),
        "end_time": ts(t.get("end")),
        "elapsed": elapsed,
        "elapsed_str": fmt_duration(elapsed) if elapsed is not None else "",
        "exit_code": normalise_exit_code(raw.get("exit_code")),
    }


def normalise_sacct_json(doc):
    return [normalise_sacct_job(j) for j in doc.get("jobs", [])]


SACCT_FIELDS = ["JobIDRaw", "JobID", "JobName", "User", "Account", "Partition", "QOS",
                "State", "Elapsed", "Submit", "Start", "End", "ExitCode", "NNodes",
                "AllocCPUS", "NodeList", "Timelimit"]


def parse_sacct_text(text):
    out = []
    for line in text.splitlines():
        parts = line.split("|")
        if len(parts) < len(SACCT_FIELDS):
            continue
        rec = dict(zip(SACCT_FIELDS, parts))
        limit_s = parse_duration(rec["Timelimit"])
        elapsed = parse_duration(rec["Elapsed"])
        out.append({
            "job_id": num(rec["JobIDRaw"]),
            "id": rec["JobID"],
            "name": rec["JobName"],
            "user": rec["User"],
            "account": rec["Account"],
            "partition": rec["Partition"],
            "qos": rec["QOS"],
            "state": first_state(rec["State"].split(" ")[0]),
            "reason": "",
            "nodes": rec["NodeList"],
            "node_count": num(rec["NNodes"], 0),
            "cpus": num(rec["AllocCPUS"], 0),
            "time_limit": fmt_minutes(None if limit_s is None else limit_s // 60),
            "submit_time": parse_slurm_time(rec["Submit"]),
            "start_time": parse_slurm_time(rec["Start"]),
            "end_time": parse_slurm_time(rec["End"]),
            "elapsed": elapsed,
            "elapsed_str": fmt_duration(elapsed) if elapsed is not None else "",
            "exit_code": rec["ExitCode"],
        })
    return out


# ---------------------------------------------------------------------------
# Partitions and QOS (stable text formats on every version)
# ---------------------------------------------------------------------------

def parse_partitions_text(text):
    parts = []
    for line in text.splitlines():
        if not line.startswith("PartitionName="):
            continue
        kv = parse_kv_line(line)
        max_time = kv.get("MaxTime", "UNLIMITED")
        parts.append({
            "name": kv.get("PartitionName"),
            "state": kv.get("State", ""),
            "default": kv.get("Default", "NO") == "YES",
            "nodes": kv.get("Nodes", ""),
            "total_nodes": num(kv.get("TotalNodes"), 0),
            "total_cpus": num(kv.get("TotalCPUs"), 0),
            "max_time": max_time,
            "default_time": kv.get("DefaultTime", ""),
            "max_nodes": kv.get("MaxNodes", "UNLIMITED"),
            "qos": kv.get("QoS", "N/A"),
            "allow_qos": kv.get("AllowQos", "ALL"),
            "oversubscribe": kv.get("OverSubscribe", ""),
            "exclusive": kv.get("OverSubscribe", "") == "EXCLUSIVE",
        })
    return parts


QOS_FIELDS = ["Name", "Priority", "MaxWall", "MaxTRESPerJob", "MaxJobsPerUser",
              "MaxSubmitJobsPerUser", "MaxTRESPerUser", "Flags", "Description"]


def parse_qos_text(text):
    out = []
    for line in text.splitlines():
        parts = line.split("|")
        if len(parts) < len(QOS_FIELDS):
            continue
        rec = dict(zip(QOS_FIELDS, parts))
        out.append({
            "name": rec["Name"],
            "priority": num(rec["Priority"], 0),
            "max_wall": rec["MaxWall"] or "",
            "max_tres_per_job": rec["MaxTRESPerJob"] or "",
            "max_jobs_per_user": rec["MaxJobsPerUser"] or "",
            "max_submit_per_user": rec["MaxSubmitJobsPerUser"] or "",
            "max_tres_per_user": rec["MaxTRESPerUser"] or "",
            "flags": rec["Flags"] or "",
            "description": rec["Description"] or "",
        })
    return out


def parse_licenses_text(text):
    out = []
    for line in text.splitlines():
        if "LicenseName=" not in line:
            continue
        kv = parse_kv_line(line)
        out.append({"name": kv.get("LicenseName"), "total": num(kv.get("Total"), 0),
                    "used": num(kv.get("Used"), 0), "free": num(kv.get("Free"), 0)})
    return out


# ---------------------------------------------------------------------------
# Command runner with JSON capability detection
# ---------------------------------------------------------------------------

class SlurmError(RuntimeError):
    pass


def run(cmd, timeout=20):
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           universal_newlines=True, timeout=timeout)
    except FileNotFoundError:
        raise SlurmError("%s: command not found" % cmd[0])
    except subprocess.TimeoutExpired:
        raise SlurmError("%s: timed out" % cmd[0])
    if p.returncode != 0:
        raise SlurmError((p.stderr or p.stdout or "%s failed" % cmd[0]).strip().splitlines()[-1])
    return p.stdout


class SlurmClient:
    """Runs Slurm commands; remembers per-command whether --json works."""

    def __init__(self, json_mode="auto", sacct_hours=24):
        self.json_mode = json_mode
        self.sacct_hours = sacct_hours
        self._json_ok = {}

    def _try_json(self, key, cmd):
        if self.json_mode == "no" or self._json_ok.get(key) is False:
            return None
        try:
            out = run(cmd)
            doc = json.loads(out)
            self._json_ok[key] = True
            return doc
        except (SlurmError, ValueError):
            if self.json_mode == "yes":
                raise
            # Only give up on JSON permanently if it never worked; a transient
            # controller outage should not switch us to text mode forever.
            if key not in self._json_ok:
                self._json_ok[key] = False
            return None

    def nodes(self):
        doc = self._try_json("nodes", ["scontrol", "show", "nodes", "--json"])
        if doc is None and self._json_ok.get("nodes") is False:
            doc2 = self._try_json("nodes2", ["scontrol", "--json", "show", "nodes"])
            if doc2 is not None:
                return normalise_nodes_json(doc2)
        if doc is not None:
            return normalise_nodes_json(doc)
        return parse_nodes_text(run(["scontrol", "show", "nodes", "-o"]))

    def jobs(self, user=None):
        cmd = ["squeue", "--json"]
        if user:
            cmd = ["squeue", "--json", "-u", user]
        doc = self._try_json("squeue", cmd)
        if doc is not None:
            jobs = normalise_jobs_json(doc)
            if user:
                jobs = [j for j in jobs if j["user"] == user]
            return jobs
        cmd = ["squeue", "-h", "-a", "-o", SQUEUE_TEXT_FORMAT]
        if user:
            cmd += ["-u", user]
        return parse_squeue_text(run(cmd))

    def history(self, hours=None, user=None, limit=200):
        hours = hours or self.sacct_hours
        start = "now-%dhours" % hours
        base = ["sacct", "-X", "-S", start, "-E", "now",
                "--state=CD,F,TO,CA,NF,OOM,PR,BF,DL"]
        base += ["-u", user] if user else ["-a"]
        doc = self._try_json("sacct", base + ["--json"])
        if doc is not None:
            jobs = normalise_sacct_json(doc)
        else:
            jobs = parse_sacct_text(run(base + ["-n", "-P", "--format=" + ",".join(SACCT_FIELDS)]))
        jobs = [j for j in jobs if j["state"] not in ("RUNNING", "PENDING")]
        jobs.sort(key=lambda j: j.get("end_time") or 0, reverse=True)
        return jobs[:limit]

    def partitions(self):
        return parse_partitions_text(run(["scontrol", "show", "partition", "-o"]))

    def qos(self):
        return parse_qos_text(run(["sacctmgr", "-nP", "show", "qos",
                                   "format=" + ",".join(QOS_FIELDS)]))

    def licenses(self):
        try:
            return parse_licenses_text(run(["scontrol", "show", "licenses", "-o"]))
        except SlurmError:
            return []

    # Per-user account info (called on demand, cached by the caller) --------
    def user_assocs(self, user):
        out = run(["sacctmgr", "-nP", "show", "assoc", "where", "user=" + user,
                   "format=Account,QOS,DefaultQOS,GrpTRESMins,MaxJobs"])
        rows = []
        for line in out.splitlines():
            p = line.split("|")
            if len(p) >= 3 and p[0]:
                rows.append({"account": p[0], "qos": p[1], "default_qos": p[2]})
        return rows

    def user_default_account(self, user):
        out = run(["sacctmgr", "-nP", "show", "user", user, "format=DefaultAccount"])
        return out.strip().splitlines()[0] if out.strip() else ""

    def user_usage(self, user, days=30):
        out = run(["sacct", "-X", "-n", "-P", "-u", user, "-S", "now-%ddays" % days,
                   "-E", "now", "--format=Account,CPUTimeRAW,State"])
        usage = {}
        for line in out.splitlines():
            p = line.split("|")
            if len(p) < 2:
                continue
            acct = usage.setdefault(p[0] or "-", {"account": p[0] or "-", "jobs": 0, "cpu_hours": 0.0})
            acct["jobs"] += 1
            acct["cpu_hours"] += (num(p[1], 0) or 0) / 3600.0
        return sorted(usage.values(), key=lambda a: a["account"])

    def user_fairshare(self, user):
        out = run(["sshare", "-nP", "-U", "-u", user,
                   "--format=Account,User,RawShares,NormShares,RawUsage,EffectvUsage,FairShare"])
        rows = []
        for line in out.splitlines():
            p = line.split("|")
            if len(p) >= 7 and p[1].strip():
                rows.append({"account": p[0].strip(), "raw_shares": p[2], "norm_shares": p[3],
                             "raw_usage": p[4], "effective_usage": p[5], "fairshare": p[6]})
        return rows
