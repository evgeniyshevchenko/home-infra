"""Paths, controller settings and the tool-local trust store (I2-R3, I2-R11, I2-C4).
All keys, hosts and files are SYNTHETIC and live in a temporary home directory."""

import base64
import hashlib
import hmac
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from openwrt_ap_i2_support import (REPO_ROOT, ed25519_b64, ed25519_blob, install_trust,  # noqa: E402
                                   temp_home)

from scripts.openwrt_ap import controller as ctl  # noqa: E402
from scripts.openwrt_ap import model as m  # noqa: E402
from scripts.openwrt_ap import paths, trust  # noqa: E402

SITE, DEV = "wroclaw_01", "xiaomi_01"


def state_dir(home: Path) -> Path:
    return home / ".local" / "state" / "home-infra" / SITE / DEV


class PathsTest(unittest.TestCase):
    def test_creates_0700_chain_and_reads_back(self):
        with temp_home() as home:
            self.assertIsNone(paths.open_state_dir(SITE, DEV, create=False, home=home))
            self.assertFalse((home / ".local").exists())  # read-only open creates nothing
            fd = paths.open_state_dir(SITE, DEV, create=True, home=home)
            paths.write_new_at(fd, "x", b"data")
            self.assertEqual(paths.read_private_at(fd, "x", 100), b"data")
            os.close(fd)
            for p in (home / ".local/state/home-infra", home / ".local/state/home-infra" / SITE,
                      state_dir(home)):
                self.assertEqual(p.stat().st_mode & 0o777, 0o700)
            self.assertEqual((state_dir(home) / "x").stat().st_mode & 0o777, 0o600)

    def test_symlinked_component_refused(self):
        with temp_home() as home:
            real = home / "elsewhere"
            real.mkdir(mode=0o700)
            (home / ".local").symlink_to(real)
            with self.assertRaises(paths.PathSafetyError):
                paths.open_state_dir(SITE, DEV, create=True, home=home)

    def test_wrong_mode_not_repaired(self):
        with temp_home() as home:
            fd = paths.open_state_dir(SITE, DEV, create=True, home=home)
            os.close(fd)
            os.chmod(state_dir(home), 0o755)
            with self.assertRaises(paths.PathSafetyError):
                paths.open_state_dir(SITE, DEV, create=False, home=home)
            self.assertEqual(state_dir(home).stat().st_mode & 0o777, 0o755)

    def test_group_writable_home_refused(self):
        with temp_home() as home:
            os.chmod(home, 0o770)
            with self.assertRaises(paths.PathSafetyError):
                paths.open_state_dir(SITE, DEV, create=True, home=home)

    def test_exclusive_create_and_no_overwrite(self):
        with temp_home() as home:
            fd = paths.open_state_dir(SITE, DEV, create=True, home=home)
            paths.write_new_at(fd, "a", b"1")
            with self.assertRaises(paths.PathSafetyError):
                paths.write_new_at(fd, "a", b"2")
            paths.write_new_at(fd, "b", b"2")
            with self.assertRaises(paths.PathSafetyError):
                paths.publish_at(fd, "b", "a")
            self.assertEqual(paths.read_private_at(fd, "a", 10), b"1")
            os.symlink("/etc/hosts", "s", dir_fd=fd)
            with self.assertRaises(paths.PathSafetyError):
                paths.read_private_at(fd, "s", 10)
            os.close(fd)

    def test_file_mode_and_cap(self):
        with temp_home() as home:
            fd = paths.open_state_dir(SITE, DEV, create=True, home=home)
            paths.write_new_at(fd, "a", b"12345")
            with self.assertRaises(paths.PathSafetyError):
                paths.read_private_at(fd, "a", 3)
            os.chmod(state_dir(home) / "a", 0o644)
            with self.assertRaises(paths.PathSafetyError):
                paths.read_private_at(fd, "a", 10)
            os.close(fd)


