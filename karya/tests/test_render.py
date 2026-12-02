import unittest

from karya.model import Task
from karya.render import (
    CHECKBOX_DONE, CHECKBOX_TODO, checkbox, footer_line, header_line,
    task_line, truncate, window,
)


class TestRenderPure(unittest.TestCase):
    def test_checkbox(self):
        self.assertEqual(checkbox(Task("a", True)), CHECKBOX_DONE)
        self.assertEqual(checkbox(Task("a", False)), CHECKBOX_TODO)

    def test_task_line(self):
        self.assertEqual(task_line(Task("milk", False)), "[ ] milk")
        self.assertEqual(task_line(Task("milk", True)), "[x] milk")

    def test_truncate(self):
        self.assertEqual(truncate("hello", 10), "hello")
        self.assertEqual(truncate("hello", 5), "hello")
        self.assertEqual(truncate("hello", 4), "hel…")
        self.assertEqual(truncate("hello", 1), "…")
        self.assertEqual(truncate("hello", 0), "")

    def test_header_counts(self):
        tasks = [Task("a", True), Task("b", False)]
        h = header_line("karya", tasks, 80)
        self.assertIn("karya", h)
        self.assertIn("1 left", h)
        self.assertIn("1 done", h)
        self.assertIn("2 total", h)

    def test_footer_modes(self):
        self.assertIn("add", footer_line("add", 80))
        self.assertIn("quit", footer_line("none", 80))

    def test_window_scrolling(self):
        # selection below window scrolls down
        count, top = window(100, 5, selected=10, top=0)
        self.assertEqual(count, 5)
        self.assertEqual(top, 6)
        # selection above window scrolls up
        count, top = window(100, 5, selected=0, top=6)
        self.assertEqual(top, 0)
        # empty
        self.assertEqual(window(0, 5, 0, 0), (0, 0))
        # zero height
        self.assertEqual(window(10, 0, 0, 0), (0, 0))


if __name__ == "__main__":
    unittest.main()
