"""Tests for scripts/openwrt_ap/stages.py (stage model and expected S0 baseline, I1).

All credential-like values in this file are synthetic test data.
"""

import dataclasses
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.openwrt_ap import model as m  # noqa: E402
from scripts.openwrt_ap import stages as st  # noqa: E402
from scripts.openwrt_ap import uci  # noqa: E402

SITE_TOML = REPO_ROOT / "sites" / "wroclaw_01" / "network" / "openwrt-ap.toml"
DEVICE_TOML = REPO_ROOT / "sites" / "wroclaw_01" / "network" / "xiaomi_01" / "desired" / "ap.toml"
FIXTURE = REPO_ROOT / "tests" / "fixtures" / "openwrt_ap" / "synthetic_s0_uci_export.txt"
FAKE_PSK = "Zz9SyntheticPskValue01"


def load():
    return m.load_model(SITE_TOML, DEVICE_TOML, "wroclaw_01", "xiaomi_01")


def sections(target, package=None):
    return [s for s in target.sections if package is None or s.package == package]


class TransitionTest(unittest.TestCase):
    def test_legal_transitions(self):
        for a, b in zip(st.STAGES, st.STAGES[1:]):
            st.check_transition(a, b)

    def test_illegal_transitions(self):
        for a, b in [("S0", "S2"), ("S2", "S1"), ("S3", "S3"), ("S5", "S0"), ("S5", "S6"),
                     ("X1", "S1"), ("S1", None)]:
            with self.subTest(a=a, b=b), self.assertRaises(st.StageError):
                st.check_transition(a, b)

    def test_s0_is_not_a_target(self):
        with self.assertRaises(st.StageError):
            st.build_target(load(), "S0")
        with self.assertRaises(st.StageError):
            st.previous_stage("S0")


