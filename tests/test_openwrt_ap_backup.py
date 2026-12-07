"""Backup sets (I2-R9, I2-C7) and local package manifests (I2-R10). SYNTHETIC data only.
The fixed backup scripts run LOCALLY with /bin/sh against a temporary directory, with tiny
fake ``sysupgrade``/``sha256sum`` helpers on PATH; no device and no real backup is used."""

import dataclasses
import gzip
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import tarfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from openwrt_ap_i2_support import (FAKE_SECRET, REPO_ROOT, S0_LISTING,  # noqa: E402
                                   S0_SYSUPGRADE_CONF, FakeRunner, agent_environ, archive_bytes,
                                   created_reply, device_outputs, install_identity,
                                   install_trust, ok, tar_bytes, temp_home)

from scripts.openwrt_ap import backup as bk  # noqa: E402
from scripts.openwrt_ap import model as m  # noqa: E402
from scripts.openwrt_ap import probes  # noqa: E402
from scripts.openwrt_ap import observe as ob  # noqa: E402
from scripts.openwrt_ap import packages as pk  # noqa: E402
from scripts.openwrt_ap import remote_commands as rc  # noqa: E402
from scripts.openwrt_ap import transport as tp  # noqa: E402
from scripts.openwrt_ap.runner import Outcome, Result  # noqa: E402

# I2.8 P5: a real (synthetic) tar.gz; the listing includes /etc/sysupgrade.conf here
LISTING = S0_LISTING + ("/etc/sysupgrade.conf",)
ARCHIVE = archive_bytes(LISTING)
SHA = hashlib.sha256(ARCHIVE).hexdigest()
CREATED = created_reply(ARCHIVE, LISTING)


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
            self.assertEqual((rec["version"], rec["transfer_integrity"], rec["restore"]),
                             (2, "PASS", "NOT TESTED"))
            self.assertTrue(rec["archive_readability"].startswith("PASS"))
            self.assertTrue(rec["archive_membership"].startswith("PASS"))
            self.assertEqual(stock.read_bytes(), b"untouched")
            self.assertEqual(s.runner.calls[-1][2], f"{SHA}\n{len(ARCHIVE)}\n".encode())
            self.assertEqual(r.missing, ())
            self.assertTrue(bk.list_sets("xiaomi_01", home)[0][1].startswith("complete (local"))
            text = "\n".join(r.lines())
            for phrase in ("transfer integrity: PASS", "archive readability: PASS",
                           "archive membership: PASS", "restore: NOT TESTED",
                           "/etc/sysupgrade.conf: listed"):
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
        """Without the S0 exception (no model given) the omission stays a deviation."""
        with temp_home() as home:
            created = CREATED.replace(b"LIST /etc/sysupgrade.conf\n", b"")
            s = make_session(home, {"backup_create": created, "backup_stream": ARCHIVE,
                                    "backup_remove": b"REMOVED\n"})
            r = bk.create(s, observation(), device="xiaomi_01", home=home, now=1796000000)
            self.assertEqual((r.status, r.missing, r.exit_code),
                             ("complete", ("/etc/sysupgrade.conf",), 10))
            self.assertIn("MISSING: /etc/sysupgrade.conf", "\n".join(r.lines()))
            self.assertIn("S0 exception not applicable (no model)", "\n".join(r.lines()))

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


# --------------------------------------------------------------------------- I2.8 P5

MODEL = m.load_model(REPO_ROOT / "sites/wroclaw_01/network/openwrt-ap.toml",
                     REPO_ROOT / "sites/wroclaw_01/network/xiaomi_01/desired/ap.toml",
                     "wroclaw_01", "xiaomi_01")
EXTRA = ("etc/uci-defaults/10_disable_services",)
MARKER_S1 = b"package ap_provision\n\nconfig state 'state'\n\toption stage 'S1'\n"


def gz(raw: bytes) -> bytes:
    return gzip.compress(raw, mtime=0)


