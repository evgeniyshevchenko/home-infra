"""End-to-end CLI tests of the I2 commands with the FakeRunner and a temporary home
(I2-R2, I2-C1, I2-C2, I2-C5, I2-R7, I2-R8, I2-R12). Nothing is executed or contacted; all
keys, hosts and device outputs are SYNTHETIC."""

import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from openwrt_ap_i2_support import (BASE, FAKE_SECRET, IFCONFIG_ISOLATED, NETSTAT4_ISOLATED,  # noqa: E402
                                   REPO_ROOT, S0_LISTING, FakeRunner, Typist, archive_bytes,
                                   created_reply, device_outputs, ed25519_b64,
                                   install_identity, install_trust, local_facts, ok, run_cli,
                                   temp_home)

from scripts.openwrt_ap import binding as bd  # noqa: E402
from scripts.openwrt_ap import stages as st  # noqa: E402
from scripts.openwrt_ap import transport as tp  # noqa: E402
from scripts.openwrt_ap.runner import Outcome, Result  # noqa: E402

REC = ["--endpoint", "recovery", "--owner-confirms-cabling"]
LABEL = ["--label", "s0-test"]
COVERED = "LIST /etc/config/network\nLIST /etc/dropbear/authorized_keys\nLIST /etc/sysupgrade.conf\n"
DENIED = ok(b"", 255, b"root@192.168.1.1: Permission denied (publickey,password).\r\n")
SPEC = st.reference_s0_baseline({"radio0": "2g", "radio1": "5g", "radio2": "2g"})

# Explicit baseline state for test isolation (I2.9). The real APPROVED_S0 is never modified.
# - PRE_APPROVAL: the state before I2.9 (no approved baseline) for tests of that path.
# - BINDING_VALID: a valid local binding for tests whose subject is not the binding gate
#   (backup, interrupts, confirmation); the real APPROVED_S0 stays in effect, and the binding
#   gate itself is covered by ApprovedBaselineFlowTest.
PRE_APPROVAL = mock.patch.object(st, "APPROVED_S0", ())


def _binding_valid(*_args, **_kwargs):
    return bd.BindingStatus(bd.BindingState.VALID)


BINDING_VALID = mock.patch.object(bd, "check", new=_binding_valid)


def tree(path: Path) -> dict:
    out = {}
    for root, dirs, files in os.walk(path):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
        for n in dirs + files:
            p = Path(root) / n
            st_ = os.lstat(p)
            data = p.read_bytes() if p.is_file() and not p.is_symlink() else b""
            out[str(p.relative_to(path))] = (st_.st_mode, hashlib.sha256(data).hexdigest())
    return out


class Env:
    def __init__(self, test, trusted=True, identity=True):
        self.cm = temp_home()
        self.home = self.cm.__enter__()
        test.addCleanup(self.cm.__exit__, None, None, None)
        if trusted:
            install_trust(self.home)
        if identity:
            install_identity(self.home)

    def run(self, argv, runner=None, confirm=None, **responses):
        """``confirm`` None = the real terminal confirmer (stdin is not a TTY under the test
        runner, so mutating commands refuse); default for mutating tests: Typist()."""
        r = runner or FakeRunner(responses=responses)
        code, out, err = run_cli(BASE + argv, runner=r, home=self.home, confirm=confirm)
        return code, out, err, r


