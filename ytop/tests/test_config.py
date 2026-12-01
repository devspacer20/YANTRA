"""Tests for config defaults + TOML loading + keymap."""

import os
import tempfile
import unittest

from ytop.config import Config, SORT_KEYS, load_config
from ytop.keys import build_keymap, DEFAULT_KEYMAP


class TestDefaults(unittest.TestCase):
    def test_defaults(self):
        c = Config()
        self.assertEqual(c.refresh_ms, 1000)
        self.assertEqual(c.sort_key, "cpu")
        self.assertTrue(c.sort_reverse)
        self.assertEqual(c.tab, "processes")
        self.assertTrue(c.confirm_kill)

    def test_clamp_refresh(self):
        self.assertEqual(Config(refresh_ms=1).clamp_refresh(), 100)
        self.assertEqual(Config(refresh_ms=999999).clamp_refresh(), 60000)
        self.assertEqual(Config(refresh_ms=250).clamp_refresh(), 250)


class TestLoadConfig(unittest.TestCase):
    def test_missing_file_returns_defaults(self):
        c = load_config("/nonexistent/path/config.toml")
        self.assertEqual(c.refresh_ms, 1000)

    def test_load_toml(self):
        body = """
refresh_ms = 500
sort_key = "mem"
theme = "nord"
tab = "cpu"
mouse = false
confirm_kill = false
[keymap]
quit = "Q"
[theme_overrides]
cpu = ["red", "black"]
"""
        with tempfile.NamedTemporaryFile("w", suffix=".toml", delete=False) as f:
            f.write(body)
            path = f.name
        try:
            c = load_config(path)
            self.assertEqual(c.refresh_ms, 500)
            self.assertEqual(c.sort_key, "mem")
            self.assertEqual(c.theme, "nord")
            self.assertEqual(c.tab, "cpu")
            self.assertFalse(c.mouse)
            self.assertFalse(c.confirm_kill)
            self.assertEqual(c.keymap.get("quit"), "Q")
            self.assertEqual(c.theme_overrides.get("cpu"), ("red", "black"))
        finally:
            os.unlink(path)

    def test_broken_toml_returns_defaults(self):
        with tempfile.NamedTemporaryFile("w", suffix=".toml", delete=False) as f:
            f.write("this is = = not valid toml [[[")
            path = f.name
        try:
            c = load_config(path)
            self.assertEqual(c.refresh_ms, 1000)
        finally:
            os.unlink(path)


class TestKeymap(unittest.TestCase):
    def test_defaults_present(self):
        km = build_keymap()
        self.assertIn("quit", km)
        self.assertIn("kill_term", km)
        self.assertIn("popup_toggle", km)

    def test_override(self):
        km = build_keymap({"quit": "Q"})
        self.assertEqual(km["quit"], ["Q"])

    def test_sort_keys_valid(self):
        self.assertIn("cpu", SORT_KEYS)
        self.assertIn("mem", SORT_KEYS)


if __name__ == "__main__":
    unittest.main()
