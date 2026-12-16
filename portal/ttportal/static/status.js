// Status page: polls /api/status and renders with DOM APIs (textContent only, never innerHTML).
(function () {
  "use strict";
  var root = document.getElementById("status-root");
  if (!root) return;
  var SVGNS = "http://www.w3.org/2000/svg";
  var JOB_CLASS = {
    RUNNING: "run", COMPLETING: "run", CONFIGURING: "run", PENDING: "pend", REQUEUED: "pend",
    SUSPENDED: "warn", PREEMPTED: "warn", STOPPED: "warn", COMPLETED: "done", CANCELLED: "muted",
    FAILED: "bad", TIMEOUT: "bad", NODE_FAIL: "bad", OUT_OF_MEMORY: "bad", BOOT_FAIL: "bad", DEADLINE: "bad"
  };
  var NODE_CLASS = { idle: "ok", mixed: "mix", alloc: "run", drain: "warn", down: "bad", unknown: "bad", future: "muted", service: "muted" };
  var interval = 10000, lastOk = 0, timer = null;

  function el(tag, attrs, kids) {
    var e = document.createElement(tag);
    if (attrs) for (var k in attrs) {
      if (k === "text") e.textContent = attrs[k];
      else if (k === "cls") e.className = attrs[k];
      else e.setAttribute(k, attrs[k]);
    }
    (kids || []).forEach(function (c) { if (c != null) e.appendChild(typeof c === "string" ? document.createTextNode(c) : c); });
    return e;
  }
  function badge(text, cls) { return el("span", { cls: "badge s-" + cls, text: text }); }
  function jobBadge(state) { return badge(state.toLowerCase(), JOB_CLASS[state] || "muted"); }
  function pad(n) { return (n < 10 ? "0" : "") + n; }
  function fmtTs(ts) {
    if (!ts) return "";
    var d = new Date(ts * 1000);
    return pad(d.getMonth() + 1) + "-" + pad(d.getDate()) + " " + pad(d.getHours()) + ":" + pad(d.getMinutes());
  }
  function fmtBytes(b) {
    if (b == null) return "–";
    var u = ["B", "KiB", "MiB", "GiB", "TiB", "PiB"], i = 0;
    while (b >= 1024 && i < u.length - 1) { b /= 1024; i++; }
    return (i ? b.toFixed(1) : b.toFixed(0)) + " " + u[i];
  }
  function pct(v) { return v == null ? "–" : v.toFixed(0) + "%"; }
  function clear(node) { while (node.firstChild) node.removeChild(node.firstChild); return node; }
  function $(id) { return document.getElementById(id); }

  function bar(value, max, warnAt, critAt) {
    var p = value == null || !max ? 0 : Math.max(0, Math.min(100, 100 * value / max));
    var b = el("div", { cls: "bar" + (critAt && p >= critAt ? " crit" : warnAt && p >= warnAt ? " hot" : "") });
    var s = el("span");
    s.style.width = p.toFixed(1) + "%";
    b.appendChild(s);
    b.setAttribute("role", "meter");
    b.setAttribute("aria-valuemin", "0");
    b.setAttribute("aria-valuemax", "100");
    b.setAttribute("aria-valuenow", p.toFixed(0));
    return b;
  }

  function metric(label, value, max, text, warnAt, critAt) {
    return el("div", { cls: "metric" }, [el("span", { cls: "k", text: label }), bar(value, max, warnAt, critAt), el("span", { cls: "v", text: text })]);
  }

  function sparkline(points) {
    var w = 110, h = 26;
    var svg = document.createElementNS(SVGNS, "svg");
    svg.setAttribute("class", "spark");
    svg.setAttribute("viewBox", "0 0 " + w + " " + h);
    svg.setAttribute("preserveAspectRatio", "none");
    svg.setAttribute("role", "img");
    var vals = (points || []).filter(function (v) { return v != null; });
    svg.setAttribute("aria-label", "CPU history, last " + vals.length + " samples");
    var base = document.createElementNS(SVGNS, "line");
    base.setAttribute("x1", 0); base.setAttribute("x2", w); base.setAttribute("y1", h - 0.5); base.setAttribute("y2", h - 0.5);
    svg.appendChild(base);
    if (points && points.length > 1) {
      var n = points.length, coords = [];
      for (var i = 0; i < n; i++) {
        if (points[i] == null) continue;
        coords.push((i * w / (n - 1)).toFixed(1) + "," + (h - 1 - (h - 2) * Math.min(100, points[i]) / 100).toFixed(1));
      }
      if (coords.length > 1) {
        var area = document.createElementNS(SVGNS, "polygon");
        area.setAttribute("points", coords[0].split(",")[0] + "," + h + " " + coords.join(" ") + " " + coords[coords.length - 1].split(",")[0] + "," + h);
        svg.appendChild(area);
        var pl = document.createElementNS(SVGNS, "polyline");
        pl.setAttribute("points", coords.join(" "));
        svg.appendChild(pl);
      }
    }
    var t = document.createElementNS(SVGNS, "title");
    t.textContent = "CPU % over the last " + Math.round((points || []).length * interval / 60000) + " min";
    svg.appendChild(t);
    return svg;
  }

  function tile(label, value, of, note, cls) {
    var v = el("div", { cls: "value" }, [String(value)]);
    if (of != null) v.appendChild(el("span", { cls: "of", text: " / " + of }));
    return el("div", { cls: "tile" + (cls ? " " + cls : "") }, [el("div", { cls: "label", text: label }), v, note ? el("div", { cls: "note", text: note }) : null]);
  }

  function renderSummary(d) {
    var s = d.summary, box = clear($("summary"));
    var cpuPct = s.cpus_total ? Math.round(100 * s.cpus_alloc / s.cpus_total) : 0;
    box.appendChild(tile("Nodes up", s.nodes_total - s.nodes_down, s.nodes_total, s.nodes_idle + " idle · " + s.nodes_alloc + " allocated", s.nodes_down ? "warn" : "ok"));
    box.appendChild(tile("Down", s.nodes_down, null, "not responding / failed", s.nodes_down ? "bad" : null));
    box.appendChild(tile("Drained", s.nodes_drain, null, "out of service by admin", s.nodes_drain ? "warn" : null));
    box.appendChild(tile("Cores in use", s.cpus_alloc, s.cpus_total, cpuPct + "% allocated"));
    box.appendChild(tile("Jobs running", s.jobs_running, null, s.users_active + " active user" + (s.users_active === 1 ? "" : "s")));
    box.appendChild(tile("Jobs pending", s.jobs_pending, null, s.jobs_other ? s.jobs_other + " in other states" : "waiting in queue"));
  }

  function renderNodes(d) {
    var box = clear($("nodes"));
    d.nodes.forEach(function (n) {
      var cls = NODE_CLASS[n.state_cat] || "muted";
      var m = n.metrics;
      var card = el("article", { cls: "node c-" + cls, "aria-label": "node " + n.name });
      card.appendChild(el("div", { cls: "head" }, [el("span", { cls: "name", text: n.name }), badge(n.state, cls)]));
      var roles = el("div", { cls: "roles" });
      (n.roles || []).forEach(function (r) { roles.appendChild(el("span", { cls: "tag role-" + r, text: r })); });
      (n.partitions || []).forEach(function (p) { roles.appendChild(el("span", { cls: "tag", text: "partition " + p })); });
      card.appendChild(roles);
      if (n.reason) card.appendChild(el("div", { cls: "reason", text: "Reason: " + n.reason }));
      if (m && m.up) {
        card.appendChild(metric("CPU", m.cpu_pct, 100, pct(m.cpu_pct), 85, 97));
        card.appendChild(metric("Mem", m.mem_used, m.mem_total, pct(m.mem_pct), 85, 95));
        var t = m.temp_c;
        card.appendChild(metric("Temp", t, 90, t == null ? "n/a" : t.toFixed(0) + "°C", 70, 80));
        if (m.throttled) card.appendChild(el("div", { cls: "reason", text: "⚠ " + (m.throttled_desc || "throttled") }));
        var foot = el("div", { cls: "foot" }, [
          el("div", null, [
            el("div", { text: "load " + (m.load1 == null ? "–" : m.load1.toFixed(2)) + (n.cpus ? " · " + n.alloc_cpus + "/" + n.cpus + " cores" : "") }),
            el("div", { text: n.running_jobs + " running job" + (n.running_jobs === 1 ? "" : "s") })
          ]),
          sparkline(n.spark)
        ]);
        card.appendChild(foot);
      } else {
        card.appendChild(el("div", { cls: "unreach", text: "Metrics unavailable" + (m && m.error ? " (" + m.error.replace(/^<urlopen error /, "").replace(/>$/, "") + ")" : "") }));
        if (n.cpus) card.appendChild(el("div", { cls: "foot" }, [el("div", { text: n.alloc_cpus + "/" + n.cpus + " cores allocated · " + n.running_jobs + " running" })]));
      }
      box.appendChild(card);
    });
    if (!d.nodes.length) box.appendChild(el("p", { cls: "muted", text: "No nodes reported yet." }));
  }

  function td(text, cls) { return el("td", { cls: cls || "", text: text == null ? "" : String(text) }); }
  function emptyRow(tbody, cols, msg) { tbody.appendChild(el("tr", null, [el("td", { cls: "empty", colspan: cols, text: msg })])); }

  function renderQueue(d) {
    var tb = clear($("queue-body"));
    var jobs = d.jobs.slice().sort(function (a, b) {
      var o = { RUNNING: 0, COMPLETING: 1, PENDING: 2 };
      return ((o[a.state] != null ? o[a.state] : 3) - (o[b.state] != null ? o[b.state] : 3)) || ((a.job_id || 0) - (b.job_id || 0));
    });
    jobs.forEach(function (j) {
      var tr = el("tr");
      tr.appendChild(td(j.id, "mono"));
      tr.appendChild(td(d.anonymised ? "—" : j.user));
      tr.appendChild(td(d.anonymised ? "—" : j.name));
      tr.appendChild(td(j.partition));
      tr.appendChild(td(j.qos));
      tr.appendChild(el("td", null, [jobBadge(j.state)]));
      tr.appendChild(td(j.node_count, "num"));
      tr.appendChild(td(j.cpus, "num"));
      tr.appendChild(td(j.state === "PENDING" ? "" : j.elapsed_str, "num mono"));
      tr.appendChild(td(j.time_limit, "num mono"));
      tr.appendChild(td(j.state === "PENDING" ? (j.reason ? "(" + j.reason + ")" : "") : j.nodes, "mono small"));
      tb.appendChild(tr);
    });
    if (!jobs.length) emptyRow(tb, 11, "The queue is empty.");
    $("queue-count").textContent = jobs.length + " job" + (jobs.length === 1 ? "" : "s");
  }

  function renderHistory(d) {
    var tb = clear($("history-body"));
    d.history.slice(0, 25).forEach(function (j) {
      tb.appendChild(el("tr", null, [td(j.id, "mono"), td(d.anonymised ? "—" : j.user), td(d.anonymised ? "—" : j.name), td(j.partition),
        el("td", null, [jobBadge(j.state)]), td(j.exit_code, "mono"), td(j.elapsed_str, "num mono"), td(fmtTs(j.end_time), "nowrap")]));
    });
    if (!d.history.length) emptyRow(tb, 8, d.errors && d.errors.sacct ? "Accounting unavailable: " + d.errors.sacct : "No jobs finished in the last day.");
  }

  function renderPartitions(d) {
    var tb = clear($("partitions-body"));
    d.partitions.forEach(function (p) {
      tb.appendChild(el("tr", null, [el("td", null, [el("strong", { text: p.name }), p["default"] ? el("span", { cls: "tag", text: "default" }) : null]),
        el("td", null, [badge(p.state.toLowerCase(), p.state === "UP" ? "ok" : "bad")]),
        td(p.total_nodes, "num"), td(p.total_cpus, "num"), td(p.max_time, "mono"), td(p.nodes, "mono small")]));
    });
    if (!d.partitions.length) emptyRow(tb, 6, "No partitions.");
    var qb = clear($("qos-body"));
    d.qos.forEach(function (q) {
      var limits = [];
      if (q.max_tres_per_job) limits.push("per job: " + q.max_tres_per_job);
      if (q.max_jobs_per_user) limits.push(q.max_jobs_per_user + " running/user");
      if (q.max_submit_per_user) limits.push(q.max_submit_per_user + " submitted/user");
      if (q.max_tres_per_user) limits.push("per user: " + q.max_tres_per_user);
      qb.appendChild(el("tr", null, [el("td", null, [el("strong", { text: q.name })]), td(q.priority, "num"), td(q.max_wall || "–", "mono"),
        td(limits.join(" · ") || "–", "small"), td(q.description || "", "small muted")]));
    });
    if (!d.qos.length) emptyRow(qb, 5, "QOS information unavailable.");
  }

  function renderFilesystems(d) {
    var box = $("filesystems");
    if (!box) return;
    var tb = clear($("fs-body"));
    d.filesystems.forEach(function (f) {
      tb.appendChild(el("tr", null, [td(f.path, "mono"), td(f.mountpoint, "mono small muted"),
        el("td", null, [bar(f.used, f.size, 80, 92)]), td(pct(f.pct), "num"), td(fmtBytes(f.used) + " / " + fmtBytes(f.size), "num nowrap")]));
    });
    if (!d.filesystems.length) emptyRow(tb, 5, "Filesystem metrics unavailable.");
    var lic = clear($("licenses"));
    d.licenses.forEach(function (l) {
      lic.appendChild(el("span", { cls: "tag", text: l.name + ": " + l.used + "/" + l.total + " in use" }));
    });
  }

  function renderErrors(d) {
    var box = clear($("errors"));
    var keys = Object.keys(d.errors || {});
    if (keys.length) {
      box.appendChild(el("div", { cls: "banner warn" }, [el("strong", { text: "Some data is unavailable: " }),
        keys.map(function (k) { return k + ": " + d.errors[k]; }).join("; ")]));
    }
  }

  function updatedLabel() {
    var u = $("updated");
    if (!lastOk) { u.textContent = "Loading…"; return; }
    var age = Math.round(Date.now() / 1000 - lastOk);
    u.textContent = "Updated " + (age < 5 ? "just now" : age + "s ago") + " · refreshes every " + interval / 1000 + "s";
    u.classList.toggle("stale", age > 3 * interval / 1000 + 10);
  }

  function load() {
    fetch("/api/status", { credentials: "same-origin", cache: "no-store" })
      .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
      .then(function (d) {
        interval = Math.max(5, d.interval || 10) * 1000;
        lastOk = Date.now() / 1000;  // browser clock: the viewer may not be NTP-synced with the cluster
        renderErrors(d); renderSummary(d); renderNodes(d); renderQueue(d); renderHistory(d); renderPartitions(d); renderFilesystems(d);
        updatedLabel();
      })
      .catch(function (e) { $("updated").textContent = "Update failed (" + e.message + "); retrying…"; $("updated").classList.add("stale"); })
      .then(function () { clearTimeout(timer); timer = setTimeout(load, interval); });
  }
  setInterval(updatedLabel, 1000);
  load();
})();