class TargetTest(unittest.TestCase):
    def setUp(self):
        self.model = load()
        self.t = {s: st.build_target(self.model, s) for s in st.STAGES[1:]}

    def test_overlays(self):
        self.assertEqual(self.t["S1"].overlays, ())
        self.assertIn("recovery_lan", self.t["S2"].overlays)
        self.assertIn("recovery_lan", self.t["S3"].overlays)
        self.assertEqual(self.t["S4"].overlays, ("radios_off",))
        self.assertEqual(self.t["S5"].overlays, ())

    def test_s1_leaves_default_lan_untouched(self):
        self.assertEqual(sections(self.t["S1"], "network"), [])
        self.assertEqual(sections(self.t["S1"], "firewall"), [])
        self.assertEqual(sections(self.t["S1"], "wireless"), [])
        self.assertEqual(self.t["S1"].absent, ())

    def test_recovery_lan_only_in_s2_s3_and_only_on_lan2(self):
        for s in ("S2", "S3"):
            smap = self.t[s].section_map()
            lan = smap[("network", "lan")].option_map()
            self.assertEqual((lan["ipaddr"], lan["netmask"]), ("192.168.1.1", "255.255.255.0"))
            self.assertEqual(smap[("network", "br_lan")].option_map()["ports"].items, ("lan2",))
            self.assertIn(("dropbear", "recovery"), smap)
            self.assertIn(("firewall", "recovery_zone"), smap)
            self.assertNotIn(("network", "port_lan2"), smap)
        for s in ("S4", "S5"):
            smap = self.t[s].section_map()
            for key in [("network", "lan"), ("network", "br_lan"), ("dropbear", "recovery"),
                        ("firewall", "recovery_zone"), ("firewall", "recovery_ssh")]:
                self.assertNotIn(key, smap)
            self.assertIn(("network", "lan"), self.t[s].absent)
            self.assertIn(("dhcp", "lan"), self.t[s].absent)
            self.assertEqual(smap[("network", "port_lan2")].option_map()["enabled"], "0")

    def test_lan2_never_a_trunk_member(self):
        for target in self.t.values():
            for sec in target.sections:
                if sec.package == "network" and sec.name.startswith(("br_trunk", "vlan")):
                    ports = sec.option_map()["ports"].items
                    self.assertFalse(any(p.split(":")[0] in ("lan2", "lan3") for p in ports))

    def test_bridge_vlans_exact(self):
        smap = self.t["S5"].section_map()
        vlans = sorted(int(s.option_map()["vlan"]) for s in self.t["S5"].sections
                       if s.type == "bridge-vlan")
        self.assertEqual(vlans, [10, 20, 30, 40, 99])
        for vid in vlans:
            self.assertEqual(smap[("network", f"vlan{vid}")].option_map()["ports"].items,
                             ("wan:t", "lan1:t"))
        self.assertEqual(smap[("network", "br_trunk")].option_map()["ports"].items, ("wan", "lan1"))

    def test_radios(self):
        self.assertEqual(sections(self.t["S2"], "wireless"), [])
        for s in ("S3", "S4"):
            for sec in sections(self.t[s], "wireless"):
                if sec.type == "wifi-device":
                    self.assertEqual(sec.option_map()["disabled"], "1")
        radios = {s.name: s.option_map() for s in sections(self.t["S5"], "wireless")
                  if s.type == "wifi-device"}
        self.assertEqual(set(radios), {"radio0", "radio1", "radio2"})
        for opts in radios.values():
            self.assertNotIn("disabled", opts)
        self.assertEqual((radios["radio0"]["channel"], radios["radio0"]["htmode"]), ("1", "HT20"))
        self.assertEqual((radios["radio1"]["channel"], radios["radio1"]["htmode"]), ("36", "HE80"))
        self.assertEqual((radios["radio2"]["channel"], radios["radio2"]["htmode"]), ("11", "HE20"))

    def test_vap_mapping(self):
        smap = self.t["S5"].section_map()
        expected = {"ap_iot": ("radio0", "iot", "Zeon-IoT", "zeon-iot"),
                    "ap_work": ("radio1", "work", "Zeon-Work", "zeon-work"),
                    "ap_home": ("radio1", "home", "Zeon-Home", "zeon-home"),
                    "ap_guest5": ("radio1", "guest", "Zeon-Guest", "zeon-guest"),
                    "ap_management": ("radio1", "management", "Zeon-Management", "zeon-management"),
                    "ap_guest24": ("radio2", "guest", "Zeon-Guest", "zeon-guest")}
        for name, (radio, net, ssid, ref) in expected.items():
            o = smap[("wireless", name)].option_map()
            self.assertEqual((o["device"], o["network"], o["ssid"], o["key"]),
                             (radio, net, ssid, st.SecretRef(ref)))
            self.assertEqual((o["encryption"], o["wps_pushbutton"], o["ieee80211r"], o["hidden"]),
                             ("psk2+ccmp", "0", "0", "0"))
            guest = net == "guest"
            self.assertEqual(o.get("isolate"), "1" if guest else None)
            self.assertEqual(o.get("bridge_isolate"), "1" if guest else None)

    def test_s5_equals_final_model(self):
        t = self.t["S5"]
        self.assertEqual(t.overlays, ())
        smap = t.section_map()
        self.assertEqual(smap[("dropbear", "main")].option_map()["DirectInterface"], "management")
        self.assertEqual(len(sections(t, "dropbear")), 1)
        mgmt = smap[("network", "management")].option_map()
        self.assertEqual((mgmt["ipaddr"], mgmt["gateway"], mgmt["dns"].items),
                         ("10.69.99.3", "10.69.99.1", ("10.69.99.1",)))

    def test_ntp_unresolved_has_no_server_list(self):
        for target in self.t.values():
            ntp = target.section_map()[("system", "ntp")].option_map()
            self.assertEqual((ntp["enabled"], ntp["enable_server"]), ("1", "0"))
            self.assertNotIn("server", ntp)

    def test_marker_is_separate_from_configuration(self):
        """I1-R9: the confirmed stage marker is not a configuration section."""
        for stage, target in self.t.items():
            self.assertEqual(target.marker, st.MarkerSpec(stage, m.desired_sha256(self.model),
                                                          m.TOOL_VERSION))
            self.assertFalse([s for s in target.sections if s.package == "ap_provision"])
            self.assertEqual({f.name for f in __import__("dataclasses").fields(target.marker)},
                             {"stage", "desired_sha256", "tool_version"})
        self.assertIsNone(st.EMPTY_TARGET.marker)

    def test_recovery_sections_declared_absent_in_s4_s5(self):
        """I1-R2: mandatory absence is part of the target, not only a deletion operation."""
        recovery = {("dropbear", "recovery"), ("firewall", "recovery_zone"),
                    ("firewall", "recovery_ssh"), ("network", "lan"), ("network", "br_lan"),
                    ("dhcp", "lan")}
        for s in ("S2", "S3"):
            present = set(self.t[s].section_map())
            self.assertTrue({("dropbear", "recovery"), ("firewall", "recovery_zone"),
                             ("firewall", "recovery_ssh"), ("network", "lan"),
                             ("network", "br_lan")} <= present)
            self.assertFalse(recovery & set(self.t[s].absent) - {("dhcp", "lan")})
        for s in ("S4", "S5"):
            self.assertTrue(recovery <= set(self.t[s].absent))
            self.assertFalse(recovery & set(self.t[s].section_map()))
            self.assertEqual(len(set(self.t[s].absent)), len(self.t[s].absent))

    def test_required_absent_options(self):
        s2 = self.t["S2"].section_map()
        self.assertIn("Interface", s2[("dropbear", "main")].absent_options)
        self.assertEqual(self.t["S1"].section_map()[("dropbear", "main")].absent_options, ())
        for s in ("S3", "S4"):
            for sec in self.t[s].sections:
                if sec.type == "wifi-device":
                    self.assertEqual(sec.absent_options, ())
        for sec in self.t["S5"].sections:
            if sec.type == "wifi-device":
                self.assertEqual(sec.absent_options, ("disabled",))
            if sec.type == "wifi-iface":
                guest = sec.option_map()["network"] == "guest"
                self.assertEqual(sec.absent_options, () if guest else ("isolate", "bridge_isolate"))
        # The NTP server list is unmanaged (not required absent) while O3 is unresolved.
        self.assertNotIn("server", self.t["S5"].section_map()[("system", "ntp")].absent_options)

    def test_option_cannot_be_present_and_absent(self):
        with self.assertRaises(ValueError):
            st.Section("dropbear", "main", "dropbear", st.Origin.CLAIM, (("Interface", "lan"),),
                       absent_options=("Interface",))

    def test_no_hardware_options(self):
        for target in self.t.values():
            for sec in target.sections:
                for opt, _ in sec.options:
                    self.assertNotIn(opt, st.HARDWARE_SPECIFIC_OPTIONS)