class BootstrapTest(unittest.TestCase):
    def test_localnet_p1_scoped_tunnel_routes(self):
        """I2.8 finding P1: macOS scoped utun defaults with IPv6 disabled pass, reported."""
        from openwrt_ap_i2_support import IFCONFIG_P1, NETSTAT6_P1
        e = Env(self, trusted=False, identity=False)
        r = FakeRunner(local=local_facts(net6=NETSTAT6_P1, ifc=IFCONFIG_P1))
        code, out, err, _ = e.run(["localnet"] + REC, runner=r)
        self.assertEqual(code, 0, out + err)
        self.assertIn("[PASS] L-NO-DEFAULT6", out)
        self.assertIn("NOTE L-NO-DEFAULT6 exception", out)
        self.assertIn("/sbin/route inet6", r.keys())

    def test_localnet_and_trust_status_need_nothing(self):
        e = Env(self, trusted=False, identity=False)
        self.assertEqual(e.run(["localnet"] + REC)[0], 0)
        code, out, _, _ = e.run(["localnet", "--endpoint", "recovery"])
        self.assertEqual(code, 3)
        self.assertIn("NOT CONFIRMED", out)
        self.assertEqual(e.run(["trust", "show"])[0], 3)

    def test_trust_import_confirmation(self):
        e = Env(self, trusted=False, identity=False)
        kh = e.home / "owner_known_hosts"
        kh.write_text(f"192.168.1.1 ssh-ed25519 {ed25519_b64(4)}\n10.0.0.1 ssh-ed25519 {ed25519_b64(5)}\n")
        os.chmod(kh, 0o600)
        argv = ["trust", "import", "--endpoint", "recovery", "--from", str(kh)]
        code, out, err, _ = e.run(argv)
        self.assertEqual(code, 3)
        self.assertIn("--confirm required", err)
        code, out, err, _ = e.run(argv + ["--confirm"])          # no terminal
        self.assertEqual(code, 3)
        self.assertIn("interactive terminal", err)
        code, out, err, _ = e.run(argv + ["--confirm"], confirm=Typist(correct=False))
        self.assertEqual(code, 3)
        self.assertFalse((e.home / ".local").exists())
        typist = Typist()
        code, out, err, _ = e.run(argv + ["--confirm"], confirm=typist)
        self.assertEqual(code, 0, err)
        summary, phrase = typist.prompts[0]
        fp = [ln for ln in summary if "host key:" in ln][0].split()[-1]
        self.assertEqual(phrase, f"trust xiaomi_01 {fp[-8:]}")
        self.assertNotIn(ed25519_b64(4), "\n".join(summary) + out)
        self.assertEqual(e.run(["trust", "show"])[0], 0)
        code, out, _, _ = e.run(argv + ["--confirm"], confirm=Typist())
        self.assertEqual(code, 0)
        self.assertIn("already-trusted", out)

    def test_device_commands_require_trust(self):
        e = Env(self, trusted=False)
        code, _, err, r = e.run(["verify-key"] + REC)
        self.assertEqual(code, 6)
        self.assertFalse([k for k in r.keys() if k in ("noop", "ssh-G")])

    def test_localnet_failure_blocks_connection(self):
        e = Env(self)
        net4 = NETSTAT4_ISOLATED + b"default            192.168.0.1        UGScg                 en0\n"
        r = FakeRunner(local=local_facts(net4=net4))
        code, out, err, _ = e.run(["verify-key"] + REC, runner=r)
        self.assertEqual(code, 3)
        self.assertNotIn("noop", r.keys())
        code, _, _, r = e.run(["verify-key", "--endpoint", "recovery"])
        self.assertEqual(code, 3)
        self.assertNotIn("noop", r.keys())

    def test_management_endpoint_not_authorized_for_connections(self):
        e = Env(self)
        code, _, err, r = e.run(["observe", "--endpoint", "management"])
        self.assertEqual(code, 3)
        self.assertIn("not authorized in I2", err)
        self.assertFalse([k for k in r.keys() if not k.startswith("/")])

    def test_key_only_commands_need_agent_probe_does_not(self):
        """P2: without a valid agent socket, key-only commands refuse (exit 3) before any
        connection, with a fixed message; the credential-free probe still works."""
        from openwrt_ap_i2_support import NO_AGENT
        e = Env(self)
        for argv in (["verify-key"] + REC, ["preflight"] + REC, ["observe"] + REC):
            with self.subTest(argv=argv[0]):
                r = FakeRunner()
                code, out, err = run_cli(BASE + argv, runner=r, home=e.home, environ=NO_AGENT)
                self.assertEqual(code, 3, out + err)
                self.assertIn("SSH agent required for key-only access is not available", err)
                self.assertIn("ssh-add", err)
                self.assertFalse([k for k in r.keys() if not k.startswith("/")])
        r = FakeRunner()
        code, out, _ = run_cli(BASE + ["auth-methods"] + REC, runner=r, home=e.home,
                               environ=NO_AGENT)
        self.assertEqual(code, 0)
        self.assertIn("publickey, password", out)

    def test_auth_methods(self):
        e = Env(self)
        code, out, _, r = e.run(["auth-methods"] + REC)
        self.assertEqual(code, 0)
        self.assertIn("publickey, password", out)
        self.assertEqual(r.keys().count("probe"), 1)
        self.assertNotIn("noop", r.keys())
        self.assertEqual(e.run(["auth-methods"] + REC, probe=ok(b""))[0], 10)

    @PRE_APPROVAL
    def test_initial_preflight_observe_propose_without_baseline(self):
        e = Env(self)
        code, out, err, _ = e.run(["preflight"] + REC)
        self.assertEqual(code, 0, err)
        self.assertIn("approved S0 baseline: NONE", out)
        code, out, err, _ = e.run(["observe"] + REC)
        self.assertEqual(code, 0, err)
        self.assertIn("ELIGIBLE", out)
        code, out, err, _ = e.run(["baseline", "propose"] + REC)
        self.assertEqual(code, 0, err)
        self.assertIn("NOT approved", out)
        # I2.8 P4: the reference S0 shape is proposable; withheld values never printed
        for withheld in ("SYNTHETICDUID", "fd00:0:0::", "synthetic-radio", "SyntheticSsid",
                         "pool.ntp.org"):
            self.assertNotIn(withheld, out + err)
        self.assertIn("'dhcp_default_duid'", out)          # name only, in other=(...)
        self.assertEqual(st.APPROVED_S0, ())

    @PRE_APPROVAL
    def test_validate_plan_bind_refuse_without_approved_baseline(self):
        e = Env(self)
        for argv in (["validate", "--stage", "S0"], ["plan", "--stage", "S1"],
                     ["baseline", "bind", "--confirm"]):
            with self.subTest(argv=argv):
                code, _, err, _ = e.run(argv + REC, confirm=Typist())
                self.assertEqual(code, 3)
                self.assertIn("no approved S0 baseline", err)