class SysupgradeConfClassTest(unittest.TestCase):
    def test_classification(self):
        for text, cls in ((S0_SYSUPGRADE_CONF, "comments-only"), ("", "comments-only"),
                          ("\n  \n\t\n", "comments-only"), ("#x\n/etc/a.conf\n", "entries"),
                          ("/etc/openvpn/\n", "entries"), ("  # indented\n", "ambiguous"),
                          ("\t/etc/a.conf\n", "ambiguous")):
            with self.subTest(text=text):
                self.assertEqual(probes.sysupgrade_conf_class(text.encode()), cls)

    def test_exact_s0_content_and_observation(self):
        self.assertEqual(len(S0_SYSUPGRADE_CONF.encode()), 128)
        obs = observation()
        self.assertEqual(obs.state.sysupgrade_class, "comments-only")
        self.assertEqual(obs.state.sysupgrade, ())
        self.assertEqual(obs.state.sysupgrade_sha256,
                         hashlib.sha256(S0_SYSUPGRADE_CONF.encode()).hexdigest())
        self.assertNotIn(obs.state.sysupgrade_sha256, repr(obs.state))

    def test_unreadable_fails_the_observation(self):
        """An absent or unreadable file is never treated as empty: the probe fails."""
        out = device_outputs()

        def run(k):
            if k == "sysupgrade_conf":
                raise tp.TransportError(tp.Kind.REMOTE, "a read-only probe failed on the device")
            return out[k]
        with self.assertRaises(tp.TransportError):
            ob.observe(run)
        with self.assertRaises(Exception):
            probes.sysupgrade_conf_class(b"\xff\xfe binary")