class DeterminismAndImmutabilityTest(unittest.TestCase):
    """I1-C4: repeated derivation in any order yields identical targets; nothing mutates."""

    def test_order_independence(self):
        model = load()
        digest = m.desired_sha256(model)
        canon = m.canonical(model)
        forward = {s: st.build_target(model, s) for s in st.STAGES[1:]}
        backward = {s: st.build_target(model, s) for s in reversed(st.STAGES[1:])}
        mixed = {s: st.build_target(model, s) for s in ("S3", "S1", "S5", "S2", "S4")}
        self.assertEqual(forward, backward)
        self.assertEqual(forward, mixed)
        self.assertEqual(m.desired_sha256(model), digest)
        self.assertEqual(m.canonical(model), canon)
        self.assertEqual(m.desired_sha256(load()), digest)

    def test_targets_are_immutable(self):
        model = load()
        digest = m.desired_sha256(model)
        t = st.build_target(model, "S3")
        sec = t.section_map()[("network", "br_trunk")]
        ports = sec.option_map()["ports"]
        attempts = [
            lambda: setattr(t, "stage", "S5"),
            lambda: t.sections.append(sec),
            lambda: setattr(sec, "name", "evil"),
            lambda: sec.options.append(("x", "y")),
            lambda: setattr(ports, "items", ("wan", "lan2")),
            lambda: ports.items.append("lan2"),
            lambda: setattr(t.files[0], "mode", "0777"),
            lambda: setattr(t.services[0], "enabled", True),
            lambda: st.OVERLAYS.__setitem__("S5", ("recovery_lan",)),
            lambda: st.PHASE_GATES.__setitem__("S1", ()),
        ]
        for attempt in attempts:
            with self.assertRaises((AttributeError, TypeError, dataclasses.FrozenInstanceError)):
                attempt()
        # option_map() returns a fresh dict: changing it does not alter the target.
        sec.option_map()["ports"] = "lan2"
        self.assertEqual(st.build_target(model, "S3"), t)
        self.assertEqual(m.desired_sha256(model), digest)

    def test_list_value_rejects_duplicates_and_controls(self):
        with self.assertRaises(ValueError):
            st.ListValue(("wan", "wan"))
        with self.assertRaises(ValueError):
            st.ListValue(("wan\n",))

    def test_section_rejects_bad_names_and_duplicate_options(self):
        with self.assertRaises(ValueError):
            st.Section("network", "bad-name", "device", st.Origin.CREATE, ())
        with self.assertRaises(ValueError):
            st.Section("network", "x", "device", st.Origin.CREATE, (("a", "1"), ("a", "2")))
        with self.assertRaises(ValueError):
            st.Section("system", "@other", "system", st.Origin.UNIQUE, ())

    def test_secret_ref_repr_has_no_value(self):
        self.assertEqual(repr(st.SecretRef("zeon-work")), "<secret:zeon-work>")


