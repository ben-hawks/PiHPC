// Shared page behaviour (no inline scripts: CSP is script-src 'self').
(function () {
  "use strict";

  // Confirmation prompts for destructive forms: <form data-confirm="...">
  document.addEventListener("submit", function (ev) {
    var f = ev.target;
    var msg = f.getAttribute && f.getAttribute("data-confirm");
    if (msg && !window.confirm(msg)) {
      ev.preventDefault();
    }
  }, true);

  // Download buttons: <button data-download="filename" data-source="elementId">
  document.addEventListener("click", function (ev) {
    var b = ev.target.closest ? ev.target.closest("[data-download]") : null;
    if (b) {
      var src = document.getElementById(b.getAttribute("data-source"));
      if (!src) return;
      var text = (src.value !== undefined ? src.value : src.textContent).replace(/\s+$/, "") + "\n";
      var blob = new Blob([text], { type: "application/octet-stream" });
      var a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = b.getAttribute("data-download");
      document.body.appendChild(a);
      a.click();
      setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
      return;
    }
    var c = ev.target.closest ? ev.target.closest("[data-copy]") : null;
    if (c) {
      var el = document.getElementById(c.getAttribute("data-copy"));
      if (el && navigator.clipboard) {
        navigator.clipboard.writeText(el.value !== undefined ? el.value : el.textContent).then(function () {
          var old = c.textContent; c.textContent = "Copied"; setTimeout(function () { c.textContent = old; }, 1200);
        });
      }
    }
  });

  // Job-action selector: show QOS dropdown only when "change QOS" chosen.
  document.addEventListener("change", function (ev) {
    var sel = ev.target;
    if (sel.matches && sel.matches("select[data-qos-toggle]")) {
      var q = sel.form.querySelector("select[name=qos]");
      if (q) q.classList.toggle("hidden", sel.value !== "qos");
    }
  });

  // Local times: <time data-ts="unix">
  function fmt(ts) {
    var d = new Date(ts * 1000);
    var p = function (n) { return (n < 10 ? "0" : "") + n; };
    return d.getFullYear() + "-" + p(d.getMonth() + 1) + "-" + p(d.getDate()) + " " + p(d.getHours()) + ":" + p(d.getMinutes());
  }
  Array.prototype.forEach.call(document.querySelectorAll("time[data-ts]"), function (t) {
    var ts = parseInt(t.getAttribute("data-ts"), 10);
    if (ts) t.textContent = fmt(ts);
  });
})();
