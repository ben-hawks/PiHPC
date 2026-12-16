"""Slurm output normalisation across 22.05 / 23.11 / 24.11 shapes.

Fixtures:
  slurm-23.11-*.json, *.txt  captured from a live Slurm 23.11.4 (Ubuntu 24.04) dev cluster
  slurm-22.05-*.json         hand-written in the data_parser v0.0.38 shape (Debian bookworm)
  slurm-24.11-*.json         hand-written in the data_parser v0.0.42 shape (Debian trixie)
"""

import json
import math
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from pihpc_portal import slurm  # noqa: E402
from pihpc_portal.collector import expand_hostlist  # noqa: E402

FIX = os.path.join(HERE, "fixtures")


def load(name):
    with open(os.path.join(FIX, name)) as fh:
        return json.load(fh) if name.endswith(".json") else fh.read()


class Primitives(unittest.TestCase):
    def test_num_shapes(self):
        self.assertEqual(slurm.num(5), 5)
        self.assertEqual(slurm.num({"set": True, "infinite": False, "number": 7}), 7)
        self.assertIsNone(slurm.num({"set": False, "infinite": False, "number": 0}))
        self.assertTrue(math.isinf(slurm.num({"set": False, "infinite": True, "number": 0})))
        self.assertTrue(math.isinf(slurm.num("UNLIMITED")))
        self.assertEqual(slurm.num("42"), 42)
        self.assertIsNone(slurm.num("N/A"))
        self.assertIsNone(slurm.num(None))

    def test_num_c_sentinels(self):
        self.assertTrue(math.isinf(slurm.num(0xFFFFFFFF)))
        self.assertIsNone(slurm.num(0xFFFFFFFE))
        self.assertTrue(math.isinf(slurm.num(0xFFFFFFFFFFFFFFFF)))
        self.assertIsNone(slurm.finite(0xFFFFFFFF))

    def test_states(self):
        self.assertEqual(slurm.states("RUNNING"), ["RUNNING"])
        self.assertEqual(slurm.states(["PENDING", "REQUEUED"]), ["PENDING", "REQUEUED"])
        self.assertEqual(slurm.states("idle+DRAIN"), ["IDLE", "DRAIN"])
        self.assertEqual(slurm.first_state([]), "UNKNOWN")

    def test_durations(self):
        self.assertEqual(slurm.parse_duration("1-02:03:04"), 93784)
        self.assertEqual(slurm.parse_duration("30:00"), 1800)
        self.assertEqual(slurm.parse_duration("00:00:05"), 5)
        self.assertIsNone(slurm.parse_duration("UNLIMITED"))
        self.assertEqual(slurm.fmt_duration(93784), "1-02:03:04")
        self.assertEqual(slurm.fmt_minutes(30), "0:30:00")
        self.assertEqual(slurm.fmt_minutes(None), "UNLIMITED")

    def test_node_display_state(self):
        cases = {
            ("IDLE",): ("idle", "idle"),
            ("MIXED",): ("mixed", "mixed"),
            ("ALLOCATED",): ("alloc", "alloc"),
            ("IDLE", "DRAIN"): ("drained", "drain"),
            ("ALLOCATED", "DRAIN"): ("draining", "drain"),
            ("MIXED", "DRAIN"): ("draining", "drain"),
            ("DOWN", "NOT_RESPONDING"): ("down*", "down"),
            ("IDLE", "NOT_RESPONDING"): ("idle*", "down"),
            ("DOWN", "DRAIN"): ("down", "down"),
            ("FUTURE",): ("future", "future"),
        }
        for tokens, expected in cases.items():
            self.assertEqual(slurm.node_display_state(list(tokens)), expected, tokens)

    def test_hostlist(self):
        self.assertEqual(expand_hostlist("nid[0001-0003,0005],login01"),
                         ["nid0001", "nid0002", "nid0003", "nid0005", "login01"])
        self.assertEqual(expand_hostlist("nid0001"), ["nid0001"])
        self.assertEqual(expand_hostlist(""), [])