class EnrollTest(unittest.TestCase):
    def test_requires_authorization(self):
        e = Env(self)
        code, _, err, r = e.run(["enroll-key"] + REC)
        self.assertEqual(code, 3)
        self.assertEqual(r.calls, [])

    def test_added_and_verified(self):
        e = Env(self)
        typist = Typist()
        code, out, err, r = e.run(["enroll-key", "--confirm"] + REC, confirm=typist,
                                  enroll=b"ENROLL_COMMITTING\nENROLL_ADDED\n")
        self.assertEqual(code, 0, err)
        self.assertEqual(typist.prompts[0][1], "enroll xiaomi_01")
        self.assertEqual(r.keys().index("probe") < r.keys().index("enroll") < r.keys().index("noop"),
                         True)
        call = [c for c in r.calls if c[0] == "enroll"][0]
        self.assertTrue(call[3])     # interactive (password prompt on the terminal)
        self.assertEqual(call[2], f"ssh-ed25519 {ed25519_b64(2)} home-infra-wroclaw_01\n".encode())
        self.assertIn("PreferredAuthentications=password", call[1])
        self.assertEqual(sorted(os.listdir(e.home / ".ssh")),
                         ["home_infra_wroclaw_01", "home_infra_wroclaw_01.pub"])

    def test_indeterminate_and_unverified(self):
        e = Env(self)
        code, out, _, _ = e.run(["enroll-key", "--confirm"] + REC, confirm=Typist(),
                                enroll=Result(Outcome.TIMEOUT, None, b"", b"", True, True))
        self.assertEqual(code, 11)
        self.assertIn("NOT claimed unchanged", out)
        code, out, _, _ = e.run(["enroll-key", "--confirm"] + REC, confirm=Typist(),
                                noop=DENIED, enroll=b"ENROLL_COMMITTING\nENROLL_ADDED\n")
        self.assertEqual(code, 8)
        self.assertIn("enrolled-unverified", out)
        code, out, _, _ = e.run(["enroll-key", "--confirm"] + REC, confirm=Typist(),
                                enroll=b"ENROLL_UNSUPPORTED\n")
        self.assertEqual(code, 10)