class GatesTest(unittest.TestCase):
    """I1-C6: runtime effects are recorded as unverified gates."""

    def test_every_phase_has_gates(self):
        for stage in st.STAGES[1:]:
            self.assertTrue(st.PHASE_GATES[stage])
            for gate in st.PHASE_GATES[stage]:
                self.assertIn(gate.kind, ("PREREQUISITE", "VERIFY"))

    def test_required_runtime_gates(self):
        ids = {g.id for gates in st.PHASE_GATES.values() for g in gates}
        for required in ("V-PORT-DISABLE", "V-PORT-DISABLE-LAN2", "V-RADIO-ACTIVATION",
                         "V-RECOVERY-LISTENER", "V-CLAIM-RENAME", "V-BRLAN-CLAIM",
                         "V-FW-DEFAULTS-REMOVED", "V-BRIDGE-VLAN", "P-DROPBEAR-UNIQUE",
                         "P-BRLAN-UNIQUE", "P-FW-DEFAULTS", "P-S0-BASELINE", "P-RADIOS-OFF",
                         "V-MARKER-PACKAGE"):
            self.assertIn(required, ids)

    def ids(self, stage, kind):
        return [g.id for g in st.PHASE_GATES[stage] if g.kind == kind]

    def test_bridge_vlan_verified_isolated_before_cutover(self):
        """I1-R3: kernel VLAN membership is verified after S2 on the isolated device."""
        gate = {g.id: g for g in st.PHASE_GATES["S2"]}["V-BRIDGE-VLAN"]
        self.assertIn("I4", gate.milestone)
        self.assertIn("before M8e", gate.milestone)
        for phrase in ("wan and lan1 tagged", "10, 20, 30, 40 and 99", "no PVID",
                       "no VLAN 1", "before any production cutover"):
            self.assertIn(phrase, gate.text)
        self.assertIn("P-IP-BRIDGE-READY", self.ids("S2", "PREREQUISITE"))
        self.assertIn("P-TRUNK-VLAN-VERIFIED", self.ids("S4", "PREREQUISITE"))
        self.assertIn("V-BRIDGE-VLAN-PRODUCTION", self.ids("S4", "VERIFY"))

    def test_s4_and_s5_prerequisites(self):
        """I1-R4: removing the recovery path and activating radios require mandatory gates."""
        self.assertEqual(self.ids("S4", "PREREQUISITE"),
                         ["P-TRUNK-VLAN-VERIFIED", "P-FAILSAFE-TEST", "P-TOPOLOGY",
                          "P-MGMT-ACCESS-VERIFIED"])
        self.assertEqual(self.ids("S5", "PREREQUISITE"),
                         ["P-S4-CONFIRMED", "P-MGMT-ACCESS-VERIFIED", "P-TOPOLOGY"])
        model = load()
        for stage in ("S4", "S5"):
            text = {g.id: g.text for g in st.gates(model, stage)}["P-MGMT-ACCESS-VERIFIED"]
            for phrase in ("fresh SSH connection to 10.69.99.3", "Management VLAN 99",
                           "trusted device host identity", "administrative key",
                           "independent of the temporary lan2 recovery connection"):
                self.assertIn(phrase, text)
        self.assertNotIn("{", "".join(g.text for s in st.STAGES[1:] for g in st.gates(model, s)))

    def test_gates_for_s0_are_empty(self):
        self.assertEqual(st.gates(load(), "S0"), ())


