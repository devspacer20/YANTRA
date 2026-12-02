import unittest

from karya.keys import DEFAULT_KEYMAP, match


class TestKeys(unittest.TestCase):
    def test_enter_toggles(self):
        self.assertEqual(match("enter", DEFAULT_KEYMAP), "toggle")

    def test_arrows_move(self):
        self.assertEqual(match("up", DEFAULT_KEYMAP), "move_up")
        self.assertEqual(match("down", DEFAULT_KEYMAP), "move_down")

    def test_add_remove_quit(self):
        self.assertEqual(match("a", DEFAULT_KEYMAP), "add")
        self.assertEqual(match("d", DEFAULT_KEYMAP), "remove")
        self.assertEqual(match("q", DEFAULT_KEYMAP), "quit")
        self.assertEqual(match("esc", DEFAULT_KEYMAP), "quit")

    def test_unknown_and_none(self):
        self.assertIsNone(match("z", DEFAULT_KEYMAP))
        self.assertIsNone(match(None, DEFAULT_KEYMAP))


class TestKeyName(unittest.TestCase):
    def test_key_name(self):
        import curses
        from karya.app import key_name
        self.assertEqual(key_name(curses.KEY_UP), "up")
        self.assertEqual(key_name(curses.KEY_DOWN), "down")
        self.assertEqual(key_name(curses.KEY_ENTER), "enter")
        self.assertEqual(key_name(10), "enter")
        self.assertEqual(key_name(13), "enter")
        self.assertEqual(key_name(27), "esc")
        self.assertEqual(key_name(ord("a")), "a")
        self.assertEqual(key_name(3), "C-c")
        self.assertEqual(key_name(-1), None)
        self.assertEqual(key_name(curses.KEY_F1), "f1")


if __name__ == "__main__":
    unittest.main()
