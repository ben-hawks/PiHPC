"""prometheus-node-exporter scraping and derived node metrics.

We only parse the handful of metric families we display, so the parser keeps
memory small on a 1 GB head node: lines for other families are skipped before
their labels are parsed.
"""

import re
import time
import urllib.request

WANTED = (
    "node_cpu_seconds_total",
    "node_memory_MemTotal_bytes",
    "node_memory_MemAvailable_bytes",
    "node_load1",
    "node_load5",
    "node_hwmon_temp_celsius",
    "node_thermal_zone_temp",
    "node_filesystem_size_bytes",
    "node_filesystem_avail_bytes",
    "node_boot_time_seconds",
    "node_hwmon_in_lcrit_alarm_volts",
    "tinytitan_throttled",
    "node_cpu_scaling_frequency_hertz",
)

_LABEL = re.compile(r'([a-zA-Z_][a-zA-Z0-9_]*)="((?:[^"\\]|\\.)*)"')


def parse_prometheus(text, wanted=WANTED):
    """Parse Prometheus text exposition format.

    Returns {metric_name: [(labels_dict, value), ...]} for wanted families.
    """
    out = {}
    for line in text.splitlines():
        if not line or line[0] == "#":
            continue
        brace = line.find("{")
        space = line.find(" ")
        if brace != -1 and (space == -1 or brace < space):
            name = line[:brace]
            if name not in wanted:
                continue
            close = line.rfind("}")
            labels = {k: v.replace('\\"', '"').replace("\\\\", "\\")
                      for k, v in _LABEL.findall(line[brace + 1:close])}
            rest = line[close + 1:].split()
        else:
            name = line[:space] if space != -1 else line
            if name not in wanted:
                continue
            labels = {}
            rest = line[space + 1:].split()
        if not rest:
            continue
        try:
            value = float(rest[0])
        except ValueError:
            continue
        out.setdefault(name, []).append((labels, value))
    return out


def cpu_totals(samples):
    """Sum node_cpu_seconds_total into (busy, total) over all CPUs."""
    busy = total = 0.0
    ncpu = set()
    for labels, value in samples.get("node_cpu_seconds_total", []):
        total += value
        ncpu.add(labels.get("cpu"))
        if labels.get("mode") not in ("idle", "iowait"):
            busy += value
    return busy, total, len(ncpu)


def cpu_percent(prev, cur):
    """CPU utilisation (0-100) from two (busy, total) counter samples."""
    if not prev or not cur:
        return None
    dbusy = cur[0] - prev[0]
    dtotal = cur[1] - prev[1]
    if dtotal <= 0 or dbusy < 0:
        return None
    return max(0.0, min(100.0, 100.0 * dbusy / dtotal))


def _single(samples, name):
    vals = samples.get(name)
    return vals[0][1] if vals else None


def temperature(samples):
    """Best CPU temperature: prefer SoC/CPU sensors, else the hottest reading."""
    readings = []
    for labels, value in samples.get("node_thermal_zone_temp", []):
        readings.append((labels.get("type", ""), value))
    for labels, value in samples.get("node_hwmon_temp_celsius", []):
        readings.append((labels.get("chip", "") + " " + labels.get("sensor", ""), value))
    readings = [(n, v) for n, v in readings if -40.0 < v < 150.0]
    if not readings:
        return None
    for key in ("cpu", "soc", "coretemp", "k10temp"):
        pref = [v for n, v in readings if key in n.lower()]
        if pref:
            return max(pref)
    return max(v for _, v in readings)


def throttled(samples):
    """Raspberry Pi throttling/under-voltage.

    ``tinytitan_throttled`` is a textfile-collector metric holding the
    ``vcgencmd get_throttled`` bitmask; ``node_hwmon_in_lcrit_alarm_volts`` is
    the kernel's rpi_volt under-voltage alarm. Returns (flag_now, description).
    """
    mask = _single(samples, "tinytitan_throttled")
    notes = []
    now = False
    if mask is not None:
        m = int(mask)
        bits = [(0, "under-voltage"), (1, "freq-capped"), (2, "throttled"), (3, "soft-temp-limit")]
        for bit, label in bits:
            if m & (1 << bit):
                notes.append(label)
                now = True
        if not now and m & 0xF0000:
            notes.append("throttled since boot")
    for labels, value in samples.get("node_hwmon_in_lcrit_alarm_volts", []):
        if value >= 1:
            now = True
            if "under-voltage" not in notes:
                notes.append("under-voltage")
    return now, ", ".join(notes)


def filesystems(samples):
    out = {}
    size = {l.get("mountpoint"): v for l, v in samples.get("node_filesystem_size_bytes", [])}
    for labels, avail in samples.get("node_filesystem_avail_bytes", []):
        mp = labels.get("mountpoint")
        if mp in size and size[mp] > 0:
            out[mp] = {"size": size[mp], "avail": avail, "fstype": labels.get("fstype", "")}
    return out


def mount_for(path, mounts):
    best = None
    for mp in mounts:
        if path == mp or path.startswith(mp.rstrip("/") + "/") or mp == "/":
            if best is None or len(mp) > len(best):
                best = mp
    return best


def summarise(samples, prev_cpu, now=None):
    """Derive the node card metrics from one scrape."""
    cur_cpu = cpu_totals(samples)
    total = _single(samples, "node_memory_MemTotal_bytes")
    avail = _single(samples, "node_memory_MemAvailable_bytes")
    mem_used = (total - avail) if (total is not None and avail is not None) else None
    thr, thr_desc = throttled(samples)
    freqs = [v for _, v in samples.get("node_cpu_scaling_frequency_hertz", [])]
    return cur_cpu, {
        "cpu_pct": cpu_percent(prev_cpu, cur_cpu),
        "ncpu": cur_cpu[2],
        "mem_total": total,
        "mem_used": mem_used,
        "mem_pct": (100.0 * mem_used / total) if (mem_used is not None and total) else None,
        "load1": _single(samples, "node_load1"),
        "load5": _single(samples, "node_load5"),
        "temp_c": temperature(samples),
        "throttled": thr,
        "throttled_desc": thr_desc,
        "boot_time": _single(samples, "node_boot_time_seconds"),
        "freq_mhz": (sum(freqs) / len(freqs) / 1e6) if freqs else None,
        "time": now or time.time(),
    }


def scrape(url, timeout=2.0, max_bytes=4 * 1024 * 1024):
    req = urllib.request.Request(url, headers={"Accept": "text/plain"})
    # No proxies: node exporters are on the private cluster network.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=timeout) as resp:
        data = resp.read(max_bytes)
    return data.decode("utf-8", "replace")