class ExpectedBaselineTest(unittest.TestCase):
    """R18.5 / I1-C6: expected vs synthetic vs observed baselines."""

    def setUp(self):
        self.text = FIXTURE.read_text(encoding="utf-8")
        self.parsed = uci.parse_export(self.text)

    def check(self, text):
        return st.check_expected_s0(uci.parse_export(text), st.Provenance.SYNTHETIC_TEST)

    def test_fixture_is_labelled_synthetic(self):
        self.assertTrue(self.text.startswith("# SYNTHETIC"))
        self.assertIn("NOT an observed device export", self.text)
        for sec in self.parsed:
            for name, _ in sec.options + tuple((k, None) for k, _ in sec.lists):
                self.assertNotIn(name, st.HARDWARE_SPECIFIC_OPTIONS)

    def test_fixture_matches_but_never_authorizes(self):
        r = st.check_expected_s0(self.parsed, st.Provenance.SYNTHETIC_TEST)
        self.assertTrue(r.matches)
        self.assertTrue(r.expected_property_match)
        self.assertTrue(r.exact_synthetic_match)
        self.assertEqual(r.deviations, ())
        self.assertFalse(r.authorizes_mutation)
        self.assertIn("NOT APPROVED", r.approved_baseline)

    # ---- I1-R1 regressions: exact synthetic baseline

    def assertExact(self, text, fragment):
        r = self.check(text)
        self.assertFalse(r.exact_synthetic_match, "exact comparison accepted a mutation")
        self.assertTrue(any(fragment in d[1] for d in r.exact_deviations),
                        f"{fragment!r} not in {r.exact_deviations}")
        self.assertFalse(r.authorizes_mutation)
        return r

    def drop_section(self, header):
        start = self.text.index(header)
        end = self.text.find("\nconfig ", start + 1)
        nxt = self.text.find("\npackage ", start + 1)
        ends = [e for e in (end, nxt) if e != -1]
        stop = min(ends) if ends else len(self.text)
        return self.text[:start] + self.text[stop + 1:]

    def test_missing_firewall_rule(self):
        idx = self.text.index("\toption name 'Allow-Ping'")
        header = self.text.rindex("config rule", 0, idx)
        text = self.text[:header] + self.text[header:].split("\n\n", 1)[1]
        r = self.assertExact(text, "rule name=Allow-Ping: missing section")
        self.assertTrue(r.expected_property_match)  # the partial layer cannot see this

    def test_changed_rule_action(self):
        text = self.text.replace("option proto 'icmp'\n\toption icmp_type 'echo-request'\n"
                                 "\toption family 'ipv4'\n\toption target 'ACCEPT'",
                                 "option proto 'icmp'\n\toption icmp_type 'echo-request'\n"
                                 "\toption family 'ipv4'\n\toption target 'DROP'")
        self.assertNotEqual(text, self.text)
        self.assertExact(text, "rule name=Allow-Ping: option target missing or different")

    def test_changed_rule_source_zone(self):
        text = self.text.replace("option name 'Allow-IGMP'\n\toption src 'wan'",
                                 "option name 'Allow-IGMP'\n\toption src 'lan'")
        self.assertExact(text, "rule name=Allow-IGMP: option src missing or different")

    def test_extra_rule_option(self):
        text = self.text.replace("option name 'Allow-IGMP'\n",
                                 "option name 'Allow-IGMP'\n\toption dest 'lan'\n")
        self.assertExact(text, "rule name=Allow-IGMP: unexpected option dest")

    def test_additional_system_section(self):
        text = self.text.replace("package wireless\n",
                                 "config led 'extra'\n\toption name 'x'\n\npackage wireless\n")
        r = self.assertExact(text, "system: unexpected named led section")
        self.assertIn("E-SYSTEM", [d[0] for d in r.expected_property_deviations])

    def test_additional_anonymous_system_section(self):
        text = self.text.replace("package wireless\n",
                                 "config system\n\toption hostname 'second'\n\npackage wireless\n")
        r = self.assertExact(text, "system anonymous system: duplicate section")
        self.assertIn("E-SYSTEM", [d[0] for d in r.expected_property_deviations])

    def test_security_option_mutations(self):
        cases = [
            ("option PasswordAuth 'on'", "option PasswordAuth 'off'", "option PasswordAuth"),
            ("option Port '22'\n", "option Port '22'\n\toption GatewayPorts 'on'\n",
             "unexpected option GatewayPorts"),
            ("option input 'REJECT'\n\toption output 'ACCEPT'\n\toption forward 'REJECT'\n"
             "\toption synflood_protect", "option input 'ACCEPT'\n\toption output 'ACCEPT'\n"
             "\toption forward 'REJECT'\n\toption synflood_protect", "option input"),
            ("list network 'wan6'\n\toption input 'REJECT'", "list network 'wan6'\n"
             "\toption input 'ACCEPT'", "zone name=wan: option input"),
            ("option masq '1'", "option masq '0'", "option masq"),
            ("list network 'lan'\n\toption input 'ACCEPT'", "list network 'lan'\n"
             "\tlist network 'wan'\n\toption input 'ACCEPT'", "zone name=lan: list network"),
            ("option enable_server '0'", "option enable_server '1'", "option enable_server"),
            ("option ignore '1'", "option ignore '0'", "dhcp.wan: option ignore"),
            ("option src 'lan'\n\toption dest 'wan'", "option src 'wan'\n\toption dest 'lan'",
             "unexpected anonymous forwarding section"),
        ]
        for old, new, fragment in cases:
            with self.subTest(fragment=fragment):
                self.assertIn(old, self.text)
                self.assertExact(self.text.replace(old, new, 1), fragment)

    def test_missing_sections(self):
        self.assertExact(self.drop_section("config dhcp 'wan'"), "dhcp.wan: missing section")
        self.assertExact(self.drop_section("config interface 'loopback'"),
                         "network.loopback: missing section")

    def test_unexpected_package(self):
        r = self.assertExact(self.text + "\npackage uhttpd\n\nconfig uhttpd 'main'\n"
                             "\tlist listen_http '0.0.0.0:80'\n", "unexpected package uhttpd")
        self.assertNotIn("0.0.0.0:80", repr(r))

    def test_unknown_properties_documented(self):
        self.assertTrue(st.UNKNOWN_UNTIL_I2)
        joined = " ".join(st.UNKNOWN_UNTIL_I2)
        for phrase in ("firewall rule set", "channel", "NTP server list"):
            self.assertIn(phrase, joined)

    def test_observed_and_expected_provenance_refused(self):
        with self.assertRaises(st.StageError):
            st.check_expected_s0(self.parsed, st.Provenance.OBSERVED)
        with self.assertRaises(st.StageError):
            st.check_expected_s0(self.parsed, st.Provenance.EXPECTED_DOCUMENTED)

    def assertDeviation(self, text, expectation_id):
        r = self.check(text)
        self.assertIn(expectation_id, [d[0] for d in r.deviations])
        self.assertFalse(r.authorizes_mutation)
        return r

    def test_extra_firewall_rule(self):
        self.assertDeviation(self.text.replace(
            "package firewall\n",
            "package firewall\n\nconfig rule\n\toption name 'Allow-Custom'\n\toption target 'ACCEPT'\n"),
            "E-FW-DEFAULTS")

    def test_extra_dropbear_instance(self):
        self.assertDeviation(self.text.replace(
            "package system\n", "config dropbear 'second'\n\toption Port '2222'\n\npackage system\n"),
            "E-DROPBEAR")

    def test_br_lan_ports_differ(self):
        self.assertDeviation(self.text.replace("\tlist ports 'lan3'\n", ""), "E-NET-BRLAN")

    def test_radio_enabled(self):
        text = self.text.replace("option htmode 'HE80'\n\toption disabled '1'",
                                 "option htmode 'HE80'\n\toption disabled '0'")
        self.assertDeviation(text, "E-WIFI-RADIOS")

    def test_unexpected_radio_not_normalized_away(self):
        text = self.text.replace("config wifi-iface 'default_radio0'",
                                 "config wifi-device 'radio3'\n\toption band '6g'\n\toption disabled '1'\n\n"
                                 "config wifi-iface 'default_radio0'")
        self.assertDeviation(text, "E-WIFI-RADIOS")

    def test_unexpected_ssid_reported_without_values(self):
        extra = (f"config wifi-iface 'custom'\n\toption device 'radio1'\n\toption ssid 'Other'\n"
                 f"\toption encryption 'psk2'\n\toption key '{FAKE_PSK}'\n\n")
        r = self.assertDeviation(self.text.replace("config wifi-iface 'default_radio0'",
                                                   extra + "config wifi-iface 'default_radio0'"),
                                 "E-WIFI-IFACES")
        self.assertNotIn(FAKE_PSK, repr(r))

    def test_marker_present(self):
        self.assertDeviation(self.text + "\npackage ap_provision\n\nconfig state 'state'\n"
                             "\toption stage 'S1'\n", "E-NO-MARKER")

    def test_lan_address_differs(self):
        self.assertDeviation(self.text.replace("option ipaddr '192.168.1.1'",
                                               "option ipaddr '192.168.2.1'"), "E-NET-LAN")

    def test_parser_rejects_bad_input(self):
        for bad in ("config interface 'x'\n", "package network\noption a 'b'\n",
                    "package network\nconfig interface 'x'\n\toption a 'unterminated\n",
                    "package network\nconfig interface 'x'\n\toption a 'b'\n\toption a 'c'\n",
                    "package network\nbogus\n"):
            with self.assertRaises(uci.UciError):
                uci.parse_export(bad)


