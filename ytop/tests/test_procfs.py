"""Unit tests for procfs parsing (pure functions over raw strings)."""

import unittest

from ytop import procfs


STAT_SIMPLE = (
    "1234 (bash) S 1000 1234 1234 34816 1234 4194304 100 200 0 0 "
    "10 5 0 0 20 0 1 0 9999 12345678 100 18446744073709551615 1 1 0 0 0 0 0 0 0 0 0 0 17 3 0 0 0 0 0"
)

# comm containing spaces AND parens — must not break field offsets
STAT_TRICKY = (
    "4321 (my (weird) proc name) R 1 4321 4321 0 -1 4194304 0 0 0 0 "
    "77 33 0 0 20 0 4 0 424242 999999 50 0 1 1 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0"
)


class TestParseStat(unittest.TestCase):
    def test_simple(self):
        d = procfs.parse_stat(STAT_SIMPLE)
        self.assertEqual(d["pid"], 1234)
        self.assertEqual(d["comm"], "bash")
        self.assertEqual(d["state"], "S")
        self.assertEqual(d["ppid"], 1000)
        self.assertEqual(d["utime_ticks"], 10)
        self.assertEqual(d["stime_ticks"], 5)
        self.assertEqual(d["cpu_ticks_total"], 15)
        self.assertEqual(d["num_threads"], 1)
        self.assertEqual(d["start_time_ticks"], 9999)
        self.assertEqual(d["vms_bytes"], 12345678)
        self.assertEqual(d["rss_bytes"], 100 * procfs.PAGE_SIZE)

    def test_tricky_comm(self):
        d = procfs.parse_stat(STAT_TRICKY)
        self.assertEqual(d["comm"], "my (weird) proc name")
        self.assertEqual(d["state"], "R")
        self.assertEqual(d["ppid"], 1)
        self.assertEqual(d["utime_ticks"], 77)
        self.assertEqual(d["stime_ticks"], 33)
        self.assertEqual(d["cpu_ticks_total"], 110)
        self.assertEqual(d["num_threads"], 4)

    def test_garbage_returns_none(self):
        self.assertIsNone(procfs.parse_stat(""))
        self.assertIsNone(procfs.parse_stat("nonsense"))
        self.assertIsNone(procfs.parse_stat("123 (x"))  # no closing paren


class TestCpuTimes(unittest.TestCase):
    def test_parse_line(self):
        c = procfs.parse_cpu_times("cpu 100 0 50 800 20 0 10 0 0 0")
        self.assertEqual(c.user, 100)
        self.assertEqual(c.system, 50)
        self.assertEqual(c.idle, 800)
        self.assertEqual(c.iowait, 20)
        self.assertEqual(c.irq, 0)
        self.assertEqual(c.softirq, 10)
        self.assertEqual(c.idle_all, 820)
        self.assertEqual(c.total, 100 + 50 + 800 + 20 + 10)

    def test_short_line(self):
        c = procfs.parse_cpu_times("cpu0 5 0 5")
        self.assertEqual(c.user, 5)
        self.assertEqual(c.idle, 0)


class TestMeminfo(unittest.TestCase):
    def test_parse(self):
        data = (
            "MemTotal:       16384 kB\n"
            "MemFree:         1024 kB\n"
            "MemAvailable:    8192 kB\n"
            "Buffers:          256 kB\n"
            "Cached:          4096 kB\n"
            "SwapTotal:       2048 kB\n"
            "SwapFree:        2048 kB\n"
            "garbage line\n"
            "NoNumber:        xyz kB\n"
        )
        mi = procfs.parse_meminfo(data)
        self.assertEqual(mi["MemTotal"], 16384)
        self.assertEqual(mi["MemAvailable"], 8192)
        self.assertEqual(mi["SwapTotal"], 2048)
        self.assertEqual(mi.get("NoNumber"), 0)
        self.assertNotIn("garbage", mi)


class TestDiskstats(unittest.TestCase):
    def test_parse(self):
        data = (
            "   8       0 sda 100 0 2000 50 200 0 4000 80 0 100 180\n"
            "   7       0 loop0 1 0 2 1 1 0 2 1 0 1 1\n"     # skipped
            " 259       0 nvme0n1 10 0 20 1 5 0 8 1 0 2 3\n"
            "short line\n"
        )
        disks = {d.name: d for d in procfs.parse_diskstats(data)}
        self.assertIn("sda", disks)
        self.assertIn("nvme0n1", disks)
        self.assertNotIn("loop0", disks)
        sda = disks["sda"]
        self.assertEqual(sda.sectors_read, 2000)
        self.assertEqual(sda.read_bytes_total, 2000 * 512)
        self.assertEqual(sda.sectors_written, 4000)
        self.assertEqual(sda.write_bytes_total, 4000 * 512)
        self.assertEqual(sda.reads_completed, 100)
        self.assertEqual(sda.writes_completed, 200)


class TestNetDev(unittest.TestCase):
    def test_parse(self):
        data = (
            "Inter-|   Receive                                                |  Transmit\n"
            " face |bytes    packets errs drop fifo frame compressed multicast|bytes    packets errs drop fifo colls carrier compressed\n"
            "    lo: 100 1 0 0 0 0 0 0 100 1 0 0 0 0 0 0\n"
            "  eth0: 5000 10 1 2 0 0 0 0 3000 8 3 4 0 0 0 0\n"
        )
        nets = {n.name: n for n in procfs.parse_net_dev(data)}
        self.assertIn("lo", nets)
        self.assertIn("eth0", nets)
        e = nets["eth0"]
        self.assertEqual(e.rx_bytes, 5000)
        self.assertEqual(e.rx_errs, 1)
        self.assertEqual(e.rx_drop, 2)
        self.assertEqual(e.tx_bytes, 3000)
        self.assertEqual(e.tx_errs, 3)
        self.assertEqual(e.tx_drop, 4)


class TestMounts(unittest.TestCase):
    def test_parse_and_unescape(self):
        data = (
            "/dev/sda1 / ext4 rw,relatime 0 0\n"
            "/dev/sdb1 /mnt/my\\040disk xfs rw 0 0\n"
            "proc /proc proc rw 0 0\n"
        )
        mounts = procfs.parse_mounts(data)
        self.assertEqual(mounts[0].mountpoint, "/")
        self.assertEqual(mounts[1].mountpoint, "/mnt/my disk")
        self.assertEqual(mounts[2].fstype, "proc")


class TestStateNames(unittest.TestCase):
    def test_known(self):
        self.assertEqual(procfs.STATE_NAMES["R"], "running")
        self.assertEqual(procfs.STATE_NAMES["Z"], "zombie")
        self.assertEqual(procfs.STATE_NAMES["D"], "disk-sleep")


if __name__ == "__main__":
    unittest.main()
