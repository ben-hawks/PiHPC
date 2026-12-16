"""Jinja filters and state->style helpers shared by templates."""

import time

from .slurm import fmt_duration

JOB_STATE_CLASS = {
    "RUNNING": "run", "COMPLETING": "run", "CONFIGURING": "run",
    "PENDING": "pend", "REQUEUED": "pend", "RESIZING": "pend",
    "SUSPENDED": "warn", "STOPPED": "warn", "PREEMPTED": "warn",
    "COMPLETED": "done",
    "CANCELLED": "muted",
    "FAILED": "bad", "TIMEOUT": "bad", "NODE_FAIL": "bad", "OUT_OF_MEMORY": "bad",
    "BOOT_FAIL": "bad", "DEADLINE": "bad",
}
NODE_STATE_CLASS = {"idle": "ok", "mixed": "mix", "alloc": "run", "drain": "warn",
                    "down": "bad", "unknown": "bad", "future": "muted", "service": "muted"}


def job_class(state):
    return JOB_STATE_CLASS.get((state or "").upper(), "muted")


def node_class(cat):
    return NODE_STATE_CLASS.get(cat or "", "muted")


def fmt_ts(value, fmt="%Y-%m-%d %H:%M"):
    if not value:
        return ""
    return time.strftime(fmt, time.localtime(int(value)))


def fmt_bytes(value):
    if value is None:
        return ""
    value = float(value)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB", "PiB"):
        if abs(value) < 1024 or unit == "PiB":
            return ("%.0f %s" if unit == "B" else "%.1f %s") % (value, unit)
        value /= 1024.0


def fmt_ago(value):
    if not value:
        return ""
    delta = int(time.time() - int(value))
    if delta < 60:
        return "%ds ago" % delta
    if delta < 3600:
        return "%dm ago" % (delta // 60)
    if delta < 86400:
        return "%dh ago" % (delta // 3600)
    return "%dd ago" % (delta // 86400)


def register(app):
    app.jinja_env.filters.update(
        job_class=job_class, node_class=node_class, fmt_ts=fmt_ts, fmt_bytes=fmt_bytes,
        fmt_ago=fmt_ago, fmt_duration=fmt_duration,
    )
