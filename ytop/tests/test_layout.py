"""Tests for dashboard layout rect math."""

import unittest

from ytop.layout import PORTIONS, Rect, dashboard_layout


class TestDashboardLayout(unittest.TestCase):
    def test_all_portions_present(self):
        r = dashboard_layout(120, 30)
        for name in PORTIONS:
            self.assertIn(name, r)
            self.assertIsInstance(r[name], Rect)

    def test_wide_grid(self):
        r = dashboard_layout(120, 30)
        # corners + processes; panels within bounds, non-negative size
        for name, rect in r.items():
            self.assertGreaterEqual(rect.w, 1)
            self.assertGreaterEqual(rect.h, 1)
            self.assertGreaterEqual(rect.x, 0)
            self.assertGreaterEqual(rect.y, 0)
            self.assertLessEqual(rect.x + rect.w, 120)
            self.assertLessEqual(rect.y + rect.h, 30)

    def test_narrow_single_column(self):
        r = dashboard_layout(40, 30)
        xs = {rect.x for rect in r.values()}
        self.assertEqual(xs, {0})
        widths = {rect.w for rect in r.values()}
        self.assertEqual(widths, {40})

    def test_processes_gets_room(self):
        r = dashboard_layout(120, 30)
        self.assertGreaterEqual(r["processes"].w, 8)
        self.assertGreaterEqual(r["processes"].h, 2)


if __name__ == "__main__":
    unittest.main()