class ControllerTest(unittest.TestCase):
    def test_repo_controller_file(self):
        c = ctl.load_controller(REPO_ROOT, SITE, DEV)
        self.assertEqual((c.admin_identity, c.admin_key_type, c.key_comment),
                         ("~/.ssh/home_infra_wroclaw_01", "ssh-ed25519", "home-infra-wroclaw_01"))

    def test_rejections(self):
        base = {"schema": 1, "site": SITE, "device": DEV,
                "admin_identity": "~/.ssh/home_infra_wroclaw_01", "admin_key_type": "ssh-ed25519"}
        for change in ({"schema": 2}, {"site": "x_01"}, {"device": "xiaomi_02"},
                       {"admin_identity": "/etc/passwd"}, {"admin_identity": "~/.ssh/../x"},
                       {"admin_identity": "~/x"}, {"admin_key_type": "ssh-rsa"}, {"extra": 1}):
            with self.subTest(change=change), self.assertRaises(m.ConfigError):
                ctl.build_controller({**base, **change}, SITE, DEV)
        with self.assertRaises(m.ConfigError):
            ctl.load_controller(REPO_ROOT, SITE, "xiaomi_02")

    def test_controller_does_not_affect_desired_hash(self):
        site = REPO_ROOT / "sites" / SITE / "network" / "openwrt-ap.toml"
        dev = REPO_ROOT / "sites" / SITE / "network" / DEV / "desired" / "ap.toml"
        model = m.load_model(site, dev, SITE, DEV)
        self.assertEqual(m.desired_sha256(model),
                         "811968c89ed7c4eae0667619ad1b79bc5e22e4b30a1ed8631bb1b030157cc740")
        self.assertEqual(m.SCHEMA_VERSION, 1)

    def test_identity_metadata_checks(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "id"
            with self.assertRaises(m.ConfigError):
                ctl.check_identity_file(p)
            p.write_text("SYNTHETIC PLACEHOLDER\n")
            os.chmod(p, 0o644)
            with self.assertRaises(m.ConfigError):
                ctl.check_identity_file(p)
            os.chmod(p, 0o600)
            ctl.check_identity_file(p)


class KeyBlobTest(unittest.TestCase):
    def test_strict_decode(self):
        self.assertEqual(trust.decode_key("ssh-ed25519", ed25519_b64()), ed25519_blob())
        bad = [base64.b64encode(ed25519_blob()[:-1]).decode(),          # short key
               base64.b64encode(ed25519_blob() + b"\0").decode(),       # trailing bytes
               base64.b64encode(b"\0\0\0\x07ssh-rsa" + ed25519_blob()[15:]).decode(),
               "not base64!", ed25519_b64() + "="]
        for b in bad:
            with self.subTest(b=b[:12]), self.assertRaises(trust.TrustError):
                trust.decode_key("ssh-ed25519", b)
        with self.assertRaises(trust.TrustError):
            trust.decode_key("ssh-rsa", ed25519_b64())


class CandidateTest(unittest.TestCase):
    def test_plain_and_hashed_entries(self):
        data = f"192.168.1.1 ssh-ed25519 {ed25519_b64()}\n10.0.0.9 ssh-ed25519 {ed25519_b64(9)}\n"
        c, others = trust.candidates(data.encode(), "192.168.1.1")
        self.assertEqual([x.key_b64 for x in c], [ed25519_b64()])
        salt = b"synthetic-salt-0000"
        digest = hmac.new(salt, b"192.168.1.1", hashlib.sha1).digest()
        hashed = f"|1|{base64.b64encode(salt).decode()}|{base64.b64encode(digest).decode()}"
        c, _ = trust.candidates(f"{hashed} ssh-ed25519 {ed25519_b64(3)}\n".encode(), "192.168.1.1")
        self.assertEqual(len(c), 1)
        c, others = trust.candidates(f"192.168.1.1 ssh-rsa QUFB\n".encode(), "192.168.1.1")
        self.assertEqual((len(c), others), (0, 1))

    def test_wildcards_and_markers_refused(self):
        for line in (f"192.168.1.* ssh-ed25519 {ed25519_b64()}",
                     f"!192.168.1.1 ssh-ed25519 {ed25519_b64()}",
                     f"@cert-authority 192.168.1.1 ssh-ed25519 {ed25519_b64()}"):
            with self.subTest(line=line[:20]), self.assertRaises(trust.TrustError):
                trust.candidates((line + "\n").encode(), "192.168.1.1")

    def test_repr_hides_key(self):
        c = trust.Candidate("ssh-ed25519", ed25519_b64())
        self.assertNotIn(ed25519_b64(), repr(c))


class TrustStoreTest(unittest.TestCase):
    def test_absent_import_consistent(self):
        with temp_home() as home:
            self.assertIs(trust.inspect(SITE, DEV, home).state, trust.State.ABSENT)
            self.assertFalse((home / ".local").exists())
            install_trust(home)
            s = trust.inspect(SITE, DEV, home)
            self.assertIs(s.state, trust.State.CONSISTENT)
            kh = (state_dir(home) / "known_hosts").read_text()
            self.assertEqual(kh, f"xiaomi_01.wroclaw_01.home-infra ssh-ed25519 {ed25519_b64()}\n")
            self.assertNotIn(ed25519_b64(), repr(s))

    def test_same_key_already_trusted_different_key_refused(self):
        with temp_home() as home:
            install_trust(home)
            r = trust.import_key(SITE, DEV, trust.Candidate("ssh-ed25519", ed25519_b64()), home=home)
            self.assertIs(r, trust.ImportResult.ALREADY_TRUSTED)
            with self.assertRaises(trust.TrustError):
                trust.import_key(SITE, DEV, trust.Candidate("ssh-ed25519", ed25519_b64(5)), home=home)
            self.assertIs(trust.inspect(SITE, DEV, home).state, trust.State.CONSISTENT)

    def test_inconsistencies_detected_never_repaired(self):
        cases = {
            "residue": lambda d: (d / "known_hosts.new").write_text("x") or os.chmod(d / "known_hosts.new", 0o600),
            "lock": lambda d: (d / "trust-import.lock").write_text("1"),
            "missing": lambda d: (d / "known_hosts").unlink(),
            "mismatch": lambda d: (d / "known_hosts").write_text(
                f"xiaomi_01.wroclaw_01.home-infra ssh-ed25519 {ed25519_b64(7)}\n"),
            "mode": lambda d: os.chmod(d / "trust.json", 0o644),
        }
        for name, damage in cases.items():
            with self.subTest(case=name), temp_home() as home:
                install_trust(home)
                damage(state_dir(home))
                before = sorted(os.listdir(state_dir(home)))
                self.assertIs(trust.inspect(SITE, DEV, home).state, trust.State.INCONSISTENT)
                with self.assertRaises(trust.TrustError):
                    trust.require(SITE, DEV, home)
                with self.assertRaises((trust.TrustError, paths.PathSafetyError)):
                    trust.import_key(SITE, DEV, trust.Candidate("ssh-ed25519", ed25519_b64()), home=home)
                self.assertEqual(sorted(os.listdir(state_dir(home))), before)

    def test_held_lock_refuses_and_is_not_removed(self):
        with temp_home() as home:
            fd = paths.open_state_dir(SITE, DEV, create=True, home=home)
            paths.write_new_at(fd, trust.LOCK, b"999\n")
            os.close(fd)
            with self.assertRaises(trust.TrustError):
                install_trust(home)
            self.assertTrue((state_dir(home) / trust.LOCK).exists())

    def test_owner_file_checks(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "kh"
            p.write_text("x\n")
            os.chmod(p, 0o666)
            with self.assertRaises(trust.TrustError):
                trust.read_owner_file(str(p))
            with self.assertRaises(trust.TrustError):
                trust.read_owner_file("relative/path")


if __name__ == "__main__":
    unittest.main()