@BINDING_VALID
class InterruptTest(unittest.TestCase):
    def raise_ki(self, n, stdin):
        raise KeyboardInterrupt

    def test_interrupt_before_mutation_is_130(self):
        e = Env(self)
        self.assertEqual(e.run(["observe"] + REC, board=self.raise_ki)[0], 130)
        self.assertEqual(e.run(["observe"] + REC, board=Result(
            Outcome.INTERRUPTED, -15, b"", b"", True, True))[0], 130)

    def test_interrupt_after_mutation_started_is_11(self):
        e = Env(self)
        created = (b"LIST /etc/config/network\nSIZE 3\nSHA256 " + b"0" * 64 + b"\nBACKUP_CREATED\n")
        code, _, err, _ = e.run(["backup", "create", "--confirm"] + LABEL + REC, confirm=Typist(),
                                backup_create=created, backup_stream=self.raise_ki)
        self.assertEqual(code, 11)
        self.assertIn("INDETERMINATE", err)
        code, _, _, _ = e.run(["backup", "create", "--confirm"] + LABEL + REC, confirm=Typist(),
                              backup_create=Result(Outcome.INTERRUPTED, -15, b"", b"", True, True))
        self.assertEqual(code, 11)

    def test_trust_change_after_mutation_is_11_not_6(self):
        """F3: the trust store changes while the mutating command runs."""
        for key, argv, ok_out in (
                ("enroll", ["enroll-key", "--confirm"] + REC, b"ENROLL_COMMITTING\nENROLL_ADDED\n"),
                ("backup_create", ["backup", "create", "--confirm"] + LABEL + REC,
                 (COVERED + "SIZE 3\nSHA256 " + "0" * 64 + "\nBACKUP_CREATED\n").encode())):
            with self.subTest(key=key):
                e = Env(self)
                kh = e.home / ".local/state/home-infra/wroclaw_01/xiaomi_01/known_hosts"

                def tamper(n, stdin, out=ok_out):
                    kh.write_text("tampered\n")
                    return out
                code, out, err, r = e.run(argv, confirm=Typist(), **{key: tamper})
                self.assertEqual(code, 11, out + err)
                self.assertIn("host identity and mutation outcome are both uncertain", out + err)
                self.assertNotIn("identity/trust:", err)

    def test_post_enroll_verification_identity_failure_is_11(self):
        e = Env(self)
        hostkey = ok(b"", 255, b"@@@ WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED! @@@\r\n"
                               b"Host key verification failed.\r\n")
        code, out, err, _ = e.run(["enroll-key", "--confirm"] + REC, confirm=Typist(),
                                  enroll=b"ENROLL_COMMITTING\nENROLL_ADDED\n", noop=hostkey)
        self.assertEqual(code, 11, out + err)
        self.assertIn("NOT claimed unchanged", out)

    def test_internal_error_after_mutation_is_11(self):
        e = Env(self)

        def boom(n, stdin):
            raise RuntimeError(FAKE_SECRET)
        code, out, err, _ = e.run(["enroll-key", "--confirm"] + REC, confirm=Typist(),
                                  enroll=boom)
        self.assertEqual(code, 11)
        self.assertNotIn(FAKE_SECRET, out + err)


