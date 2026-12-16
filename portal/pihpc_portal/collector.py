"""Background collector: polls Slurm and node exporters, serves from cache.

A single daemon thread refreshes everything on fixed intervals, so page
requests never shell out to Slurm (important on a Pi 3B+ head node). Node
scrapes run in a small thread pool so one dead node cannot stall the cycle.
"""

import collections
import json
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from . import metrics as m
from .slurm import SlurmClient, SlurmError

log = logging.getLogger("pihpc_portal.collector")


class Collector:
    def __init__(self, config):
        self.cfg = config
        self.slurm = SlurmClient(config.get("slurm_json"), config.getint("sacct_hours"))
        self.slurm_interval = max(2, config.getint("slurm_interval"))
        self.metrics_interval = max(2, config.getint("metrics_interval"))
        self.sacct_interval = max(10, config.getint("sacct_interval"))
        hist_len = int(config.getint("history_minutes") * 60 / self.metrics_interval) + 1
        self.history = collections.defaultdict(lambda: collections.deque(maxlen=hist_len))
        self.lock = threading.Lock()
        self._prev_cpu = {}
        self._stop = threading.Event()
        self._thread = None
        self._pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="scrape")
        self.state = {
            "nodes": [], "jobs": [], "history": [], "partitions": [], "qos": [],
            "licenses": [], "metrics": {}, "filesystems": [],
            "errors": {}, "updated": {}, "generated": 0,
        }
        self._public_json = None
        self._public_json_full = None

    # ------------------------------------------------------------------
    def start(self):
        if self._thread:
            return
        self._thread = threading.Thread(target=self._run, name="collector", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()

    def _run(self):
        next_slurm = next_metrics = next_sacct = next_static = 0.0
        while not self._stop.is_set():
            now = time.time()
            if now >= next_metrics:
                self._safe("metrics", self.refresh_metrics)
                next_metrics = now + self.metrics_interval
            if now >= next_slurm:
                self._safe("slurm", self.refresh_slurm)
                next_slurm = now + self.slurm_interval
            if now >= next_sacct:
                if self.cfg.accounting:
                    self._safe("sacct", self.refresh_history)
                next_sacct = now + self.sacct_interval
            if now >= next_static:
                self._safe("partitions", self.refresh_static)
                next_static = now + 60
            self._publish()
            wake = min(next_slurm, next_metrics, next_sacct, next_static)
            self._stop.wait(max(0.5, wake - time.time()))

    def _safe(self, key, fn):
        try:
            fn()
            with self.lock:
                self.state["errors"].pop(key, None)
                self.state["updated"][key] = int(time.time())
        except Exception as exc:  # keep the thread alive no matter what
            msg = str(exc) or exc.__class__.__name__
            if self.state["errors"].get(key) != msg:
                log.warning("%s refresh failed: %s", key, msg)
            with self.lock:
                self.state["errors"][key] = msg

    # ------------------------------------------------------------------
    def refresh_slurm(self):
        nodes = self.slurm.nodes()
        jobs = self.slurm.jobs()
        with self.lock:
            self.state["nodes"] = nodes
            self.state["jobs"] = jobs

    def refresh_history(self):
        hist = self.slurm.history(limit=100)
        with self.lock:
            self.state["history"] = hist

    def refresh_static(self):
        parts = self.slurm.partitions()
        try:
            qos = self.slurm.qos() if self.cfg.accounting else []
        except SlurmError as exc:
            qos = []
            with self.lock:
                self.state["errors"]["qos"] = str(exc)
        lic = self.slurm.licenses()
        with self.lock:
            self.state["partitions"] = parts
            self.state["qos"] = qos
            self.state["licenses"] = lic

    def _scrape_one(self, node):
        port = self.cfg.cluster.get("node_exporter_port", 9100)
        host = node.get("ip") or node.get("name")
        url = "http://%s:%s/metrics" % (host, port)
        text = m.scrape(url, timeout=self.cfg.getfloat("scrape_timeout"))
        return m.parse_prometheus(text)

    def refresh_metrics(self):
        nodes = self.cfg.nodes
        futures = {n["name"]: self._pool.submit(self._scrape_one, n) for n in nodes}
        result = {}
        fs = []
        now = time.time()
        head = next((n["name"] for n in nodes if "head" in n.get("roles", [])), None)
        for name, fut in futures.items():
            try:
                samples = fut.result(timeout=self.cfg.getfloat("scrape_timeout") + 3)
            except Exception as exc:
                result[name] = {"up": False, "error": str(exc)[:120]}
                self._prev_cpu.pop(name, None)
                continue
            cur_cpu, summary = m.summarise(samples, self._prev_cpu.get(name), now)
            self._prev_cpu[name] = cur_cpu
            summary["up"] = True
            result[name] = summary
            self.history[name].append((int(now), summary["cpu_pct"], summary["mem_pct"], summary["temp_c"]))
            if name == head:
                mounts = m.filesystems(samples)
                for label, path in sorted(self.cfg.cluster.get("paths", {}).items()):
                    mp = m.mount_for(path, mounts)
                    if mp:
                        info = mounts[mp]
                        fs.append({"name": label, "path": path, "mountpoint": mp,
                                   "size": info["size"], "used": info["size"] - info["avail"],
                                   "pct": 100.0 * (info["size"] - info["avail"]) / info["size"]})
        with self.lock:
            self.state["metrics"] = result
            self.state["filesystems"] = fs

    # ------------------------------------------------------------------
    def snapshot(self):
        with self.lock:
            return dict(self.state)

    def merged_nodes(self, st=None):
        """Union of Slurm nodes and cluster.json nodes, with metrics attached."""
        st = st or self.snapshot()
        by_name = {}
        roles = {n["name"]: n.get("roles", []) for n in self.cfg.nodes}
        running = collections.Counter()
        for job in st["jobs"]:
            if job["state"] == "RUNNING" and job["nodes"]:
                for nm in expand_hostlist(job["nodes"]):
                    running[nm] += 1
        for node in st["nodes"]:
            d = dict(node)
            d["slurm"] = True
            by_name[d["name"]] = d
        for cn in self.cfg.nodes:
            if cn["name"] not in by_name:
                by_name[cn["name"]] = {"name": cn["name"], "slurm": False, "state": "service",
                                       "state_cat": "service", "partitions": [], "cpus": None,
                                       "alloc_cpus": 0, "reason": ""}
        out = []
        for name, d in by_name.items():
            d["roles"] = roles.get(name, ["compute"] if d.get("slurm") else [])
            d["running_jobs"] = running.get(name, 0)
            d["metrics"] = st["metrics"].get(name)
            hist = self.history.get(name)
            d["spark"] = [round(h[1], 1) if h[1] is not None else None for h in hist] if hist else []
            out.append(d)
        out.sort(key=lambda d: (0 if "head" in d["roles"] or "login" in d["roles"] else 1, d["name"]))
        return out

    def summary(self, st, nodes):
        slurm_nodes = [n for n in nodes if n.get("slurm")]
        cats = collections.Counter(n["state_cat"] for n in slurm_nodes)
        jobs = st["jobs"]
        return {
            "cluster": self.cfg.cluster.get("cluster_name"),
            "nodes_total": len(slurm_nodes),
            "nodes_idle": cats["idle"],
            "nodes_alloc": cats["alloc"] + cats["mixed"],
            "nodes_drain": cats["drain"],
            "nodes_down": cats["down"] + cats["unknown"],
            "cpus_total": sum(n.get("cpus") or 0 for n in slurm_nodes),
            "cpus_alloc": sum(n.get("alloc_cpus") or 0 for n in slurm_nodes),
            "jobs_running": sum(1 for j in jobs if j["state"] == "RUNNING"),
            "jobs_pending": sum(1 for j in jobs if j["state"] == "PENDING"),
            "jobs_other": sum(1 for j in jobs if j["state"] not in ("RUNNING", "PENDING")),
            "users_active": len({j["user"] for j in jobs if j["state"] == "RUNNING"}),
        }

    def _publish(self):
        st = self.snapshot()
        nodes = self.merged_nodes(st)
        doc = {
            "generated": int(time.time()),
            "summary": self.summary(st, nodes),
            "nodes": nodes,
            "jobs": st["jobs"],
            "history": st["history"][:50],
            "partitions": st["partitions"],
            "qos": st["qos"],
            "licenses": st["licenses"],
            "filesystems": st["filesystems"],
            "errors": st["errors"],
            "updated": st["updated"],
            "interval": self.slurm_interval,
        }
        full = json.dumps(doc, separators=(",", ":")).encode()
        if self.cfg.getbool("public_show_job_details"):
            public = full
        else:
            pub = dict(doc)
            pub["jobs"] = [anonymise(j) for j in doc["jobs"]]
            pub["history"] = [anonymise(j) for j in doc["history"]]
            pub["anonymised"] = True
            public = json.dumps(pub, separators=(",", ":")).encode()
        with self.lock:
            self._public_json = public
            self._public_json_full = full

    def status_json(self, authenticated):
        if self._public_json is None:
            self._publish()
        return self._public_json_full if authenticated else self._public_json

    def wait_ready(self, timeout=15):
        """Block until the first Slurm refresh finished (used by tests/dev)."""
        end = time.time() + timeout
        while time.time() < end:
            if self.state["updated"].get("slurm") or self.state["errors"].get("slurm"):
                return True
            time.sleep(0.2)
        return False


def anonymise(job):
    j = dict(job)
    j["user"] = ""
    j["name"] = ""
    j["account"] = ""
    return j


def expand_hostlist(expr):
    """Expand a Slurm hostlist like 'nid[0001-0003,0005],login01'."""
    out = []
    i = 0
    parts = []
    depth = 0
    cur = ""
    for ch in expr:
        if ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    if cur:
        parts.append(cur)
    for part in parts:
        if "[" not in part:
            out.append(part)
            continue
        prefix, rest = part.split("[", 1)
        ranges, suffix = rest.split("]", 1)
        for r in ranges.split(","):
            if "-" in r:
                a, b = r.split("-", 1)
                width = len(a)
                for k in range(int(a), int(b) + 1):
                    out.append("%s%0*d%s" % (prefix, width, k, suffix))
            else:
                out.append(prefix + r + suffix)
        i += 1
    return out