class Nodes(unittest.TestCase):
    def by_name(self, nodes):
        return {n["name"]: n for n in nodes}

    def test_2205(self):
        n = self.by_name(slurm.normalise_nodes_json(load("slurm-22.05-scontrol-nodes.json")))
        self.assertEqual(n["nid0001"]["state"], "alloc")
        self.assertAlmostEqual(n["nid0001"]["cpu_load"], 3.98)
        self.assertEqual(n["nid0001"]["free_memory"], 2100)
        self.assertEqual(n["nid0002"]["state"], "drained")
        self.assertEqual(n["nid0002"]["reason"], "fan replaced")
        self.assertEqual(n["nid0002"]["reason_time"], 1700000000)
        self.assertEqual(n["nid0003"]["state"], "draining")
        self.assertEqual(n["nid0004"]["state_cat"], "down")
        self.assertEqual(n["nid0001"]["features"], ["cpu"])

    def test_2311_live(self):
        n = self.by_name(slurm.normalise_nodes_json(load("slurm-23.11-scontrol-nodes.json")))
        self.assertEqual(set(n), {"nid0001", "nid0002"})
        self.assertEqual(n["nid0002"]["state"], "down*")
        self.assertEqual(n["nid0002"]["reason"], "dev container: no slurmd for this node")
        self.assertIsNotNone(n["nid0002"]["reason_time"])
        self.assertIsNone(n["nid0002"]["free_memory"])  # {"set": false}
        self.assertEqual(n["nid0001"]["partitions"], ["cpu", "vis"])
        self.assertEqual(n["nid0001"]["features"], ["cpu", "vis"])
        self.assertIsInstance(n["nid0001"]["cpus"], int)

    def test_2411(self):
        n = self.by_name(slurm.normalise_nodes_json(load("slurm-24.11-scontrol-nodes.json")))
        self.assertEqual(n["nid0003"]["state"], "mixed")
        self.assertEqual(n["nid0003"]["free_memory"], 2900)
        self.assertEqual(n["nid0004"]["state"], "draining")
        self.assertEqual(n["login01"]["state"], "completing")
        self.assertEqual(n["nid0005"]["state"], "down*")
        self.assertEqual(n["login01"]["features"], ["cpu", "vis"])

    def test_text_fallback(self):
        n = self.by_name(slurm.parse_nodes_text(load("scontrol-nodes.txt")))
        self.assertEqual(n["nid0002"]["state"], "down*")
        self.assertEqual(n["nid0002"]["reason"], "dev container: no slurmd for this node")
        self.assertEqual(n["nid0002"]["reason_set_by"], "root")
        self.assertEqual(n["nid0001"]["partitions"], ["cpu", "vis"])

    def test_kv_reason_with_spaces(self):
        kv = slurm.parse_kv_line("NodeName=n1 State=IDLE+DRAIN Reason=disk full again [root@2024-01-01T00:00:00] Comment=x")
        self.assertEqual(kv["Reason"], "disk full again [root@2024-01-01T00:00:00]")
        self.assertEqual(kv["Comment"], "x")


class Jobs(unittest.TestCase):
    def ids(self, jobs):
        return {j["id"]: j for j in jobs}

    def test_2205(self):
        j = self.ids(slurm.normalise_jobs_json(load("slurm-22.05-squeue.json"), now=1700000600))
        self.assertNotIn("110", j)  # COMPLETED job filtered like default squeue
        self.assertEqual(j["101"]["state"], "RUNNING")
        self.assertEqual(j["101"]["elapsed"], 600)
        self.assertEqual(j["101"]["time_limit"], "0:30:00")
        self.assertEqual(j["101"]["reason"], "")
        self.assertEqual(j["102_3"]["state"], "PENDING")
        self.assertEqual(j["102_3"]["nodes"], "")
        self.assertEqual(j["120+0"]["time_limit"], "UNLIMITED")  # NO_VAL sentinel

    def test_2311_live(self):
        all_jobs = slurm.normalise_jobs_json(load("slurm-23.11-squeue.json"), active_only=False)
        self.assertIn("CANCELLED", {j["state"] for j in all_jobs})
        j = self.ids(slurm.normalise_jobs_json(load("slurm-23.11-squeue.json")))
        self.assertEqual(set(j), {"10", "12_1", "13"})
        self.assertEqual(j["13"]["reason"], "Resources")
        self.assertEqual(j["13"]["cpus"], 4)
        self.assertEqual(j["12_1"]["time_limit"], "0:05:00")
        self.assertEqual(j["10"]["user"], "alice")
        self.assertEqual(j["10"]["account"], "m0001")
        self.assertEqual(j["10"]["nodes"], "nid0001")

    def test_2411(self):
        j = self.ids(slurm.normalise_jobs_json(load("slurm-24.11-squeue.json"), now=1730000060))
        self.assertEqual(j["2001"]["cpus"], 8)
        self.assertEqual(j["2001"]["node_count"], 2)
        self.assertEqual(j["2001"]["elapsed_str"], "0:01:00")
        self.assertEqual(j["2002_7"]["state"], "PENDING")
        self.assertEqual(j["2002_7"]["state_tokens"], ["PENDING", "REQUEUED"])
        self.assertEqual(j["2002_7"]["time_limit"], "UNLIMITED")
        self.assertEqual(j["2020+1"]["partition"], "vis")

    def test_text_fallback(self):
        j = self.ids(slurm.parse_squeue_text(load("squeue.txt")))
        self.assertEqual(j["15"]["reason"], "JobHeldUser")
        self.assertEqual(j["12_2"]["job_id"], 17)
        self.assertEqual(j["13"]["time_limit"], "0:30:00")
        self.assertEqual(j["10"]["reason"], "")
        self.assertEqual(j["13"]["name"], "bob-big")

    def test_squeue_name_with_separator(self):
        line = "5|5|u|a|cpu|debug|RUNNING|None|n1|1|1|10:00|2024-01-01T00:00:00|2024-01-01T00:00:01|weird|name"
        self.assertEqual(slurm.parse_squeue_text(line)[0]["name"], "weird|name")