class ApprovedBaselineFlowTest(unittest.TestCase):
    """With a SYNTHETIC approved baseline patched in (APPROVED_S0 itself stays empty)."""

    def test_bind_validate_plan(self):
        e = Env(self)
        with mock.patch.object(st, "APPROVED_S0", SPEC):
            code, _, err, _ = e.run(["plan", "--stage", "S1"] + REC)
            self.assertEqual(code, 3)
            self.assertIn("binding", err)
            self.assertEqual(e.run(["baseline", "bind"] + REC)[0], 3)
            self.assertEqual(e.run(["baseline", "bind", "--confirm"] + REC)[0], 3)   # no TTY
            self.assertEqual(e.run(["baseline", "bind", "--confirm"] + REC,
                                   confirm=Typist(correct=False))[0], 3)
            self.assertFalse((e.home / ".local/state/home-infra/wroclaw_01/xiaomi_01/baselines")
                             .exists())
            typist = Typist()
            code, out, err, _ = e.run(["baseline", "bind", "--confirm"] + REC, confirm=typist)
            self.assertEqual(code, 0, err)
            self.assertEqual(typist.prompts[0][1], "bind xiaomi_01")
            code, out, err, _ = e.run(["validate", "--stage", "S0"] + REC)
            self.assertEqual(code, 0, err)
            code, _, err, r = e.run(["validate", "--stage", "S0"] + REC, txn=b"2\n")
            self.assertEqual(code, 3)                      # R18.2: /etc/ap-txn residue
            self.assertIn("/etc/ap-txn", err)
            self.assertFalse(set(r.keys()) & {"enroll", "backup_create", "backup_remove"})
            self.assertEqual(e.run(["validate", "--stage", "S1"] + REC)[0], 10)
            code, out, err, _ = e.run(["plan", "--stage", "S1"] + REC)
            self.assertEqual(code, 0, err)                 # O3 approved (2026-12-07)
            self.assertIn("NOT EXECUTED", out)
            self.assertNotIn("UNRESOLVED", out)
            self.assertEqual(e.run(["plan", "--stage", "S2"] + REC)[0], 10)
            code, _, err, _ = e.run(["plan", "--stage", "S1"] + REC,
                                    uci_changes=b"network.lan.proto='dhcp'\n")
            self.assertEqual(code, 3)
            self.assertIn("pending uci changes", err)
            # a different trusted host key no longer matches the binding
            sd = e.home / ".local/state/home-infra/wroclaw_01/xiaomi_01"
            for n in ("known_hosts", "trust.json"):
                (sd / n).unlink()
            install_trust(e.home, seed=9)
            self.assertEqual(e.run(["preflight"] + REC)[0], 6)
            self.assertEqual(e.run(["plan", "--stage", "S1"] + REC)[0], 6)

    def test_inconsistent_observation_refused(self):
        e = Env(self)
        out = device_outputs()
        changed = out["export_network"].replace(b"'192.168.1.1/24'", b"'192.168.1.2/24'")
        self.assertNotEqual(changed, out["export_network"])
        with mock.patch.object(st, "APPROVED_S0", SPEC):
            code, _, err, _ = e.run(["validate", "--stage", "S0"] + REC,
                                    export_network=lambda n, s: out["export_network"] if n == 1 else changed)
            self.assertEqual(code, 9)
        code, _, _, _ = e.run(["observe"] + REC,
                              export_network=lambda n, s: out["export_network"] if n == 1 else changed)
        self.assertEqual(code, 9)


@BINDING_VALID
class BackupCliTest(unittest.TestCase):
    def test_backup_requires_authorization_and_status_is_read_only(self):
        e = Env(self)
        code, _, _, r = e.run(["backup", "create"] + LABEL + REC)
        self.assertEqual((code, r.calls), (3, []))
        code, out, _, _ = e.run(["backup", "status"])
        self.assertEqual(code, 0)
        self.assertFalse((e.home / "Downloads").exists())

    def test_backup_complete(self):
        e = Env(self)
        listing = S0_LISTING + ("/etc/sysupgrade.conf",)
        data = archive_bytes(listing)
        created = created_reply(data, listing)
        typist = Typist()
        code, out, err, _ = e.run(["backup", "create", "--confirm"] + LABEL + REC, confirm=typist,
                                  backup_create=created, backup_stream=data,
                                  backup_remove=b"REMOVED\n")
        self.assertEqual(code, 0, err)
        self.assertEqual(typist.prompts[0][1], "backup xiaomi_01")
        self.assertIn("status: COMPLETE", out)
        self.assertIn("restore: NOT TESTED", out)
        self.assertIn("archive readability: PASS", out)
        self.assertIn("archive membership: PASS", out)
        names = os.listdir(e.home / "Downloads/xiaomi_01/config-backups")
        self.assertTrue(names and all(n.startswith("xiaomi_01-config-s0-test-") for n in names))
        # a required member missing from the archive: the set stays complete, exit 10
        bad = archive_bytes(listing[1:])
        code, out, _, _ = e.run(["backup", "create", "--confirm", "--label", "s0-again"] + REC,
                                confirm=Typist(), backup_create=created_reply(bad, listing),
                                backup_stream=bad, backup_remove=b"REMOVED\n")
        self.assertEqual(code, 10)
        self.assertIn("status: COMPLETE", out)
        self.assertIn("archive membership: FAILED", out)

    def test_backup_s0_comments_only_sysupgrade_conf(self):
        """I2.8 P5: the factory S0 case end to end. sysupgrade.conf holds only comments, so it
        is neither listed nor archived; the reference S0 observation matches exactly."""
        e = Env(self)
        data = archive_bytes(S0_LISTING, extra=("etc/uci-defaults/10_disable_services",))
        code, out, err, r = e.run(["backup", "create", "--confirm"] + LABEL + REC,
                                  confirm=Typist(), backup_create=created_reply(data),
                                  backup_stream=data, backup_remove=b"REMOVED\n")
        self.assertEqual(code, 0, out + err)
        self.assertIn("/etc/sysupgrade.conf: not listed; S0 exception: verified comments-only",
                      out)
        self.assertIn("1 additional members", out)
        self.assertIn("restore: NOT TESTED", out)
        self.assertEqual(r.keys().count("sysupgrade_conf"), 2)   # observation + re-read
        # active entries: the exception never applies, fail closed
        e2 = Env(self)
        code, out, _, _ = e2.run(["backup", "create", "--confirm"] + LABEL + REC,
                                 confirm=Typist(), backup_create=created_reply(data),
                                 backup_stream=data, backup_remove=b"REMOVED\n",
                                 sysupgrade_conf=b"/etc/example.conf\n")
        self.assertEqual(code, 10)
        self.assertIn("S0 exception not applicable (active entries present)", out)
        self.assertIn("MISSING: /etc/sysupgrade.conf", out)


