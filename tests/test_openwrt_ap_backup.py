"""Backup sets (I2-R9, I2-C7) and local package manifests (I2-R10). SYNTHETIC data only.
The fixed backup scripts run LOCALLY with /bin/sh against a temporary directory, with tiny
fake ``sysupgrade``/``sha256sum`` helpers on PATH; no device and no real backup is used."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from openwrt_ap_i2_support import (agent_environ, FakeRunner, device_outputs, install_identity,  # noqa: E402
                                   install_trust, ok, temp_home)

from scripts.openwrt_ap import backup as bk  # noqa: E402
from scripts.openwrt_ap import observe as ob  # noqa: E402
from scripts.openwrt_ap import packages as pk  # noqa: E402
from scripts.openwrt_ap import remote_commands as rc  # noqa: E402
from scripts.openwrt_ap import transport as tp  # noqa: E402
from scripts.openwrt_ap.runner import Outcome, Result  # noqa: E402

ARCHIVE = b"SYNTHETIC-ARCHIVE-BYTES-" * 40
SHA = hashlib.sha256(ARCHIVE).hexdigest()
CREATED = (f"LIST /etc/config/network\nLIST /etc/dropbear/dropbear_ed25519_host_key\n"
           f"LIST /etc/sysupgrade.conf\nSIZE {len(ARCHIVE)}\n"
           f"SHA256 {SHA}\nBACKUP_CREATED\n").encode()


def observation(**changes):
    out = device_outputs()
    out.update(changes)
    return ob.observe(lambda k: out[k])


def make_session(home, responses):
    install_trust(home)
    priv = install_identity(home)
    return tp.Session(site="wroclaw_01", device="xiaomi_01",
                      endpoint=tp.Endpoint("recovery", "192.168.1.1"),
                      runner=FakeRunner(responses=responses), home=home, identity=str(priv),
                      environ=agent_environ())


def backup_dir(home):
    return home / "Downloads" / "xiaomi_01" / "config-backups"


class BackupCreateTest(unittest.TestCase):
    def setUp(self):
        # the mutation guard is process-global; isolate each test (main() resets it per run)
        tp.GUARD.reset()
        self.addCleanup(tp.GUARD.reset)

    def setUp(self):
        tp.GUARD.reset()

    def test_complete_set_and_cleanup(self):
        with temp_home() as home:
            (home / "Downloads" / "xiaomi_01").mkdir(parents=True, mode=0o700)
            os.chmod(home / "Downloads", 0o700)
            stock = home / "Downloads" / "xiaomi_01" / "stock-firmware.backup-synthetic"
            stock.write_bytes(b"untouched")
            s = make_session(home, {"backup_create": CREATED, "backup_stream": ARCHIVE,
                                    "backup_remove": b"REMOVED\n"})
            r = bk.create(s, observation(), device="xiaomi_01", home=home, now=1796000000)
            self.assertEqual((r.status, r.cleanup, r.exit_code), ("complete", "removed", 0))
            names = sorted(os.listdir(backup_dir(home)))
            self.assertEqual(len(names), 5)
            self.assertFalse(any(n.endswith(".partial") for n in names))
            for n in names:
                self.assertEqual((backup_dir(home) / n).stat().st_mode & 0o777, 0o600)
            rec = json.loads((backup_dir(home) / f"{r.stem}.complete.json").read_text())
            self.assertEqual((rec["transfer_integrity"], rec["archive_readability"], rec["restore"]),
                             ("PASS", "NOT VERIFIED", "NOT TESTED"))
            self.assertEqual(stock.read_bytes(), b"untouched")
            self.assertEqual(s.runner.calls[-1][2], f"{SHA}\n{len(ARCHIVE)}\n".encode())
            self.assertEqual(r.missing, ())
            self.assertTrue(bk.list_sets("xiaomi_01", home)[0][1].startswith("complete (local"))
            text = "\n".join(r.lines())
            for phrase in ("NOT VERIFIED", "NOT TESTED", "membership NOT VERIFIED"):
                self.assertIn(phrase, text)

    def test_cleanup_failure_keeps_set_complete(self):
        for resp, cleanup, code in ((b"REMOVE_FAILED\n", "failed", 9),
                                    (b"REMOVE_MISMATCH\n", "mismatch", 10),
                                    (Result(Outcome.TIMEOUT, None, b"", b"", True, True), "indeterminate", 11)):
            with self.subTest(cleanup=cleanup), temp_home() as home:
                s = make_session(home, {"backup_create": CREATED, "backup_stream": ARCHIVE,
                                        "backup_remove": resp})
                r = bk.create(s, observation(), device="xiaomi_01", home=home, now=1796000000)
                self.assertEqual((r.cleanup, r.exit_code), (cleanup, code))
                self.assertTrue(r.status.startswith("complete with"))
                self.assertTrue(bk.list_sets("xiaomi_01", home)[0][1].startswith("complete (local"))

    def test_coverage_missing_reported_set_still_complete(self):
        with temp_home() as home:
            created = CREATED.replace(b"LIST /etc/sysupgrade.conf\n", b"")
            s = make_session(home, {"backup_create": created, "backup_stream": ARCHIVE,
                                    "backup_remove": b"REMOVED\n"})
            r = bk.create(s, observation(), device="xiaomi_01", home=home, now=1796000000)
            self.assertEqual((r.status, r.missing, r.exit_code),
                             ("complete", ("/etc/sysupgrade.conf",), 10))
            self.assertIn("MISSING: /etc/sysupgrade.conf", "\n".join(r.lines()))

    def test_invalid_label_refused(self):
        with self.assertRaises(bk.BackupError):
            bk.stem_for("xiaomi_01", "Bad Label")

    def test_integrity_failure_writes_nothing_and_leaves_remote(self):
        with temp_home() as home:
            s = make_session(home, {"backup_create": CREATED, "backup_stream": ARCHIVE[:-1] + b"X"})
            with self.assertRaises(bk.BackupError) as cm:
                bk.create(s, observation(), device="xiaomi_01", home=home, now=1796000000)
            self.assertIn("integrity FAILED", cm.exception.category)
            self.assertEqual(os.listdir(backup_dir(home)), [])
            self.assertNotIn("backup_remove", s.runner.keys())

    def test_preconditions(self):
        with temp_home() as home:
            s = make_session(home, {})
            for obs in (observation(uci_changes=b"network.lan.proto='dhcp'\n"),
                        observation(txn=b"1\n"),
                        observation(residue=device_outputs()["residue"].replace(
                            f"{rc.BACKUP_ARCHIVE} 0".encode(), f"{rc.BACKUP_ARCHIVE} 1".encode()))):
                with self.assertRaises(bk.BackupError) as cm:
                    bk.create(s, obs, device="xiaomi_01", home=home)
                self.assertEqual(cm.exception.kind, tp.Kind.REFUSED)
            self.assertNotIn("backup_create", s.runner.keys())

    def test_create_outcomes(self):
        for out, kind in ((b"BACKUP_BUSY\n", tp.Kind.REFUSED), (b"BACKUP_FAILED\n", tp.Kind.REMOTE),
                          (b"", tp.Kind.INDETERMINATE), (b"LIST x\nBACKUP_CREATED\n", tp.Kind.INDETERMINATE)):
            with self.subTest(out=out), self.assertRaises(bk.BackupError) as cm:
                bk.parse_create(out)
            self.assertIs(cm.exception.kind, kind)

    def test_incomplete_set_reported(self):
        with temp_home() as home:
            d = backup_dir(home)
            d.mkdir(parents=True, mode=0o700)
            os.chmod(home / "Downloads", 0o700)
            os.chmod(home / "Downloads" / "xiaomi_01", 0o700)
            (d / "xiaomi_01-config-s0-20261207T000000Z.tar.gz.partial").write_bytes(b"x")
            self.assertEqual(bk.list_sets("xiaomi_01", home),
                             [("xiaomi_01-config-s0-20261207T000000Z", "incomplete")])


class BackupScriptTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        (self.bin / "sysupgrade").write_text(
            '#!/bin/sh\nif [ "$1" = -l ]; then echo /etc/config/network; exit 0; fi\n'
            'printf SYNTHETIC > "$2"\n')
        (self.bin / "sha256sum").write_text("#!/bin/sh\nexec shasum -a 256 \"$@\"\n")
        for f in self.bin.iterdir():
            os.chmod(f, 0o755)
        self.archive = self.root / "cfg.tar.gz"
        self.lock = self.root / "backup.lock"
        self.env = {"PATH": f"{self.bin}:/usr/bin:/bin", "LC_ALL": "C"}

    def tearDown(self):
        self.tmp.cleanup()

    def sh(self, script, stdin=b""):
        return subprocess.run(["/bin/sh", "-c", script], input=stdin, capture_output=True,
                              env=self.env, timeout=30).stdout.decode()

    def test_create_remove_cycle(self):
        out = self.sh(rc.backup_create_script(str(self.archive), str(self.lock), os.getuid()))
        size, sha, listed = bk.parse_create(out.encode())
        self.assertEqual((size, sha, listed), (9, hashlib.sha256(b"SYNTHETIC").hexdigest(),
                                               ("/etc/config/network",)))
        self.assertEqual(bk.parse_stat(self.sh(rc.backup_stat_script(str(self.archive), os.getuid()))
                                       .encode()), (9, sha))
        self.assertFalse(self.lock.exists())
        self.assertEqual(self.sh(rc.backup_create_script(str(self.archive), str(self.lock),
                                                         os.getuid())).strip(), "BACKUP_RESIDUE")
        remove = rc.backup_remove_script(str(self.archive), os.getuid())
        self.assertEqual(self.sh(remove, f"{'0' * 64}\n9\n".encode()).strip(), "REMOVE_MISMATCH")
        self.assertEqual(self.sh(remove, f"{sha}\n8\n".encode()).strip(), "REMOVE_MISMATCH")
        self.assertTrue(self.archive.exists())
        self.assertEqual(self.sh(remove, f"{sha}\n9\n".encode()).strip(), "REMOVED")
        self.assertFalse(self.archive.exists())
        self.assertEqual(self.sh(remove, f"{sha}\n9\n".encode()).strip(), "REMOVE_ABSENT")

    def test_symlink_never_streamed_or_removed(self):
        target = self.root / "other"
        target.write_bytes(b"SYNTHETIC")
        self.archive.symlink_to(target)
        sha = hashlib.sha256(b"SYNTHETIC").hexdigest()
        self.assertEqual(self.sh(rc.backup_remove_script(str(self.archive), os.getuid()),
                                 f"{sha}\n9\n".encode()).strip(), "REMOVE_MISMATCH")
        r = subprocess.run(["/bin/sh", "-c", rc.backup_stream_script(str(self.archive), os.getuid())],
                           capture_output=True, env=self.env, timeout=30)
        self.assertEqual((r.returncode, r.stdout), (3, b""))
        self.assertTrue(target.exists())

    def test_held_lock_busy(self):
        self.lock.mkdir()
        self.assertEqual(self.sh(rc.backup_create_script(str(self.archive), str(self.lock),
                                                         os.getuid())).strip(), "BACKUP_BUSY")
        self.assertTrue(self.lock.exists())


class PackageManifestTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name) / "pkgs"
        self.dir.mkdir(mode=0o700)
        (self.dir / "ip-bridge-6.0-r1.apk").write_bytes(b"SYNTHETIC APK 1")
        self.manifest = Path(self.tmp.name) / "manifest.json"
        self.kw = dict(release="25.12.6", target="qualcommax/ipq807x")

    def tearDown(self):
        self.tmp.cleanup()

    def test_create_and_verify(self):
        with self.assertRaises(pk.PackageError):
            pk.verify(self.dir, self.manifest, **self.kw)   # never creates a manifest
        self.assertFalse(self.manifest.exists())
        self.assertEqual(pk.create_manifest(self.dir, self.manifest, **self.kw), 1)
        self.assertEqual(self.manifest.stat().st_mode & 0o777, 0o600)
        self.assertEqual(pk.verify(self.dir, self.manifest, **self.kw), [])
        with self.assertRaises(pk.PackageError):
            pk.create_manifest(self.dir, self.manifest, **self.kw)   # never overwritten
        self.assertIn("local integrity only", self.manifest.read_text())

    def test_detects_changes(self):
        pk.create_manifest(self.dir, self.manifest, **self.kw)
        (self.dir / "ip-bridge-6.0-r1.apk").write_bytes(b"SYNTHETIC APK 2")
        (self.dir / "extra-1.0-r1.apk").write_bytes(b"x")
        problems = pk.verify(self.dir, self.manifest, **self.kw)
        self.assertEqual(len(problems), 2)
        self.assertTrue(pk.verify(self.dir, self.manifest, release="25.12.5",
                                  target="qualcommax/ipq807x"))

    def test_symlinks_and_other_files_refused(self):
        (self.dir / "link.apk").symlink_to(self.dir / "ip-bridge-6.0-r1.apk")
        with self.assertRaises(pk.PackageError):
            pk.create_manifest(self.dir, self.manifest, **self.kw)
        (self.dir / "link.apk").unlink()
        (self.dir / "notes.txt").write_text("x")
        with self.assertRaises(pk.PackageError):
            pk.create_manifest(self.dir, self.manifest, **self.kw)


if __name__ == "__main__":
    unittest.main()
