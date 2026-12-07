"""Probe parsers, bracketed observation and safe presentation (I2-R6, I2-R7).
All device outputs are SYNTHETIC."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from openwrt_ap_i2_support import FAKE_SECRET, REPO_ROOT, device_outputs  # noqa: E402

from scripts.openwrt_ap import model as m  # noqa: E402
from scripts.openwrt_ap import observe as ob  # noqa: E402
from scripts.openwrt_ap import observed as od  # noqa: E402
from scripts.openwrt_ap import probes  # noqa: E402

MODEL = m.load_model(REPO_ROOT / "sites/wroclaw_01/network/openwrt-ap.toml",
                     REPO_ROOT / "sites/wroclaw_01/network/xiaomi_01/desired/ap.toml",
                     "wroclaw_01", "xiaomi_01")


def runner_from(outputs, changes=None):
    """run(key) for observe(); ``changes`` maps key -> output used from the 2nd call on."""
    counts = {}

    def run(key):
        counts[key] = counts.get(key, 0) + 1
        if changes and key in changes and counts[key] > 1:
            return changes[key]
        return outputs[key]
    return run


class ProbeParserTest(unittest.TestCase):
    def test_strict_json(self):
        for bad in (b'{"a":1,"a":2}', b'{"a":NaN}', b"[" * 40 + b"]" * 40, b"{", "é".encode()):
            with self.subTest(bad=bad[:10]), self.assertRaises(probes.ObservationError):
                probes.strict_json(bad, "t")

    def test_errors_are_value_free(self):
        with self.assertRaises(probes.ObservationError) as cm:
            probes.release(f"DISTRIB_ID={FAKE_SECRET}\n".encode())
        self.assertNotIn(FAKE_SECRET, str(cm.exception) + repr(cm.exception))
        with self.assertRaises(probes.ObservationError) as cm:
            probes.export(f"package network\nconfig {FAKE_SECRET} 'x'\n\toption a\n".encode(), "network")
        self.assertNotIn(FAKE_SECRET, str(cm.exception))

    def test_wrong_package_in_export_refused(self):
        with self.assertRaises(probes.ObservationError):
            probes.export(device_outputs()["export_dhcp"], "network")

    def test_service_list_drops_command_lines(self):
        data = json.dumps({"svc": {"instances": {"i": {"running": True,
                                                       "command": ["/bin/x", FAKE_SECRET]}}}}).encode()
        self.assertEqual(probes.service_list(data), {"svc": 1})

    def test_wireless_drops_ssids_and_keys(self):
        data = json.dumps({"radio0": {"up": True, "disabled": False, "interfaces": [
            {"config": {"ssid": FAKE_SECRET, "key": FAKE_SECRET}}]}}).encode()
        self.assertNotIn(FAKE_SECRET, repr(probes.wireless(data)))

    def test_counts_only(self):
        self.assertEqual(probes.uci_changes(f"network.lan.ipaddr='{FAKE_SECRET}'\n".encode()), 1)
        self.assertEqual(probes.txn(b"absent\n"), None)
        self.assertEqual(probes.txn(b"3\n"), 3)
        self.assertEqual(probes.authorized_keys_count(b"2\n"), 2)


class ObservationTest(unittest.TestCase):
    def test_stable_observation(self):
        obs = ob.observe(runner_from(device_outputs()))
        self.assertTrue(obs.stable)
        self.assertEqual(obs.state.pending_changes, 0)
        self.assertEqual(od.baseline_eligible(obs, MODEL), ())
        self.assertEqual(od.clean_state_reasons(obs), ())
        self.assertEqual(repr(obs.state), "ObservedState(<values withheld>)")

    def test_committed_change_between_brackets_detected(self):
        """I2-R6: no reboot, no pending changes, but a committed config change."""
        out = device_outputs()
        changed = out["export_network"].replace(b"'192.168.1.1'", b"'192.168.1.2'")
        obs = ob.observe(runner_from(out, {"export_network": changed}))
        self.assertFalse(obs.stable)
        self.assertEqual(obs.changed, ("uci export network",))
        self.assertIn("observation inconsistent", od.clean_state_reasons(obs))

    def test_reboot_detected_but_uptime_change_ignored(self):
        out = device_outputs()
        obs = ob.observe(runner_from(out, {"boot": out["boot"].replace(b"1234.56", b"1240.00")}))
        self.assertTrue(obs.stable)
        rebooted = out["boot"].replace(b"0f1e2d3c", b"aaaaaaaa")
        obs = ob.observe(runner_from(out, {"boot": rebooted}))
        self.assertEqual(obs.changed, ("boot_id",))

    def test_pending_changes_block_even_when_identical(self):
        out = device_outputs()
        out["uci_changes"] = b"network.lan.proto='static'\n"
        obs = ob.observe(runner_from(out))
        self.assertTrue(obs.stable)            # identical at both boundaries
        self.assertIn("pending uci changes present", od.clean_state_reasons(obs))
        self.assertTrue(any("pending" in r for r in od.baseline_eligible(obs, MODEL)))

    def test_deadline(self):
        t = iter(range(0, 10_000, 100))
        with self.assertRaises(probes.ObservationError):
            ob.observe(runner_from(device_outputs()), deadline_s=300, clock=lambda: next(t))

    def test_only_read_only_commands_used(self):
        seen = []

        def run(key):
            seen.append(key)
            return device_outputs()[key]
        ob.observe(run)
        from scripts.openwrt_ap import remote_commands as rc
        self.assertTrue(set(seen) <= rc.READ_ONLY_COMMANDS)

    def test_eligibility_reasons(self):
        out = device_outputs()
        out["txn"] = b"2\n"
        out["export_marker"] = b"package ap_provision\n\nconfig state 'state'\n\toption stage 'S1'\n"
        out["board"] = out["board"].replace(b"25.12.6", b"25.12.5")
        r = od.baseline_eligible(ob.observe(runner_from(out)), MODEL)
        self.assertEqual(len(r), 3)


class PresentationTest(unittest.TestCase):
    def adversarial(self):
        out = device_outputs()
        s = FAKE_SECRET
        out["export_system"] = (f"package system\n\nconfig system\n\toption hostname '{s}'\n"
                                f"\toption {s} '{s}'\n\nconfig timeserver 'ntp'\n"
                                f"\toption enabled '1'\n\tlist server '{s}.example'\n").encode()
        out["export_network"] += (f"\nconfig interface '{s}'\n\toption proto '{s}'\n"
                                  f"\toption ipaddr '{s}'\n").encode()
        out["export_wireless"] = out["export_wireless"].replace(
            b"option encryption 'none'", f"option encryption 'psk2'\n\toption key '{s}'".encode(), 1)
        out["packages"] += f"{s.lower()}-1.0-r1 aarch64 {{x}} (MIT) [installed]\n".encode()
        out["apk_meta"] = out["apk_meta"].rstrip(b"\n") + f"\nhttps://{s}.example/packages.adb\n".encode()
        out["service_list"] = json.dumps({s: {"instances": {"i": {"running": True,
                                                                  "command": [s]}}}}).encode()
        out["sysupgrade_conf"] = f"/etc/{s}\n".encode()
        return ob.observe(runner_from(out))

    def test_unexpected_section_type_withheld(self):
        """F2: remote section types are printed only from the approved list."""
        from scripts.openwrt_ap.uci import ParsedSection
        bad = FAKE_SECRET.lower()
        text = "\n".join(od.present_sections(
            (ParsedSection("network", bad, None, (("proto", "static"),), ()),
             ParsedSection("network", "interface", "lan", (("proto", "static"),), ())), MODEL))
        self.assertNotIn(bad, text)
        self.assertIn("network @<unexpected-section-type> (<unexpected-section-type>)", text)
        self.assertIn("section network.lan (interface)", text)

    def test_no_untrusted_value_printed(self):
        text = "\n".join(od.present(self.adversarial(), MODEL))
        self.assertNotIn(FAKE_SECRET, text)
        self.assertNotIn(FAKE_SECRET.lower(), text)
        self.assertIn("<hostname: unexpected>", text)
        self.assertIn(od.UNEXPECTED_NAME, text)
        self.assertIn(od.UNEXPECTED_OPTION, text)

    def test_expected_values_printed(self):
        text = "\n".join(od.present(ob.observe(runner_from(device_outputs())), MODEL))
        self.assertIn("option ipaddr 192.168.1.1", text)
        self.assertIn("option PasswordAuth on", text)
        self.assertIn("STABLE", text)
        self.assertIn("not atomic", text)


if __name__ == "__main__":
    unittest.main()