class PackageCliTest(unittest.TestCase):
    def test_manifest_needs_authorization_verify_read_only(self):
        e = Env(self)
        with tempfile.TemporaryDirectory() as d:
            pkgs = Path(d) / "p"
            pkgs.mkdir(mode=0o700)
            (pkgs / "ip-bridge-6.0-r1.apk").write_bytes(b"SYNTHETIC")
            man = Path(d) / "m.json"
            self.assertEqual(e.run(["package", "manifest", "--dir", str(pkgs), "--manifest", str(man)])[0], 3)
            self.assertFalse(man.exists())
            self.assertEqual(e.run(["package", "verify", "--dir", str(pkgs), "--manifest", str(man)])[0], 3)
            self.assertFalse(man.exists())
            self.assertEqual(e.run(["package", "manifest", "--dir", str(pkgs), "--manifest", str(man),
                                    "--confirm"])[0], 3)                    # no terminal
            self.assertFalse(man.exists())
            typist = Typist()
            self.assertEqual(e.run(["package", "manifest", "--dir", str(pkgs), "--manifest", str(man),
                                    "--confirm"], confirm=typist)[0], 0)
            self.assertEqual(typist.prompts[0][1], "manifest xiaomi_01")
            code, out, _, _ = e.run(["package", "verify", "--dir", str(pkgs), "--manifest", str(man)])
            self.assertEqual(code, 0)
            self.assertIn("authenticity: NOT VERIFIED", out)


class MutationConfirmationTest(unittest.TestCase):
    """I2 plan §8 / I2-C6: --confirm + interactive terminal + printed summary + exact typed
    phrase. A missing terminal or a wrong phrase refuses before any mutation."""

    def assert_refused_without_mutation(self, e, argv, mutating_key=None, **responses):
        for confirm, why in ((None, "interactive terminal"), (Typist(correct=False), "phrase")):
            with self.subTest(argv=argv[0], confirm=type(confirm).__name__):
                before = tree(e.home)
                code, _, err, r = e.run(argv, confirm=confirm, **responses)
                self.assertEqual(code, 3, err)
                self.assertIn(why, err)
                self.assertEqual(tree(e.home), before)
                if mutating_key:
                    self.assertNotIn(mutating_key, r.keys())

    def test_enroll(self):
        self.assert_refused_without_mutation(Env(self), ["enroll-key", "--confirm"] + REC, "enroll")

    @BINDING_VALID
    def test_backup_create(self):
        e = Env(self)
        self.assert_refused_without_mutation(e, ["backup", "create", "--confirm"] + LABEL + REC,
                                             "backup_create")
        self.assertFalse((e.home / "Downloads").exists())

    def test_discard_remote_temp(self):
        self.assert_refused_without_mutation(
            Env(self), ["backup", "discard-remote-temp", "--confirm"] + REC, "backup_remove",
            backup_stat=b"SIZE 3\nSHA256 " + b"a" * 64 + b"\n")

    def test_bind(self):
        e = Env(self)
        with mock.patch.object(st, "APPROVED_S0", SPEC):
            self.assert_refused_without_mutation(e, ["baseline", "bind", "--confirm"] + REC)

    def test_manifest(self):
        e = Env(self)
        with tempfile.TemporaryDirectory() as d:
            pkgs = Path(d) / "p"
            pkgs.mkdir(mode=0o700)
            (pkgs / "ip-bridge-6.0-r1.apk").write_bytes(b"SYNTHETIC")
            self.assert_refused_without_mutation(
                e, ["package", "manifest", "--dir", str(pkgs), "--manifest", str(Path(d) / "m.json"),
                    "--confirm"])
            self.assertFalse((Path(d) / "m.json").exists())

    def test_summary_is_printed_and_value_free(self):
        e = Env(self)
        typist = Typist(correct=False)
        e.run(["enroll-key", "--confirm"] + REC, confirm=typist)
        summary = "\n".join(typist.prompts[0][0])
        self.assertIn("authorized_keys", summary)
        self.assertNotIn(ed25519_b64(2), summary)