class History(unittest.TestCase):
    def test_2205(self):
        h = {j["id"]: j for j in slurm.normalise_sacct_json(load("slurm-22.05-sacct.json"))}
        self.assertEqual(h["90"]["state"], "COMPLETED")
        self.assertEqual(h["90"]["exit_code"], "0:0")
        self.assertEqual(h["90"]["elapsed_str"], "0:01:05")
        self.assertEqual(h["91_2"]["exit_code"], "3:0")
        self.assertEqual(h["91_2"]["reason"], "NonZeroExitCode")
        self.assertEqual(h["91_2"]["time_limit"], "4:00:00")

    def test_2311_live(self):
        h = slurm.normalise_sacct_json(load("slurm-23.11-sacct.json"))
        self.assertEqual(h[0]["state"], "NODE_FAIL")
        self.assertEqual(h[0]["exit_code"], "0:0")
        self.assertEqual(h[0]["cpus"], 2)
        self.assertEqual(h[0]["user"], "bob")
        self.assertEqual(h[0]["reason"], "")

    def test_2411(self):
        h = {j["id"]: j for j in slurm.normalise_sacct_json(load("slurm-24.11-sacct.json"))}
        self.assertEqual(h["1999"]["state"], "OUT_OF_MEMORY")
        self.assertEqual(h["1999"]["exit_code"], "0:9")
        self.assertEqual(h["2000+0"]["time_limit"], "UNLIMITED")
        self.assertEqual(h["2000+0"]["cpus"], 4)

    def test_text_fallback(self):
        h = slurm.parse_sacct_text(load("sacct.txt"))
        self.assertEqual(h[0]["state"], "NODE_FAIL")
        self.assertEqual(h[0]["elapsed"], 26)
        self.assertEqual(h[0]["time_limit"], "0:30:00")
        cancelled_by = slurm.parse_sacct_text(
            "9|9|j|u|a|cpu|debug|CANCELLED by 20001|00:00:01|Unknown|Unknown|Unknown|0:0|1|1|None assigned|00:10:00")
        self.assertEqual(cancelled_by[0]["state"], "CANCELLED")


class PartitionsQos(unittest.TestCase):
    def test_partitions(self):
        p = {x["name"]: x for x in slurm.parse_partitions_text(load("partitions.txt"))}
        self.assertTrue(p["cpu"]["default"])
        self.assertEqual(p["cpu"]["total_nodes"], 2)
        self.assertEqual(p["vis"]["max_time"], "02:00:00")

    def test_qos(self):
        q = {x["name"]: x for x in slurm.parse_qos_text(load("qos.txt"))}
        self.assertEqual(set(q), {"normal", "debug", "regular", "interactive", "shared", "premium"})
        self.assertEqual(q["debug"]["max_wall"], "00:30:00")
        self.assertEqual(q["debug"]["max_tres_per_job"], "node=2")
        self.assertEqual(q["premium"]["priority"], 10000)


class JsonDetection(unittest.TestCase):
    def test_fallback_when_json_unsupported(self):
        client = slurm.SlurmClient("auto")
        calls = []

        def fake_run(cmd, timeout=20):
            calls.append(cmd)
            if "--json" in cmd:
                raise slurm.SlurmError("squeue: unrecognized option '--json'")
            return load("squeue.txt")

        orig = slurm.run
        slurm.run = fake_run
        try:
            jobs = client.jobs()
            jobs2 = client.jobs()
        finally:
            slurm.run = orig
        self.assertEqual(len(jobs), 6)
        self.assertEqual(len(jobs2), 6)
        self.assertEqual(sum(1 for c in calls if "--json" in c), 1)  # remembered


if __name__ == "__main__":
    unittest.main()
