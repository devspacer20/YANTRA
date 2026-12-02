import unittest

from karya.model import (
    Task, add_task, clamp_index, completed, remaining, remove_task, toggle_task,
)


class TestModel(unittest.TestCase):
    def test_add_appends_and_strips(self):
        tasks: list[Task] = []
        self.assertTrue(add_task(tasks, "  buy milk  "))
        self.assertEqual(tasks, [Task(text="buy milk", done=False)])

    def test_add_rejects_blank(self):
        tasks: list[Task] = []
        self.assertFalse(add_task(tasks, ""))
        self.assertFalse(add_task(tasks, "   \t  "))
        self.assertEqual(tasks, [])

    def test_remove(self):
        tasks = [Task("a"), Task("b"), Task("c")]
        self.assertTrue(remove_task(tasks, 1))
        self.assertEqual([t.text for t in tasks], ["a", "c"])
        self.assertFalse(remove_task(tasks, 5))
        self.assertFalse(remove_task(tasks, -1))

    def test_toggle(self):
        tasks = [Task("a")]
        self.assertTrue(toggle_task(tasks, 0))
        self.assertTrue(tasks[0].done)
        self.assertTrue(toggle_task(tasks, 0))
        self.assertFalse(tasks[0].done)
        self.assertFalse(toggle_task(tasks, 9))

    def test_clamp_index(self):
        self.assertEqual(clamp_index(5, 3), 2)
        self.assertEqual(clamp_index(-1, 3), 0)
        self.assertEqual(clamp_index(0, 0), 0)
        self.assertEqual(clamp_index(2, 0), 0)

    def test_counts(self):
        tasks = [Task("a", True), Task("b", False), Task("c", True)]
        self.assertEqual(completed(tasks), 2)
        self.assertEqual(remaining(tasks), 1)


if __name__ == "__main__":
    unittest.main()