class VerifyKeyTest(unittest.TestCase):
    def test_four_properties_separate(self):
        e = Env(self)
        code, out, err, r = e.run(["verify-key"] + REC)
        self.assertEqual(code, 0, err)
        lines = out.splitlines()
        for tag in ("(a)", "(b)", "(c)", "(d)"):
            self.assertEqual(len([ln for ln in lines if ln.startswith(tag)]), 1, tag)
        self.assertIn("(c) server configured to reject passwords: NO", out)
        self.assertIn("PasswordAuth=on", out)
        self.assertIn("(d) server offers: publickey, password", out)
        self.assertNotIn("key-only policy", out.lower().replace("never", ""))
        self.assertEqual(set(r.keys()) & {"enroll", "backup_create", "backup_remove"}, set())

    def test_server_key_only_reported_from_uci(self):
        e = Env(self)
        exp = device_outputs()["export_dropbear"].replace(b"'on'", b"'off'")
        code, out, _, _ = e.run(["verify-key"] + REC, export_dropbear=exp,
                                probe=ok(b"", 255, b"root@192.168.1.1: Permission denied (publickey).\r\n"))
        self.assertEqual(code, 0)
        self.assertIn("(c) server configured to reject passwords: YES", out)
        self.assertIn("(d) server offers: publickey ", out)


class DiscardRemoteTempTest(unittest.TestCase):
    STAT = b"SIZE 17\nSHA256 " + b"b" * 64 + b"\n"

    def test_absent_and_unsafe_do_not_remove(self):
        e = Env(self)
        for stat, code_ in ((b"ABSENT\n", 0), (b"UNSAFE\n", 10), (b"garbage\n", 9)):
            with self.subTest(stat=stat):
                code, _, _, r = e.run(["backup", "discard-remote-temp", "--confirm"] + REC,
                                      confirm=Typist(), backup_stat=stat)
                self.assertEqual(code, code_)
                self.assertNotIn("backup_remove", r.keys())

    def test_verified_removal_and_mismatch(self):
        e = Env(self)
        typist = Typist()
        code, out, _, r = e.run(["backup", "discard-remote-temp", "--confirm"] + REC,
                                confirm=typist, backup_stat=self.STAT, backup_remove=b"REMOVED\n")
        self.assertEqual(code, 0)
        self.assertEqual(typist.prompts[0][1], "discard xiaomi_01")
        call = [c for c in r.calls if c[0] == "backup_remove"][0]
        self.assertEqual(call[2], b"b" * 64 + b"\n17\n")    # removal re-verifies size and digest
        code, _, _, _ = e.run(["backup", "discard-remote-temp", "--confirm"] + REC,
                              confirm=Typist(), backup_stat=self.STAT,
                              backup_remove=b"REMOVE_MISMATCH\n")
        self.assertEqual(code, 10)
        code, _, _, _ = e.run(["backup", "discard-remote-temp", "--confirm"] + REC,
                              confirm=Typist(), backup_stat=self.STAT,
                              backup_remove=Result(Outcome.TIMEOUT, None, b"", b"", True, True))
        self.assertEqual(code, 11)

    def test_invalid_label_refused_before_contact(self):
        e = Env(self)
        for label in ("Bad", "a" * 33, "x_y", ""):
            with self.subTest(label=label):
                code, _, _, r = e.run(["backup", "create", "--confirm", "--label", label] + REC,
                                      confirm=Typist())
                self.assertEqual(code, 3)
                self.assertEqual(r.calls, [])


