"""Tests for scripts/openwrt_ap/model.py (configuration model, I1).

All credential-like values in this file are synthetic test data.
"""

import copy
import dataclasses
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.openwrt_ap import model as m  # noqa: E402

SITE_TOML = REPO_ROOT / "sites" / "wroclaw_01" / "network" / "openwrt-ap.toml"
DEVICE_TOML = REPO_ROOT / "sites" / "wroclaw_01" / "network" / "xiaomi_01" / "desired" / "ap.toml"
FAKE_PSK = "Zz9SyntheticPskValue01"  # synthetic, never a real credential


def raw_configs():
    return m.read_toml(SITE_TOML), m.read_toml(DEVICE_TOML)


def setp(tree, path, value):
    *head, last = path
    node = tree
    for key in head:
        node = node[key]
    if value is DELETE:
        del node[last]
    else:
        node[last] = value


DELETE = object()


def synthetic_approved_ntp_architecture(servers):
    """Patch APPROVED_SITES with a SYNTHETIC architecture in which O3 is decided (tests only)."""
    from unittest import mock
    raw = m.canonical(m.APPROVED_SITES)
    raw["wroclaw_01"]["system"]["ntp_servers_decision"] = "approved"
    raw["wroclaw_01"]["system"]["ntp_servers"] = list(servers)
    return mock.patch.object(m, "APPROVED_SITES", m.freeze(raw))


class ValidConfigTest(unittest.TestCase):
    def test_repository_configuration_loads(self):
        model = m.load_model(SITE_TOML, DEVICE_TOML, "wroclaw_01", "xiaomi_01")
        self.assertEqual(str(model.management_address), "10.69.99.3")
        self.assertEqual(model.trunk_ports(), ("wan", "lan1"))
        self.assertEqual(model.disabled_ports(), ("lan2", "lan3"))
        self.assertEqual(model.bridge.vlans, (10, 20, 30, 40, 99))
        # Canonical order (I1-R5): sorted by section name, independent of TOML order.
        self.assertEqual([v.section for v in model.vaps],
                         ["ap_guest24", "ap_guest5", "ap_home", "ap_iot", "ap_management", "ap_work"])
        self.assertEqual([r.radio for r in model.radios], ["radio0", "radio1", "radio2"])

    def test_o3_is_approved(self):
        """Owner decision O3 (2026-12-07): client on, server off, two Polish pool servers."""
        model = m.load_model(SITE_TOML, DEVICE_TOML, "wroclaw_01", "xiaomi_01")
        self.assertEqual(model.unresolved_decisions(), ())
        self.assertEqual((model.system.ntp.client, model.system.ntp.server), (True, False))
        self.assertEqual(model.system.ntp.servers, ("0.pl.pool.ntp.org", "1.pl.pool.ntp.org"))

    def test_desired_hash_is_stable(self):
        a = m.load_model(SITE_TOML, DEVICE_TOML, "wroclaw_01", "xiaomi_01")
        b = m.load_model(SITE_TOML, DEVICE_TOML, "wroclaw_01", "xiaomi_01")
        self.assertEqual(m.desired_sha256(a), m.desired_sha256(b))
        self.assertRegex(m.desired_sha256(a), r"^[0-9a-f]{64}$")


