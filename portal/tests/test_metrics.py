"""prometheus-node-exporter parsing and derived metrics."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from ttportal import metrics as m  # noqa: E402
from ttportal import qr  # noqa: E402

FIX = os.path.join(HERE, "fixtures")


def read(name):
    with open(os.path.join(FIX, name)) as fh:
        return fh.read()


class Parse(unittest.TestCase):
    def test_real_exporter_output(self):
        s = m.parse_prometheus(read("node-exporter-x86.prom"))
        self.assertIn("node_cpu_seconds_total", s)
        self.assertNotIn("go_goroutines", s)  # unwanted families skipped
        busy, total, ncpu = m.cpu_totals(s)
        self.assertGreater(total, busy)
        self.assertGreaterEqual(ncpu, 1)
        self.assertIsNotNone(m._single(s, "node_load1"))

    def test_rpi_summary(self):
        s = m.parse_prometheus(read("node-exporter-rpi.prom"))
        cur, summary = m.summarise(s, None, now=100)
        self.assertIsNone(summary["cpu_pct"])  # first scrape: no delta yet
        self.assertEqual(summary["ncpu"], 2)
        self.assertAlmostEqual(summary["temp_c"], 51.6)  # prefers cpu-thermal zone
        self.assertAlmostEqual(summary["mem_pct"], 100 * 1e9 / 3.976318976e9, places=3)
        self.assertEqual(summary["load1"], 1.25)
        self.assertTrue(summary["throttled"])
        self.assertIn("under-voltage", summary["throttled_desc"])
        self.assertIn("throttled", summary["throttled_desc"])
        self.assertAlmostEqual(summary["freq_mhz"], 1050.0)

    def test_cpu_delta(self):
        prev = (100.0, 1000.0, 4)
        cur = (150.0, 1200.0, 4)
        self.assertAlmostEqual(m.cpu_percent(prev, cur), 25.0)
        self.assertIsNone(m.cpu_percent(None, cur))
        self.assertIsNone(m.cpu_percent(cur, cur))           # no time passed
        self.assertIsNone(m.cpu_percent((200.0, 1300.0, 4), cur))  # counter reset (reboot)

    def test_temperature_fallbacks(self):
        s = m.parse_prometheus('node_hwmon_temp_celsius{chip="platform_coretemp_0",sensor="temp1"} 45\n'
                               'node_hwmon_temp_celsius{chip="nvme",sensor="temp1"} 60\n')
        self.assertEqual(m.temperature(s), 45)  # coretemp preferred over hotter NVMe
        s = m.parse_prometheus('node_hwmon_temp_celsius{chip="acpitz",sensor="temp1"} 40\n'
                               'node_hwmon_temp_celsius{chip="x",sensor="temp2"} 999\n')
        self.assertEqual(m.temperature(s), 40)  # implausible reading ignored
        self.assertIsNone(m.temperature({}))

    def test_throttle_bits(self):
        self.assertEqual(m.throttled(m.parse_prometheus("tinytitan_throttled 0\n")), (False, ""))
        self.assertEqual(m.throttled(m.parse_prometheus("tinytitan_throttled 262144\n")),
                         (False, "throttled since boot"))
        flag, desc = m.throttled(m.parse_prometheus("tinytitan_throttled 8\n"))
        self.assertTrue(flag)
        self.assertEqual(desc, "soft-temp-limit")

    def test_label_escapes_and_garbage(self):
        s = m.parse_prometheus(read("node-exporter-rpi.prom"), wanted=("node_label_escape",))
        labels, value = s["node_label_escape"][0]
        self.assertEqual(labels["path"], 'a "quoted" \\ value')
        self.assertEqual(value, 1.0)
        s = m.parse_prometheus("node_load1 notanumber\nnode_load1\n")
        self.assertEqual(s, {})

    def test_filesystems(self):
        s = m.parse_prometheus(read("node-exporter-rpi.prom"))
        fs = m.filesystems(s)
        self.assertEqual(set(fs), {"/", "/global", "/pscratch"})
        self.assertEqual(m.mount_for("/global/homes", fs), "/global")
        self.assertEqual(m.mount_for("/pscratch/sd", fs), "/pscratch")
        self.assertEqual(m.mount_for("/srv/x", fs), "/")
        self.assertEqual(m.mount_for("/globalx", fs), "/")


class QrCode(unittest.TestCase):
    def test_version_selection(self):
        self.assertEqual(qr.QrCode("A", "M").version, 1)
        uri = ("otpauth://totp/TinyTitan%3Aalice?secret=JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
               "&issuer=TinyTitan&algorithm=SHA1&digits=6&period=30")
        code = qr.QrCode(uri, "M")
        self.assertEqual(code.size, code.version * 4 + 17)
        self.assertIn("<svg", code.to_svg())
        with self.assertRaises(ValueError):
            qr.QrCode("x" * 3000, "H")

    def test_finder_patterns(self):
        code = qr.QrCode("hello", "M")
        n = code.size
        for (x, y) in ((0, 0), (n - 7, 0), (0, n - 7)):
            self.assertTrue(all(code.modules[y][x + i] for i in range(7)))
            self.assertTrue(code.modules[y + 3][x + 3])
            self.assertFalse(code.modules[y + 1][x + 1])

    @unittest.skipUnless(shutil.which("zbarimg"), "zbarimg (zbar-tools) not installed")
    def test_decodes_with_zbar(self):
        for text in ("otpauth://totp/TinyTitan:bob?secret=ABCDEFGHIJKLMNOP&issuer=TinyTitan", "x" * 300):
            code = qr.QrCode(text, "M")
            scale, border = 4, 4
            dim = (code.size + 2 * border) * scale
            rows = []
            for y in range(dim):
                yy = y // scale - border
                row = []
                for x in range(dim):
                    xx = x // scale - border
                    dark = 0 <= yy < code.size and 0 <= xx < code.size and code.modules[yy][xx]
                    row.append("1" if dark else "0")
                rows.append(" ".join(row))
            with tempfile.NamedTemporaryFile("w", suffix=".pbm", delete=False) as fh:
                fh.write("P1\n%d %d\n%s\n" % (dim, dim, "\n".join(rows)))
            try:
                out = subprocess.run(["zbarimg", "-q", "--raw", fh.name], stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, universal_newlines=True).stdout
            finally:
                os.unlink(fh.name)
            self.assertEqual(out.strip(), text)


if __name__ == "__main__":
    unittest.main()