class ReadOnlyAndLeakTest(unittest.TestCase):
    READ_ONLY = (["localnet"] + REC, ["trust", "show"], ["auth-methods"] + REC,
                 ["verify-key"] + REC, ["preflight"] + REC, ["observe"] + REC,
                 ["baseline", "propose"] + REC, ["validate", "--stage", "S0"] + REC,
                 ["plan", "--stage", "S1"] + REC, ["backup", "status"])

    def test_read_only_commands_write_nothing(self):
        e = Env(self)
        before_home, before_repo = tree(e.home), tree(REPO_ROOT / "sites")
        scripts_before = tree(REPO_ROOT / "scripts")
        for argv in self.READ_ONLY:
            with self.subTest(argv=argv[0]):
                e.run(argv)
        self.assertEqual(tree(e.home), before_home)
        self.assertEqual(tree(REPO_ROOT / "sites"), before_repo)
        self.assertEqual(tree(REPO_ROOT / "scripts"), scripts_before)

    def test_read_only_commands_use_no_mutating_remote_command(self):
        from scripts.openwrt_ap import remote_commands as rc
        e = Env(self)
        for argv in self.READ_ONLY:
            r = FakeRunner()
            e.run(argv, runner=r)
            self.assertFalse(set(r.keys()) & rc.MUTATING_COMMANDS, argv)

    def test_adversarial_values_never_printed(self):
        e = Env(self)
        s = FAKE_SECRET
        out = device_outputs()
        bad = {
            "export_system": (f"package system\n\nconfig system\n\toption hostname '{s}'\n\t"
                              f"option {s} '{s}'\n\nconfig timeserver 'ntp'\n\toption enabled '1'\n"
                              f"\tlist server '{s}'\n").encode(),
            "export_network": out["export_network"] + f"\nconfig interface '{s}'\n\toption proto '{s}'\n".encode(),
            "board": out["board"].replace(b"xiaomi,ax3600", s.encode()),
            "service_list": json.dumps({s: {"instances": {"i": {"running": True, "command": [s]}}}}).encode(),
            "packages": out["packages"] + f"{s.lower()}-1.0-r1 a {{x}} (MIT) [installed]\n".encode(),
            "uci_changes": f"system.@system[0].hostname='{s}'\n".encode(),
            "apk_meta": out["apk_meta"].rstrip(b"\n") + f"\nhttps://{s}/x\n".encode(),
        }
        for argv in (["preflight"] + REC, ["observe"] + REC, ["baseline", "propose"] + REC,
                     ["backup", "create", "--confirm"] + LABEL + REC):
            code, o, err, _ = e.run(argv, confirm=Typist(), **bad)
            with self.subTest(argv=argv[0]):
                self.assertNotIn(s, o + err)
                self.assertNotIn(s.lower(), o + err)
        code, o, err, _ = e.run(["observe"] + REC, board=f'{{"model": "{s}"'.encode())
        self.assertEqual(code, 9)
        self.assertNotIn(s, o + err)

    def test_unknown_auth_method_never_printed(self):
        e = Env(self)
        bad = FAKE_SECRET.lower()
        probe = ok(b"", 255, f"root@192.168.1.1: Permission denied (publickey,{bad},password).\r\n".encode())
        for argv in (["auth-methods"] + REC, ["verify-key"] + REC):
            with self.subTest(argv=argv[0]):
                code, o, err, _ = e.run(argv, probe=probe)
                self.assertEqual(code, 10)
                self.assertNotIn(bad, o + err)
                self.assertIn("unrecognized authentication method", err)
        code, o, err, r = e.run(["enroll-key", "--confirm"] + REC, confirm=Typist(), probe=probe)
        self.assertEqual(code, 10)
        self.assertNotIn("enroll", r.keys())
        self.assertNotIn(bad, o + err)

    def test_ssh_stderr_never_printed(self):
        e = Env(self)
        code, o, err, _ = e.run(["verify-key"] + REC, board=ok(b"", 255, f"Permission denied {FAKE_SECRET} (publickey)".encode()))
        self.assertEqual(code, 5)      # malformed denial line: not trusted as an auth verdict
        self.assertNotIn(FAKE_SECRET, o + err)
        code, o, err, _ = e.run(["verify-key"] + REC, board=DENIED)
        self.assertEqual(code, 8)      # key rejected: authentication failure


if __name__ == "__main__":
    unittest.main()
