"""Tests for signal resolution + safe kill (uses a real spawned child)."""

import os
import signal
import subprocess
import sys
import time
import unittest

from ytop import actions


class TestResolveSignal(unittest.TestCase):
    def test_names(self):
        self.assertEqual(actions.resolve_signal("TERM"), (int(signal.SIGTERM), None))
        self.assertEqual(actions.resolve_signal("SIGTERM"), (int(signal.SIGTERM), None))
        self.assertEqual(actions.resolve_signal("term"), (int(signal.SIGTERM), None))
        self.assertEqual(actions.resolve_signal("KILL"), (int(signal.SIGKILL), None))
        self.assertEqual(actions.resolve_signal("9"), (9, None))
        self.assertEqual(actions.resolve_signal("15"), (15, None))

    def test_unknown(self):
        sig, err = actions.resolve_signal("NOPE")
        self.assertIsNone(sig)
        self.assertIsNotNone(err)

    def test_empty_and_bad_number(self):
        self.assertIsNotNone(actions.resolve_signal("")[1])
        self.assertIsNotNone(actions.resolve_signal("99999")[1])

    def test_available_signals_nonempty(self):
        names = {n for n, _ in actions.available_signals()}
        self.assertIn("SIGTERM", names)
        self.assertIn("SIGKILL", names)


class TestSendSignal(unittest.TestCase):
    def test_refuses_pid_1_and_self_and_zero(self):
        self.assertIsNotNone(actions.send_signal(1, signal.SIGTERM))
        self.assertIsNotNone(actions.send_signal(0, signal.SIGTERM))
        self.assertIsNotNone(actions.send_signal(os.getpid(), signal.SIGTERM))

    def test_signal_real_child(self):
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        try:
            time.sleep(0.2)
            err = actions.send_signal(child.pid, signal.SIGTERM)
            self.assertIsNone(err)
            rc = child.wait(timeout=5)
            self.assertNotEqual(rc, 0)  # killed by signal
        finally:
            try:
                child.kill()
            except Exception:
                pass

    def test_no_such_process(self):
        # a pid that almost certainly doesn't exist
        err = actions.send_signal(2**22, signal.SIGTERM, protect_self=False)
        self.assertIsNotNone(err)


class TestRenice(unittest.TestCase):
    def test_renice_self_up(self):
        # raising niceness (lower priority) on ourselves is always permitted
        err = actions.renice(os.getpid(), 19)
        self.assertIsNone(err)


if __name__ == "__main__":
    unittest.main()