class ArchiveValidationTest(unittest.TestCase):
    def test_valid_with_additional_members(self):
        c = bk.validate_archive(archive_bytes(extra=EXTRA))
        self.assertEqual((c.readable, c.category, c.member_count), (True, "PASS", 10))
        text, missing, extra = bk.membership(c, S0_LISTING, ())
        self.assertEqual((missing, extra), (0, 1))
        self.assertTrue(text.startswith("PASS"))

    def test_dot_slash_names_and_directories_normalized(self):
        raw = tar_bytes({"./etc/config/network": b"x"}, dirs=("./etc", "./etc/config"))
        c = bk.validate_archive(gz(raw))
        self.assertTrue(c.readable)
        self.assertEqual(bk.membership(c, ("/etc/config/network",), ())[1], 0)

    def test_corrupt_and_truncated(self):
        good = archive_bytes()
        flipped = bytearray(good)
        flipped[-6] ^= 0xFF                                  # CRC32 trailer
        raw = tar_bytes({"etc/config/network": b"abc"})
        cases = {
            "truncated gzip": good[:-20],
            "flipped CRC": bytes(flipped),
            "trailing data": good + b"garbage",
            "second gzip member": good + gz(b"\0" * 1024),
            "not gzip": raw,
            "empty": b"",
            "truncated tar body": gz(raw[:512 + 100]),
            # I2.8 P5 owner addition: a tar cut immediately after the final member, wrapped
            # in an otherwise valid gzip stream (no end-of-archive zero blocks)
            "no end-of-archive blocks": gz(raw[:1024]),
            "one zero block only": gz(raw[:1536]),
            "non-zero after the last member": gz(raw[:1024] + b"\0" * 1023 + b"X"),
            "garbage tar": gz(b"Z" * 2048),
        }
        for label, data in cases.items():
            with self.subTest(label):
                c = bk.validate_archive(data)
                self.assertFalse(c.readable)
                self.assertNotEqual(c.category, "PASS")
        self.assertIn("end-of-archive", bk.validate_archive(gz(raw[:1024])).category)
        self.assertTrue(bk.validate_archive(gz(raw[:2048])).readable)   # exactly two zero blocks

    def test_decompression_bomb_capped(self):
        with mock.patch.object(bk, "DECOMPRESSED_CAP", 64 * 1024):
            c = bk.validate_archive(gz(b"\0" * (256 * 1024)))
        self.assertEqual((c.readable, c.category), (False, "decompressed size above the cap"))

    def test_unsafe_paths_types_and_duplicates(self):
        for name in ("/etc/passwd", "../x", "etc/../x", "etc//x", "etc/./x", "etc/x\x01",
                     "etc\\x", "etc/é"):
            with self.subTest(name=name):
                c = bk.validate_archive(gz(tar_bytes({name: b"x"})))
                self.assertEqual((c.readable, c.category), (False, "unsafe member path"))
        for kind in (tarfile.FIFOTYPE, tarfile.CHRTYPE, tarfile.LNKTYPE):
            buf = io.BytesIO()
            with tarfile.open(fileobj=buf, mode="w", format=tarfile.USTAR_FORMAT) as tf:
                ti = tarfile.TarInfo("etc/node")
                ti.type = kind
                ti.linkname = "etc/config/network" if kind == tarfile.LNKTYPE else ""
                tf.addfile(ti)
            with self.subTest(kind=kind):
                self.assertEqual(bk.validate_archive(gz(buf.getvalue())).category,
                                 "unsafe member type")
        for files in ([("etc/config/network", b"a"), ("etc/config/network", b"b")],
                      [("etc/config/network", b"a"), ("./etc/config/network", b"b")]):
            with self.subTest(files=files):
                self.assertEqual(bk.validate_archive(gz(tar_bytes(files))).category,
                                 "duplicate member name (ambiguous)")

    def test_member_count_cap(self):
        with mock.patch.object(bk, "MEMBER_CAP", 3):
            self.assertEqual(bk.validate_archive(archive_bytes()).category,
                             "too many archive members")

    def test_missing_required_or_listed_members(self):
        c = bk.validate_archive(archive_bytes(S0_LISTING[1:]))
        req = bk.required_paths(observation(), S0_LISTING, True)
        text, missing, _ = bk.membership(c, S0_LISTING, req)
        self.assertEqual(missing, 1)
        self.assertIn("required missing: /etc/config/dhcp", text)
        # a listed path present only as a symlink or directory is not a regular-file member
        raw = tar_bytes({p.lstrip("/"): b"x" for p in S0_LISTING[1:]},
                        symlinks=(("etc/config/dhcp", "network"),))
        self.assertTrue(bk.membership(bk.validate_archive(gz(raw)), S0_LISTING, req)[0]
                        .startswith("FAILED"))

    def test_never_extracts(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(
                tarfile.TarFile, "extract", side_effect=AssertionError("extract")), \
                mock.patch.object(tarfile.TarFile, "extractall",
                                  side_effect=AssertionError("extractall")), \
                mock.patch.object(tarfile.TarFile, "extractfile",
                                  side_effect=AssertionError("extractfile")):
            cwd = os.getcwd()
            os.chdir(d)
            try:
                self.assertTrue(bk.validate_archive(archive_bytes(extra=EXTRA)).readable)
            finally:
                os.chdir(cwd)
            self.assertEqual(os.listdir(d), [])


class CoverageSemanticsTest(unittest.TestCase):
    """I2.8 P5: /etc/sysupgrade.conf coverage and the factory S0 exception."""

    def setUp(self):
        tp.GUARD.reset()
        self.addCleanup(tp.GUARD.reset)

    def run_backup(self, *, listing=S0_LISTING, data=None, obs=None, model=MODEL,
                   reread=None, home=None):
        data = data if data is not None else archive_bytes(
            tuple(p for p in listing), extra=EXTRA)
        responses = {"backup_create": created_reply(data, listing), "backup_stream": data,
                     "backup_remove": b"REMOVED\n"}
        if reread is not None:
            responses["sysupgrade_conf"] = reread
        with temp_home() as home:
            s = make_session(home, responses)
            r = bk.create(s, obs or observation(), device="xiaomi_01", home=home,
                          now=1796000000, model=model)
            names = sorted(os.listdir(backup_dir(home)))
            rec = json.loads((backup_dir(home) / f"{r.stem}.complete.json").read_text())
            return r, names, rec, s.runner.keys()

    def test_factory_s0_comments_only_omitted(self):
        r, names, rec, keys = self.run_backup()
        self.assertEqual((r.status, r.missing, r.exit_code), ("complete", (), 0))
        self.assertEqual(len(names), 5)
        self.assertEqual(keys.count("sysupgrade_conf"), 1)   # the read-only re-read
        text = "\n".join(r.lines())
        self.assertIn("/etc/sysupgrade.conf: not listed; S0 exception: verified comments-only, "
                      "unchanged during the backup, exact expected S0 structural match", text)
        for k in ("transfer_integrity", "archive_readability", "listing_coverage",
                  "archive_membership", "sysupgrade_conf", "restore"):
            self.assertIn(k, rec)
        self.assertEqual((rec["version"], rec["restore"]), (2, "NOT TESTED"))
        self.assertTrue(rec["archive_membership"].startswith("PASS"))
        self.assertIn("1 additional members", rec["archive_membership"])

    def assert_refused(self, why, **kw):
        r, names, rec, _ = self.run_backup(**kw)
        self.assertEqual((r.status, r.exit_code), ("complete", 10))
        self.assertIn("/etc/sysupgrade.conf", r.missing)
        self.assertEqual(len(names), 5)                       # the set is retained
        self.assertIn(f"S0 exception not applicable ({why}): REQUIRED", "\n".join(r.lines()))
        self.assertEqual(rec["coverage_required_missing"], list(r.missing))

    def test_active_entries_never_excepted(self):
        conf = (S0_SYSUPGRADE_CONF + "/etc/example.conf\n").encode()
        self.assert_refused("active entries present", obs=observation(sysupgrade_conf=conf),
                            reread=conf)

    def test_ambiguous_content(self):
        conf = b"  # indented comment\n"
        self.assert_refused("ambiguous content", obs=observation(sysupgrade_conf=conf),
                            reread=conf)

    def test_unknown_class_default(self):
        obs = observation()
        obs = dataclasses.replace(obs, state=dataclasses.replace(
            obs.state, sysupgrade_class="unknown", sysupgrade_sha256=""))
        self.assert_refused("content not verified", obs=obs)

    def test_reread_changed_or_failed(self):
        self.assert_refused("content changed or not re-read during the backup",
                            reread=b"## changed\n")
        self.assert_refused("content changed or not re-read during the backup",
                            reread=ok(b"", 1))

    def test_no_model(self):
        self.assert_refused("no model", model=None)

    def test_marker_absent_but_not_expected_s0(self):
        """Owner addition 1: no marker alone is not enough; the observation must match the
        documented expected S0 exactly on compared properties."""
        out = device_outputs()
        export = out["export_network"].replace(b"'192.168.1.1/24'", b"'192.168.1.2/24'")
        self.assert_refused("no exact match with the documented expected S0",
                            obs=observation(export_network=export))

    def test_marker_absent_but_reference_shape_differs(self):
        out = device_outputs()
        export = out["export_system"].replace(b"option log_size '128'", b"option log_size '64'")
        self.assertNotEqual(export, out["export_system"])
        r, _, _, _ = self.run_backup(obs=observation(export_system=export))
        self.assertEqual(r.exit_code, 10)
        self.assertIn("S0 exception not applicable (no exact", "\n".join(r.lines()))

    def test_later_stage_requires_conf_and_includes(self):
        obs = observation(export_marker=MARKER_S1)
        self.assert_refused("stage marker present", obs=obs)
        listing = S0_LISTING + ("/etc/sysupgrade.conf",)
        r, _, _, keys = self.run_backup(obs=obs, listing=listing)
        self.assertEqual(r.missing, ("/etc/sysctl.d/99-l2-ap.conf",))
        self.assertEqual(r.exit_code, 10)
        self.assertEqual(keys.count("sysupgrade_conf"), 0)    # no re-read with a marker
        listing += ("/etc/sysctl.d/99-l2-ap.conf",)
        r, _, _, _ = self.run_backup(obs=obs, listing=listing)
        self.assertEqual((r.missing, r.exit_code), ((), 0))
        self.assertIn("/etc/sysupgrade.conf: listed", "\n".join(r.lines()))

    def test_listed_conf_must_be_archived(self):
        listing = S0_LISTING + ("/etc/sysupgrade.conf",)
        r, names, rec, _ = self.run_backup(listing=listing,
                                           data=archive_bytes(S0_LISTING, extra=EXTRA))
        self.assertEqual((r.missing, r.exit_code, len(names)), ((), 10, 5))
        self.assertIn("required missing: /etc/sysupgrade.conf", rec["archive_membership"])

    def test_corrupt_archive_set_retained_cleanup_unchanged(self):
        data = gz(tar_bytes({"etc/config/network": b"x"})[:1024])
        r, names, rec, keys = self.run_backup(data=data)
        self.assertEqual((r.status, r.cleanup, r.exit_code, len(names)),
                         ("complete", "removed", 10, 5))
        self.assertTrue(rec["archive_readability"].startswith("FAILED (end-of-archive"))
        self.assertEqual(rec["archive_membership"], "NOT VERIFIED (archive unreadable)")
        self.assertIn("backup_remove", keys)

    def test_no_value_leakage(self):
        secret = FAKE_SECRET.encode()
        data = archive_bytes(S0_LISTING, extra=EXTRA, content=b"option key '" + secret + b"'\n")
        r, _, rec, _ = self.run_backup(data=data)
        dump = "\n".join(r.lines()) + json.dumps(rec)
        self.assertNotIn(FAKE_SECRET, dump)
        for name in EXTRA + ("etc/config/wireless", "/etc/passwd"):
            self.assertNotIn(name, dump)

    def test_status_reverifies_readability_and_keeps_v1_records(self):
        with temp_home() as home:
            s = make_session(home, {"backup_create": CREATED, "backup_stream": ARCHIVE,
                                    "backup_remove": b"REMOVED\n"})
            r = bk.create(s, observation(), device="xiaomi_01", home=home, now=1796000000,
                          model=MODEL)
            rec_path = backup_dir(home) / f"{r.stem}.complete.json"
            rec = json.loads(rec_path.read_text())
            rec["version"] = 1                           # a historical record shape
            for k in ("listing_coverage", "archive_membership", "sysupgrade_conf"):
                rec.pop(k)
            rec["archive_readability"] = "NOT VERIFIED"
            os.chmod(rec_path, 0o600)
            rec_path.unlink()
            rec_path.write_text(json.dumps(rec, sort_keys=True, indent=1) + "\n")
            os.chmod(rec_path, 0o600)
            before = rec_path.read_bytes()
            state = bk.list_sets("xiaomi_01", home)[0][1]
            self.assertIn("archive readability PASS (re-verified)", state)
            self.assertIn("membership NOT RE-VERIFIED; restore NOT TESTED", state)
            self.assertEqual(rec_path.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