class ParserAmbiguityTest(unittest.TestCase):
    """I1-R7: ambiguous UCI export input is rejected, never normalized."""

    BAD = {
        "option then list": "package network\nconfig interface 'x'\n\toption a 'b'\n\tlist a 'c'\n",
        "list then option": "package network\nconfig interface 'x'\n\tlist a 'c'\n\toption a 'b'\n",
        "duplicate named section": "package network\nconfig interface 'x'\n\toption a 'b'\n"
                                   "config interface 'x'\n\toption a 'c'\n",
        "duplicate named section, other type": "package network\nconfig interface 'x'\n"
                                               "config device 'x'\n",
        "repeated package": "package network\nconfig interface 'x'\npackage dhcp\n"
                            "config dhcp 'y'\npackage network\nconfig interface 'z'\n",
    }

    def test_ambiguous_input_rejected_without_values(self):
        for label, text in self.BAD.items():
            with self.subTest(case=label):
                with self.assertRaises(uci.UciError) as ctx:
                    uci.parse_export(text.replace("'b'", f"'{FAKE_PSK}'"))
                self.assertNotIn(FAKE_PSK, str(ctx.exception))
                self.assertRegex(str(ctx.exception), r"^line \d+: ")

    def test_legitimate_repetition_accepted(self):
        text = ("package firewall\nconfig rule\n\toption name 'a'\nconfig rule\n\toption name 'b'\n"
                "config zone\n\tlist network 'lan'\n\tlist network 'lan'\n"
                "package network\nconfig interface 'x'\npackage dhcp\nconfig dhcp 'x'\n")
        parsed = uci.parse_export(text)
        self.assertEqual(len(parsed), 5)
        self.assertEqual(parsed[2].list("network"), ("lan", "lan"))
        self.assertEqual({(s.package, s.name) for s in parsed if s.name},
                         {("network", "x"), ("dhcp", "x")})


if __name__ == "__main__":
    unittest.main()
