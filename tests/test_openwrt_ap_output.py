"""Tests for scripts/openwrt_ap/output.py (single output sink, I1).

All credential-like values in this file are synthetic test data.
"""

import contextlib
import io
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.openwrt_ap import output  # noqa: E402

FAKE_PSK = "Zz9SyntheticPskValue01"
FAKE_PSK_PREFIX = "Zz9Synth"  # a registered value that is a prefix of another


class OutputTest(unittest.TestCase):
    def tearDown(self):
        output.clear_secrets()

    def capture(self, func, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            func(*args)
        return out.getvalue(), err.getvalue()

    def test_redaction_on_stdout_and_stderr(self):
        output.register_secret("zeon-work", FAKE_PSK)
        out, _ = self.capture(output.emit, f"value={FAKE_PSK} end")
        self.assertEqual(out, "value=<secret:zeon-work> end\n")
        _, err = self.capture(output.error, f"failed: {FAKE_PSK}")
        self.assertEqual(err, "failed: <secret:zeon-work>\n")

    def test_longest_value_redacted_first(self):
        output.register_secret("short", FAKE_PSK_PREFIX)
        output.register_secret("long", FAKE_PSK)
        out, _ = self.capture(output.emit, FAKE_PSK)
        self.assertEqual(out, "<secret:long>\n")
        self.assertNotIn(FAKE_PSK_PREFIX, out)

    def test_control_characters_escaped(self):
        out, _ = self.capture(output.emit, "a\nb\rc\x00d\x1b[31meéf\U0001f600")
        self.assertEqual(out, "a\\x0ab\\x0dc\\x00d\\x1b[31me\\xe9f\\U0001f600\n")
        self.assertEqual(out.count("\n"), 1)

    def test_empty_secret_ignored(self):
        output.register_secret("zeon-work", "")
        out, _ = self.capture(output.emit, "plain")
        self.assertEqual(out, "plain\n")

    def test_clear(self):
        output.register_secret("zeon-work", FAKE_PSK)
        output.clear_secrets()
        out, _ = self.capture(output.emit, FAKE_PSK)
        self.assertEqual(out, FAKE_PSK + "\n")


if __name__ == "__main__":
    unittest.main()
