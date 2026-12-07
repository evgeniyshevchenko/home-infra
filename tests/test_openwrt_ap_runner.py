"""Runner lifecycle tests (I2-R4) with a LOCAL fake executable only (no ssh, no network)."""

import os
import signal
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from openwrt_ap_i2_support import FAKE_SSH  # noqa: E402

from scripts.openwrt_ap.runner import Outcome, PosixRunner, Result  # noqa: E402

ENV = {"PATH": "/usr/bin:/bin", "LC_ALL": "C"}


def fake(*args):
    return (sys.executable, "-I", str(FAKE_SSH)) + tuple(str(a) for a in args)


def run(*args, **kw):
    kw.setdefault("timeout_s", 10.0)
    kw.setdefault("stdout_cap", 1 << 20)
    kw.setdefault("stderr_cap", 1 << 16)
    kw.setdefault("grace_s", 0.5)
    kw.setdefault("join_s", 0.5)
    return PosixRunner().run(fake(*args), env=ENV, **kw)


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False


def fd_count() -> int:
    return len(os.listdir("/dev/fd"))


class RunnerTest(unittest.TestCase):
    def test_exit_status_ok(self):
        r = run("exit", 3)
        self.assertEqual((r.outcome, r.exit_code, r.remote_status()), (Outcome.OK, 3, 3))
        self.assertTrue(r.reaped)

    def test_stdin_echo(self):
        r = run("echo", stdin=b"synthetic-input\n")
        self.assertEqual(r.stdout, b"synthetic-input\n")

    def test_stdout_overflow_is_bounded_and_cancelled(self):
        r = run("flood", 5_000_000, stdout_cap=10_000)
        self.assertEqual(r.outcome, Outcome.OVERFLOW)
        self.assertLessEqual(len(r.stdout), 10_000)
        self.assertIsNone(r.remote_status())

    def test_stderr_overflow(self):
        r = run("flood-err", 1_000_000, stderr_cap=1000)
        self.assertEqual(r.outcome, Outcome.OVERFLOW)
        self.assertLessEqual(len(r.stderr), 1000)

    def test_timeout_terminates(self):
        t0 = time.monotonic()
        r = run("sleep", 30, timeout_s=0.5)
        self.assertEqual(r.outcome, Outcome.TIMEOUT)
        self.assertIsNone(r.remote_status())
        self.assertTrue(r.reaped)
        self.assertLess(time.monotonic() - t0, 5)

    def test_sigterm_ignored_escalates_to_sigkill(self):
        t0 = time.monotonic()
        r = run("ignore-term", 30, timeout_s=0.5)
        self.assertEqual(r.outcome, Outcome.TIMEOUT)
        self.assertTrue(r.reaped)
        self.assertEqual(r.exit_code, -signal.SIGKILL)
        self.assertLess(time.monotonic() - t0, 5)

    def test_grandchild_holding_pipe_is_killed_with_group(self):
        t0 = time.monotonic()
        r = run("grandchild", 30)
        self.assertLess(time.monotonic() - t0, 5)
        self.assertTrue(r.reaped)
        self.assertIn(r.outcome, (Outcome.OK, Outcome.PIPE_HELD))

    def test_batch_child_has_own_process_group(self):
        with tempfile.TemporaryDirectory() as d:
            pidfile = Path(d) / "pid"
            r = run("pidfile", pidfile, 0, timeout_s=5)
            pid, pgid = map(int, pidfile.read_text().split())
        self.assertEqual(r.outcome, Outcome.OK)
        self.assertEqual(pid, pgid)
        self.assertNotEqual(pgid, os.getpgrp())

    def test_interactive_child_stays_in_our_group_and_only_pid_signalled(self):
        with tempfile.TemporaryDirectory() as d:
            pidfile = Path(d) / "pid"
            with mock.patch("os.killpg", side_effect=AssertionError("group signalled")):
                r = run("pidfile", pidfile, 30, timeout_s=0.5, interactive=True)
            pid, pgid = map(int, pidfile.read_text().split())
        self.assertEqual(r.outcome, Outcome.TIMEOUT)
        self.assertEqual(pgid, os.getpgrp())
        self.assertFalse(alive(pid))

    def test_spawn_failure(self):
        r = PosixRunner().run(("/nonexistent/ssh",), env=ENV, timeout_s=1, stdout_cap=10,
                              stderr_cap=10)
        self.assertEqual(r.outcome, Outcome.SPAWN_FAILED)
        self.assertFalse(r.started)
        self.assertIsNone(r.remote_status())

    def test_relative_executable_refused(self):
        with self.assertRaises(ValueError):
            PosixRunner().run(("ssh",), env=ENV, timeout_s=1, stdout_cap=1, stderr_cap=1)

    def test_stdin_cap(self):
        with self.assertRaises(ValueError):
            run("echo", stdin=b"x" * (64 * 1024 + 1))

    def test_keyboard_interrupt_reaps_and_reports_interrupted(self):
        with tempfile.TemporaryDirectory() as d:
            pidfile = Path(d) / "pid"
            calls = {"n": 0}
            real_wait = PosixRunner._wait

            def interrupted_wait(run_, deadline, grace):
                while not pidfile.exists():
                    time.sleep(0.01)
                calls["n"] += 1
                raise KeyboardInterrupt

            with mock.patch.object(PosixRunner, "_wait", staticmethod(interrupted_wait)):
                r = run("pidfile", pidfile, 30, timeout_s=10)
            pid = int(pidfile.read_text().split()[0])
        self.assertEqual(r.outcome, Outcome.INTERRUPTED)
        self.assertTrue(r.reaped)
        self.assertFalse(alive(pid))
        self.assertIsNone(r.remote_status())
        self.assertIsNotNone(real_wait)

    def test_thread_failure_cancels(self):
        import scripts.openwrt_ap.runner as runner_mod
        real_read = os.read

        def bad_read(fd, n):
            if threading.current_thread() is not threading.main_thread():
                raise OSError("synthetic reader failure")
            return real_read(fd, n)

        with mock.patch.object(runner_mod.os, "read", bad_read):
            r = run("sleep", 30, timeout_s=5)
        self.assertEqual(r.outcome, Outcome.THREAD_FAILED)
        self.assertTrue(r.reaped)

    def test_no_descriptor_leak(self):
        before = fd_count()
        for _ in range(5):
            run("exit", 0)
            run("flood", 200_000, stdout_cap=100)
        time.sleep(0.2)
        self.assertLessEqual(fd_count(), before + 1)

    def test_result_repr_hides_output(self):
        r = Result(Outcome.OK, 0, b"synthetic-secret-out", b"synthetic-secret-err", True, True)
        self.assertNotIn("synthetic-secret", repr(r))

    def test_remote_status_never_from_non_ok(self):
        for o in Outcome:
            if o is Outcome.OK:
                continue
            self.assertIsNone(Result(o, 0, b"", b"", True, True).remote_status())
        self.assertIsNone(Result(Outcome.OK, 0, b"", b"", True, False).remote_status())


if __name__ == "__main__":
    unittest.main()