class GenericValidationTest(unittest.TestCase):
    """Layer 1: schema and internal consistency (build_model only)."""

    def assertRejected(self, path, value, expected_path_prefix, *, device=False):
        site, dev = raw_configs()
        setp(dev if device else site, path, value)
        with self.assertRaises(m.ConfigError) as ctx:
            m.build_model(site, dev, "wroclaw_01", "xiaomi_01")
        self.assertTrue(ctx.exception.path.startswith(expected_path_prefix),
                        f"{ctx.exception.path!r} does not start with {expected_path_prefix!r}")
        return ctx.exception

    def test_schema_version(self):
        self.assertRejected(["schema"], 2, "site_profile.schema")

    def test_bool_is_not_int(self):
        self.assertRejected(["schema"], True, "site_profile.schema")

    def test_int_is_not_bool(self):
        self.assertRejected(["security", "wps"], 0, "site_profile.security.wps")

    def test_unknown_top_level_key(self):
        self.assertRejected(["extra"], 1, "site_profile.<key>")

    def test_unknown_nested_key(self):
        self.assertRejected(["radios", "main5", "txpower"], 20, "device.radios.main5.<key>",
                            device=True)

    def test_unknown_key_name_is_never_echoed(self):
        exc = self.assertRejected(["wifi", "work", FAKE_PSK], "x", "site_profile.wifi.work.<key>")
        self.assertNotIn(FAKE_PSK, str(exc))
        exc = self.assertRejected([FAKE_PSK], {"a": 1}, "site_profile")
        self.assertNotIn(FAKE_PSK, str(exc))

    def test_missing_key(self):
        self.assertRejected(["firewall", "input"], DELETE, "site_profile.firewall.input")
        self.assertRejected(["provisioning"], DELETE, "device.provisioning", device=True)

    def test_site_and_device_mismatch(self):
        site, dev = raw_configs()
        with self.assertRaises(m.ConfigError):
            m.build_model(site, dev, "wroclaw_01", "xiaomi_02")
        with self.assertRaises(m.ConfigError):
            m.build_model(site, dev, "krakow_01", "xiaomi_01")

    def test_invalid_identifiers(self):
        site, dev = raw_configs()
        for bad in ("../wroclaw_01", "wroclaw_01/..", "", "Wroclaw_01", "wroclaw_1"):
            with self.assertRaises(m.ConfigError):
                m.build_model(site, dev, bad, "xiaomi_01")

    def test_vlan_one_rejected(self):
        self.assertRejected(["bridge", "vlans"], [1, 10, 20, 30, 40, 99], "site_profile.bridge.vlans")

    def test_vlan_out_of_range(self):
        self.assertRejected(["vlan_interfaces", "work"], 5000, "site_profile.vlan_interfaces.work")

    def test_duplicate_vlans(self):
        self.assertRejected(["bridge", "vlans"], [10, 10, 20, 30, 40, 99], "site_profile.bridge.vlans")

    def test_bridge_interface_mismatch(self):
        self.assertRejected(["bridge", "vlans"], [10, 20, 30, 40], "site_profile.vlan_interfaces")

    def test_management_address_checks(self):
        for addr in ("10.69.99.0", "10.69.99.255", "10.69.98.3", "10.69.99.1"):
            with self.subTest(addr=addr):
                self.assertRejected(["management", "addresses", "xiaomi_01"], addr,
                                    "site_profile.management")

    def test_ports(self):
        self.assertRejected(["ports", "lan3"], DELETE, "device.ports.lan3", device=True)
        self.assertRejected(["ports", "lan4"], "trunk", "device.ports.<key>", device=True)
        self.assertRejected(["ports", "lan1"], "access", "device.ports.lan1", device=True)
        site, dev = raw_configs()
        dev["ports"] = {"wan": "disabled", "lan1": "disabled", "lan2": "disabled", "lan3": "disabled"}
        with self.assertRaises(m.ConfigError):
            m.build_model(site, dev, "wroclaw_01", "xiaomi_01")

    def test_recovery_port_must_be_final_disabled(self):
        site, dev = raw_configs()
        dev["provisioning"]["recovery_port"] = "lan1"
        with self.assertRaises(m.ConfigError) as ctx:
            m.build_model(site, dev, "wroclaw_01", "xiaomi_01")
        self.assertEqual(ctx.exception.path, "device.provisioning.recovery_port")

    def test_recovery_address_must_not_overlap_management(self):
        self.assertRejected(["provisioning", "recovery_address"], "10.69.99.200",
                            "device.provisioning.recovery_address", device=True)

    def test_radio_checks(self):
        cases = [
            (["radios", "guest24", "radio"], "radio0", "device.radios"),   # duplicate radio
            (["radios", "iot24", "radio"], "radio1", "device.radios"),     # band mismatch
            (["radios", "main5", "channel"], 52, "device.radios.main5.channel"),   # DFS
            (["radios", "main5", "htmode"], "HE160", "device.radios.main5.htmode"),
            (["radios", "iot24", "channel"], 14, "device.radios.iot24.channel"),
            (["radios", "iot24", "htmode"], "HT40", "device.radios.iot24.htmode"),
            (["radios", "main5", "enabled"], False, "device.radios.main5.enabled"),
            (["radios", "extra"], {"radio": "radio2", "channel": 6, "htmode": "HE20",
                                   "enabled": True}, "device.radios.<key>"),
        ]
        for path, value, prefix in cases:
            with self.subTest(path=path):
                self.assertRejected(path, value, prefix, device=True)

    def test_security_flags(self):
        for flag in ("wps", "wpa3", "ieee80211r", "hidden", "dfs_allowed"):
            with self.subTest(flag=flag):
                self.assertRejected(["security", flag], True, f"site_profile.security.{flag}")
        self.assertRejected(["security", "encryption"], "sae", "site_profile.security.encryption")

    def test_password_auth_rejected(self):
        self.assertRejected(["ssh", "password_auth"], True, "site_profile.ssh")

    def test_forbidden_secret_material(self):
        exc = self.assertRejected(["wifi", "work", "psk"], FAKE_PSK, "site_profile.wifi.work.psk")
        self.assertNotIn(FAKE_PSK, str(exc))
        exc = self.assertRejected(["hostname"], FAKE_PSK, "device.hostname", device=True)
        self.assertNotIn(FAKE_PSK, str(exc))
        self.assertRejected(["hostname"], "-----BEGIN OPENSSH PRIVATE KEY-----", "device.hostname",
                            device=True)
        self.assertRejected(["hostname"], "02:00:00:00:00:01", "device.hostname", device=True)
        self.assertRejected(["hostname"], "xiaomi01\n", "device.hostname", device=True)

    def test_ntp_decision_states(self):
        self.assertRejected(["system", "ntp", "servers_decision"], "unresolved",
                            "site_profile.system.ntp.servers")      # servers present
        self.assertRejected(["system", "ntp", "servers"], DELETE,
                            "site_profile.system.ntp.servers")      # approved without servers
        self.assertRejected(["system", "ntp", "servers_decision"], "maybe",
                            "site_profile.system.ntp.servers_decision")

    def test_ntp_approved_path_is_supported_generically(self):
        site, dev = raw_configs()
        site["system"]["ntp"]["servers_decision"] = "approved"
        site["system"]["ntp"]["servers"] = ["ntp.example.org"]
        model = m.build_model(site, dev, "wroclaw_01", "xiaomi_01")
        self.assertEqual(model.unresolved_decisions(), ())
        self.assertEqual(model.system.ntp.servers, ("ntp.example.org",))
        # I1-R8: a TOML edit alone cannot resolve O3.
        with self.assertRaises(m.ConfigError) as ctx:
            m.check_architecture(model)
        self.assertEqual(ctx.exception.path, "architecture.system.ntp.servers_decision")
        # Accepted only by a (synthetic) architecture that records the decision.
        with synthetic_approved_ntp_architecture(["ntp.example.org"]):
            m.check_architecture(model)
        with synthetic_approved_ntp_architecture(["other.example.org"]):
            with self.assertRaises(m.ConfigError):
                m.check_architecture(model)

    def test_credential_policy_bounds(self):
        self.assertRejected(["credentials", "zeon-iot", "length"], 7,
                            "site_profile.credentials.zeon-iot.length")
        self.assertRejected(["wifi", "iot", "secret_ref"], "zeon-other",
                            "site_profile.wifi.iot.secret_ref")

    def test_syntax_error_does_not_echo_content(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.toml"
            path.write_text(f'hostname = "{FAKE_PSK}\n', encoding="utf-8")
            with self.assertRaises(m.ConfigError) as ctx:
                m.read_toml(path)
            self.assertNotIn(FAKE_PSK, str(ctx.exception))
            self.assertIn("TOML syntax error", ctx.exception.reason)


class ArchitectureValidationTest(unittest.TestCase):
    """Layer 2 (I1-C1): generically valid configurations that violate the approved
    architecture are accepted by build_model and rejected by check_architecture."""

    CASES = [
        ("lan3 trunk", True, ["ports", "lan3"], "trunk"),
        ("lan1 disabled", True, ["ports", "lan1"], "disabled"),
        ("other recovery port", True, ["provisioning", "recovery_port"], "lan3"),
        ("other recovery address", True, ["provisioning", "recovery_address"], "192.168.2.1"),
        ("other recovery prefix", True, ["provisioning", "recovery_prefix"], 25),
        ("other hostname", True, ["hostname"], "ap01"),
        ("iot channel", True, ["radios", "iot24", "channel"], 6),
        ("iot width", True, ["radios", "iot24", "htmode"], "HE20"),
        ("main channel", True, ["radios", "main5", "channel"], 44),
        ("main width", True, ["radios", "main5", "htmode"], "HE40"),
        ("guest channel", True, ["radios", "guest24", "channel"], 6),
        ("ssid", False, ["wifi", "work", "ssid"], "Zeon-Work2"),
        ("guest isolation", False, ["wifi", "guest", "isolate"], False),
        ("guest bridge isolation", False, ["wifi", "guest", "bridge_isolate"], False),
        ("work isolation", False, ["wifi", "work", "isolate"], True),
        ("radio role swap", False, ["vaps", "ap_iot", "radio_role"], "guest24"),
        ("credential length", False, ["credentials", "zeon-work", "length"], 20),
        ("management random", False, ["credentials", "zeon-management", "random_required"], False),
        ("management length", False, ["credentials", "zeon-management", "length"], 24),
        ("management address", False, ["management", "addresses", "xiaomi_01"], "10.69.99.30"),
        ("dns", False, ["management", "dns"], ["10.69.99.2"]),
        ("ntp server on", False, ["system", "ntp", "server"], True),
        ("timezone", False, ["system", "zonename"], "Europe/Berlin"),
        ("country", False, ["security", "country"], "DE"),
        ("firewall input", False, ["firewall", "input"], "ACCEPT"),
        ("ssh port", False, ["ssh", "port"], 2222),
        ("ping off", False, ["firewall", "management_icmpv4_echo"], False),
        ("service policy", False, ["services", "enabled"], ["dropbear", "firewall", "sysntpd", "uhttpd"]),
        ("sysctl", False, ["sysctl", "values", "net.ipv4.ip_forward"], 1),
        ("validation package", False, ["packages", "validation"], []),
        ("firmware", False, ["platform", "openwrt_version"], "25.12.7"),
    ]

    def test_architecture_violations(self):
        for name, device, path, value in self.CASES:
            with self.subTest(case=name):
                site, dev = raw_configs()
                setp(dev if device else site, path, value)
                if name == "service policy":
                    site["services"]["disabled"] = ["dnsmasq", "odhcpd"]
                if name == "radio role swap":
                    site["vaps"]["ap_guest24"]["radio_role"] = "iot24"
                model = m.build_model(site, dev, "wroclaw_01", "xiaomi_01")  # generic: valid
                with self.assertRaises(m.ConfigError) as ctx:
                    m.check_architecture(model)
                self.assertTrue(ctx.exception.path.startswith("architecture"))

    def test_toml_edit_cannot_resolve_o3(self):
        site, dev = raw_configs()
        site["system"]["ntp"]["servers_decision"] = "approved"
        site["system"]["ntp"]["servers"] = ["0.pl.pool.ntp.org"]
        model = m.build_model(site, dev, "wroclaw_01", "xiaomi_01")
        with self.assertRaises(m.ConfigError) as ctx:
            m.check_architecture(model)
        self.assertEqual(ctx.exception.path, "architecture.system.ntp.servers_decision")

    def test_extra_vlan_rejected(self):
        site, dev = raw_configs()
        site["bridge"]["vlans"] = [10, 20, 30, 40, 50, 99]
        site["vlan_interfaces"]["lab"] = 50
        model = m.build_model(site, dev, "wroclaw_01", "xiaomi_01")
        with self.assertRaises(m.ConfigError) as ctx:
            m.check_architecture(model)
        self.assertEqual(ctx.exception.path, "architecture.bridge")

    def test_swapped_ssid_vlan_mapping_rejected(self):
        site, dev = raw_configs()
        site["wifi"]["work"]["interface"], site["wifi"]["home"]["interface"] = "home", "work"
        model = m.build_model(site, dev, "wroclaw_01", "xiaomi_01")
        with self.assertRaises(m.ConfigError):
            m.check_architecture(model)

    def test_unknown_device_has_no_approved_architecture(self):
        site, dev = raw_configs()
        dev["device"] = "xiaomi_02"
        dev["hostname"] = "xiaomi02"
        model = m.build_model(site, dev, "wroclaw_01", "xiaomi_02")
        with self.assertRaises(m.ConfigError) as ctx:
            m.check_architecture(model)
        self.assertEqual(ctx.exception.path, "architecture.device")


class ImmutabilityTest(unittest.TestCase):
    """I1-C4: the validated model is deeply immutable."""

    def setUp(self):
        self.model = m.load_model(SITE_TOML, DEVICE_TOML, "wroclaw_01", "xiaomi_01")
        self.digest = m.desired_sha256(self.model)

    def tearDown(self):
        self.assertEqual(m.desired_sha256(self.model), self.digest)

    def test_nested_mutation_attempts_fail(self):
        model = self.model
        attempts = [
            lambda: setattr(model, "hostname", "x"),
            lambda: setattr(model.management, "vlan", 98),
            lambda: model.ports.__setitem__("lan2", "trunk"),
            lambda: model.vlan_interfaces.__setitem__("work", 11),
            lambda: model.management.addresses.__setitem__("xiaomi_01", "x"),
            lambda: model.platform.radios.__delitem__("radio0"),
            lambda: model.ports._data.__setitem__("lan2", "trunk"),
            lambda: setattr(model.ports, "_data", {}),
            lambda: model.bridge.vlans.append(50),
            lambda: setattr(model.wifi["guest"], "isolate", False),
            lambda: setattr(model.radios[0], "channel", 6),
            lambda: setattr(model.credentials["zeon-work"], "length", 8),
            lambda: m.APPROVED_SITES["wroclaw_01"]["devices"].__setitem__("evil_01", {}),
        ]
        for attempt in attempts:
            with self.assertRaises((AttributeError, TypeError, dataclasses.FrozenInstanceError)):
                attempt()

    def test_deepcopy_is_equal_and_independent(self):
        clone = copy.deepcopy(self.model)
        self.assertEqual(clone, self.model)
        self.assertEqual(m.desired_sha256(clone), self.digest)


class FrozenMapContractTest(unittest.TestCase):
    """I1-R6: equality ignores input order and FrozenMap is unhashable."""

    def test_equal_maps_iterate_identically(self):
        a = m.FrozenMap([("b", 1), ("a", 2)])
        b = m.FrozenMap([("a", 2), ("b", 1)])
        self.assertEqual(a, b)
        self.assertEqual(list(a), list(b))
        self.assertEqual(list(a.items()), [("a", 2), ("b", 1)])

    def test_unhashable(self):
        with self.assertRaises(TypeError):
            hash(m.FrozenMap([("a", 1)]))
        with self.assertRaises(TypeError):
            {m.FrozenMap()}  # noqa: B018

    def test_models_containing_maps_are_unhashable(self):
        model = m.load_model(SITE_TOML, DEVICE_TOML, "wroclaw_01", "xiaomi_01")
        for obj in (model, model.platform, model.management, model.sysctl):
            with self.subTest(type=type(obj).__name__), self.assertRaises(TypeError):
                hash(obj)
        # Map-free value objects stay hashable.
        hash(model.radios[0])
        hash(model.vaps[0])

    def test_hash_digest_unchanged_by_input_order(self):
        site, dev = raw_configs()
        a = m.build_model(site, dev, "wroclaw_01", "xiaomi_01")
        site["management"]["addresses"] = dict(reversed(list(site["management"]["addresses"].items())))
        b = m.build_model(site, dev, "wroclaw_01", "xiaomi_01")
        self.assertEqual(a, b)
        self.assertEqual(m.desired_sha256(a), m.desired_sha256(b))


class CredentialCheckTest(unittest.TestCase):
    """R16: presence and policy compliance only; equality and parity are never verified."""

    def setUp(self):
        self.model = m.load_model(SITE_TOML, DEVICE_TOML, "wroclaw_01", "xiaomi_01")

    def test_lengths(self):
        lengths = {ref: p.length for ref, p in self.model.credentials.items()}
        self.assertEqual(lengths, {"zeon-work": 16, "zeon-home": 16, "zeon-iot": 8,
                                   "zeon-guest": 8, "zeon-management": 32})
        guest_refs = {self.model.wifi[v.wifi].secret_ref for v in self.model.vaps
                      if v.wifi == "guest"}
        self.assertEqual(guest_refs, {"zeon-guest"})

    def test_compliant_value(self):
        r = m.check_credential(self.model.credentials["zeon-iot"], "Syn7h3t!")
        self.assertTrue(r.present)
        self.assertTrue(r.policy_compliant)
        self.assertIs(r.exact_equality, m.Verification.NOT_VERIFIED)
        self.assertIs(r.cross_ap_parity, m.Verification.NOT_VERIFIED)
        self.assertNotIn("Syn7h3t!", repr(r))

    def test_non_compliant_values(self):
        pol = self.model.credentials["zeon-work"]
        for value in ("short", "x" * 17, "Syntheticévalue1", "Synthetic\tvalue12"):
            with self.subTest(length=len(value)):
                r = m.check_credential(pol, value)
                self.assertTrue(r.present)
                self.assertFalse(r.policy_compliant)
        r = m.check_credential(pol, None)
        self.assertFalse(r.present)
        self.assertFalse(r.policy_compliant)
        self.assertFalse(m.check_credential(pol, "").present)

    def test_randomness_is_not_provable(self):
        r = m.check_credential(self.model.credentials["zeon-management"], FAKE_PSK + "0123456789")
        self.assertEqual(r.randomness, "not provable from a value")
        self.assertTrue(r.policy_compliant)
        self.assertNotIn(FAKE_PSK, repr(r))


if __name__ == "__main__":
    unittest.main()
