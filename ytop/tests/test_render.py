"""Unit tests for pure rendering helpers."""

import unittest

from ytop import render


class TestHumanBytes(unittest.TestCase):
    def test_units(self):
        self.assertEqual(render.human_bytes(0), "0B")
        self.assertEqual(render.human_bytes(512), "512B")
        self.assertEqual(render.human_bytes(1024), "1.00K")
        self.assertEqual(render.human_bytes(1024 * 1024), "1.00M")
        self.assertEqual(render.human_bytes(1024 ** 3), "1.00G")
        self.assertEqual(render.human_bytes(1024 ** 4), "1.00T")

    def test_negative(self):
        self.assertTrue(render.human_bytes(-1024).startswith("-"))

    def test_rate(self):
        self.assertEqual(render.human_rate(1024), "1.00K/s")


class TestSparkline(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(render.sparkline([], 5), "     ")

    def test_width_and_pad(self):
        s = render.sparkline([1, 2, 3], 10, unicode=True)
        self.assertEqual(len(s), 10)

    def test_min_max_flat(self):
        # constant series shouldn't crash on hi==lo
        s = render.sparkline([5, 5, 5], 4)
        self.assertEqual(len(s), 4)

    def test_monotonic_increasing_ends_high(self):
        s = render.sparkline([0, 1, 2, 3, 4, 5, 6, 7], 8, unicode=True,
                             vmin=0, vmax=7)
        self.assertEqual(len(s), 8)
        self.assertEqual(s[-1], "█")

    def test_ascii_mode(self):
        s = render.sparkline([0, 1], 2, unicode=False, vmin=0, vmax=1)
        self.assertEqual(len(s), 2)
        self.assertNotIn("█", s)


class TestBar(unittest.TestCase):
    def test_full_empty(self):
        self.assertEqual(render.bar(1.0, 4, unicode=False), "####")
        self.assertEqual(render.bar(0.0, 4, unicode=False), "....")

    def test_clamp(self):
        self.assertEqual(len(render.bar(5.0, 4)), 4)
        self.assertEqual(len(render.bar(-1.0, 4)), 4)

    def test_zero_width(self):
        self.assertEqual(render.bar(0.5, 0), "")


class TestTruncate(unittest.TestCase):
    def test_fit(self):
        self.assertEqual(render.truncate_ascii("hello", 10), "hello")

    def test_trim(self):
        self.assertEqual(render.truncate_ascii("hello", 3), "he~")
        self.assertEqual(render.truncate("hello", 3), "he…")

    def test_zero(self):
        self.assertEqual(render.truncate_ascii("hello", 0), "")


if __name__ == "__main__":
    unittest.main()
