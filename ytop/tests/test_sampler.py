"""Unit tests for sampler delta math + a real end-to-end snapshot smoke test."""

import time
import unittest

from ytop import procfs
from ytop.sampler import Sampler, cpu_percent_from_ticks, rate, usage_from_cpu_times


class TestCpuPercent(unittest.TestCase):
    def test_basic(self):
        # 50 ticks over 0.5s at HZ=100 -> 100% of one CPU
        self.assertAlmostEqual(cpu_percent_from_ticks(50, 0.5, 100), 100.0)

    def test_multicore_can_exceed_100(self):
        self.assertAlmostEqual(cpu_percent_from_ticks(100, 0.5, 100), 200.0)

    def test_zero_dt(self):
        self.assertEqual(cpu_percent_from_ticks(50, 0.0, 100), 0.0)

    def test_negative_clamped(self):
        self.assertEqual(cpu_percent_from_ticks(-5, 1.0, 100), 0.0)


class TestUsageFromCpuTimes(unittest.TestCase):
    def test_idle_system(self):
        a = procfs.CpuTimes(user=100, idle=900)
        b = procfs.CpuTimes(user=100, idle=1000)
        self.assertAlmostEqual(usage_from_cpu_times(a, b), 0.0)

    def test_busy_system(self):
        a = procfs.CpuTimes(user=100, idle=900)
        b = procfs.CpuTimes(user=150, idle=950)  # +50 busy, +50 idle -> 50%
        self.assertAlmostEqual(usage_from_cpu_times(a, b), 50.0)

    def test_no_delta(self):
        a = procfs.CpuTimes(user=100, idle=900)
        self.assertEqual(usage_from_cpu_times(a, a), 0.0)


class TestRate(unittest.TestCase):
    def test_basic(self):
        self.assertAlmostEqual(rate(100, 200, 2.0), 50.0)

    def test_reset_clamped(self):
        self.assertEqual(rate(1000, 5, 1.0), 0.0)

    def test_zero_dt(self):
        self.assertEqual(rate(0, 100, 0.0), 0.0)


class TestSnapshotSmoke(unittest.TestCase):
    def test_two_samples_real_system(self):
        s = Sampler()
        s.snapshot()
        time.sleep(0.15)
        snap = s.snapshot()
        self.assertGreaterEqual(snap.cpu.core_count, 1)
        self.assertGreaterEqual(snap.mem.total, 0)
        self.assertGreaterEqual(snap.process_count, 1)
        self.assertGreaterEqual(snap.dt, 0.0)
        # our own pid must be present
        pids = {p.pid for p in snap.processes}
        import os
        self.assertIn(os.getpid(), pids)
        # every process has sane fields
        for p in snap.processes[:50]:
            self.assertGreater(p.pid, 0)
            self.assertGreaterEqual(p.cpu_percent, 0.0)
            self.assertGreaterEqual(p.mem_percent, 0.0)
            self.assertIsInstance(p.name, str)


if __name__ == "__main__":
    unittest.main()
