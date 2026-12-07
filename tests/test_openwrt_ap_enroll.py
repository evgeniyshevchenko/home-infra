"""Enrollment: local key validation, outcome mapping and the fixed remote script (I2-R5,
I2-C3). The script runs LOCALLY with /bin/sh against a temporary directory (paths and the
owner uid injected); it is the production script text apart from those parameters (tested
in test_openwrt_ap_boundary). All keys are SYNTHETIC."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from openwrt_ap_i2_support import ed25519_b64  # noqa: E402

from scripts.openwrt_ap import enroll as en  # noqa: E402
from scripts.openwrt_ap import remote_commands as rc  # noqa: E402

LINE = f"ssh-ed25519 {ed25519_b64(2)} home-infra-wroclaw_01\n"
OTHER = f"ssh-ed25519 {ed25519_b64(8)} someone-else\n"


class LocalKeyTest(unittest.TestCase):
    def test_line_built_in_memory_with_fixed_comment(self):
        b64, line = en.enrollment_line(f"ssh-ed25519 {ed25519_b64(2)} any-comment\n".encode(),
                                       "home-infra-wroclaw_01")
        self.assertEqual(line.decode(), LINE)

    def test_rejections(self):
        for data in (b"", f"ssh-rsa {ed25519_b64()}\n".encode(),
                     f'command="x" ssh-ed25519 {ed25519_b64()}\n'.encode(),
                     (LINE + LINE).encode(), f"ssh-ed25519 {ed25519_b64()[:-4]}\n".encode(),
                     LINE.replace("\n", "\r\n").encode(), "ssh-ed25519 é\n".encode()):
            with self.subTest(data=data[:15]), self.assertRaises(en.EnrollError):
                en.enrollment_line(data, "home-infra-wroclaw_01")

    def test_public_key_file_checks(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "k.pub"
            p.write_text(LINE)
            os.chmod(p, 0o666)
            with self.assertRaises(en.EnrollError):
                en.read_public_key(p)
            os.chmod(p, 0o644)
            self.assertEqual(en.read_public_key(p), LINE.encode())
            (Path(d) / "l.pub").symlink_to(p)
            with self.assertRaises(en.EnrollError):
                en.read_public_key(Path(d) / "l.pub")


class InterpretTest(unittest.TestCase):
    def test_mapping(self):
        E = en.EnrollOutcome
        cases = {b"ENROLL_COMMITTING\nENROLL_ADDED\n": E.ADDED,
                 b"ENROLL_COMMITTING\nENROLL_COMMITTED_SYNC_FAILED\n": E.ENROLLED_UNVERIFIED,
                 b"ENROLL_COMMITTING\nENROLL_FAILED\n": E.INDETERMINATE,
                 b"ENROLL_COMMITTING\n": E.INDETERMINATE,
                 b"ENROLL_PRESENT\n": E.ALREADY_PRESENT, b"ENROLL_BUSY\n": E.BUSY,
                 b"ENROLL_RESIDUE\n": E.RESIDUE, b"ENROLL_UNSAFE\n": E.UNSAFE,
                 b"ENROLL_UNSUPPORTED\n": E.UNSUPPORTED, b"ENROLL_FAILED\n": E.FAILED,
                 b"": E.INDETERMINATE, b"garbage\n": E.INDETERMINATE,
                 b"ENROLL_FAILED\nENROLL_ADDED\n": E.INDETERMINATE}
        for out, exp in cases.items():
            with self.subTest(out=out):
                self.assertIs(en.interpret(out), exp)

    def test_post_commit_texts_never_claim_unchanged(self):
        for o in (en.EnrollOutcome.INDETERMINATE, en.EnrollOutcome.ENROLLED_UNVERIFIED):
            self.assertNotIn("untouched", o.text)
        self.assertEqual(en.EnrollOutcome.INDETERMINATE.exit_code, 11)


class ScriptTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.d = self.root / "dropbear"
        self.d.mkdir(mode=0o700)
        self.ak = self.d / "authorized_keys"
        self.lock = self.root / "enroll.lock"

    def tearDown(self):
        self.tmp.cleanup()

    def run_script(self, line=LINE, before_recheck=None):
        """``before_recheck``: shell commands run by a fake ``chmod`` on PATH. ``chmod 600``
        is the step immediately before the pre-replacement recheck, so this simulates a
        concurrent change of the original between copy and replacement."""
        path = "/usr/bin:/bin"
        if before_recheck is not None:
            fake = self.root / "fakebin"
            fake.mkdir()
            (fake / "chmod").write_text(f"#!/bin/sh\n{before_recheck}\nexec /bin/chmod \"$@\"\n")
            os.chmod(fake / "chmod", 0o700)
            path = f"{fake}:{path}"
        script = rc.enroll_script(str(self.d), str(self.lock), os.getuid())
        r = subprocess.run(["/bin/sh", "-c", script], input=line.encode(), capture_output=True,
                           timeout=30, env={"PATH": path, "LC_ALL": "C"})
        return r.stdout.decode().split()

    def assert_refused_before_commit(self, out):
        self.assertEqual(out, ["ENROLL_FAILED"])               # never COMMITTING
        self.assertFalse((self.d / "authorized_keys.home-infra.tmp").exists())
        self.assertFalse(self.lock.exists())

    def test_original_disappears_before_replacement(self):
        """F5: the original existed at validation and is removed before replacement."""
        self.write(OTHER.encode())
        out = self.run_script(before_recheck=f"rm -f '{self.ak}'")
        self.assert_refused_before_commit(out)
        self.assertFalse(self.ak.exists())                     # not recreated by us

    def test_original_appears_before_replacement(self):
        """F5: no original at validation; a file appears before replacement."""
        out = self.run_script(before_recheck=f"printf 'x\\n' > '{self.ak}'")
        self.assert_refused_before_commit(out)
        self.assertEqual(self.ak.read_bytes(), b"x\n")         # foreign file left untouched

    def test_original_replaced_by_symlink_before_replacement(self):
        self.write(OTHER.encode())
        target = self.root / "elsewhere"
        target.write_text(OTHER)
        out = self.run_script(before_recheck=f"rm -f '{self.ak}'; ln -s '{target}' '{self.ak}'")
        self.assertEqual(out, ["ENROLL_UNSAFE"])
        self.assertTrue(self.ak.is_symlink())
        self.assertEqual(target.read_text(), OTHER)

    def test_original_content_changed_before_replacement(self):
        self.write(OTHER.encode())
        out = self.run_script(before_recheck=f"printf 'ssh-ed25519 QUFB x\\n' > '{self.ak}'")
        self.assert_refused_before_commit(out)

    def test_unchanged_original_with_fake_chmod_still_added(self):
        # control: the PATH hook alone changes nothing
        self.write(OTHER.encode())
        self.assertEqual(self.run_script(before_recheck=":"), ["ENROLL_COMMITTING", "ENROLL_ADDED"])
        self.assertEqual(self.ak.read_bytes(), OTHER.encode() + LINE.encode())

    def write(self, data: bytes, mode=0o600):
        self.ak.write_bytes(data)
        os.chmod(self.ak, mode)

    def test_added_to_missing_file(self):
        self.assertEqual(self.run_script(), ["ENROLL_COMMITTING", "ENROLL_ADDED"])
        self.assertEqual(self.ak.read_text(), LINE)
        self.assertEqual(self.ak.stat().st_mode & 0o777, 0o600)
        self.assertFalse(self.lock.exists())
        self.assertEqual(sorted(os.listdir(self.d)), ["authorized_keys"])

    def test_existing_bytes_preserved_and_missing_newline_handled(self):
        self.write(b"# synthetic comment\n" + OTHER.rstrip("\n").encode())
        self.assertEqual(self.run_script(), ["ENROLL_COMMITTING", "ENROLL_ADDED"])
        self.assertEqual(self.ak.read_bytes(),
                         b"# synthetic comment\n" + OTHER.encode() + LINE.encode())

    def test_already_present_with_other_comment(self):
        self.write(f"ssh-ed25519 {ed25519_b64(2)} old-comment\n".encode())
        before = self.ak.read_bytes()
        self.assertEqual(self.run_script(), ["ENROLL_PRESENT"])
        self.assertEqual(self.ak.read_bytes(), before)

    def test_options_line_unsupported(self):
        self.write(f'no-pty,command="/bin/true" {OTHER}'.encode())
        before = self.ak.read_bytes()
        self.assertEqual(self.run_script(), ["ENROLL_UNSUPPORTED"])
        self.assertEqual(self.ak.read_bytes(), before)

    def test_crlf_unsupported(self):
        self.write(OTHER.replace("\n", "\r\n").encode())
        self.assertEqual(self.run_script(), ["ENROLL_UNSUPPORTED"])

    def test_symlink_unsafe(self):
        target = self.root / "real"
        target.write_text(OTHER)
        os.chmod(target, 0o600)
        self.ak.symlink_to(target)
        self.assertEqual(self.run_script(), ["ENROLL_UNSAFE"])
        self.assertEqual(target.read_text(), OTHER)

    def test_group_writable_unsafe_even_if_present(self):
        self.write(LINE.encode(), mode=0o620)
        self.assertEqual(self.run_script(), ["ENROLL_UNSAFE"])

    def test_residue_never_removed(self):
        tmp = self.d / "authorized_keys.home-infra.tmp"
        tmp.write_text("residue\n")
        self.assertEqual(self.run_script(), ["ENROLL_RESIDUE"])
        self.assertTrue(tmp.exists())

    def test_held_lock_busy_and_not_removed(self):
        self.lock.mkdir()
        (self.lock / "pid").write_text("1\n")
        self.assertEqual(self.run_script(), ["ENROLL_BUSY"])
        self.assertTrue((self.lock / "pid").exists())

    def test_unreadable_original_fails_untouched(self):
        if os.geteuid() == 0:
            self.skipTest("root can read anything")
        self.write(OTHER.encode(), mode=0o200)
        self.assertEqual(self.run_script(), ["ENROLL_FAILED"])
        os.chmod(self.ak, 0o600)
        self.assertEqual(self.ak.read_text(), OTHER)
        self.assertFalse((self.d / "authorized_keys.home-infra.tmp").exists())

    def test_bad_input_line(self):
        for line in ("", "ssh-rsa QUFB home-infra-x\n", f"ssh-ed25519 {ed25519_b64()}\n"):
            with self.subTest(line=line[:12]):
                self.assertEqual(self.run_script(line), ["ENROLL_FAILED"])
        self.assertFalse(self.ak.exists())


if __name__ == "__main__":
    unittest.main()
