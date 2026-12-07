"""Tests for scripts/openwrt_ap/render.py and uci.py quoting (offline previews, I1).

All credential-like values in this file are synthetic test data.
"""

import re
import sys
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.openwrt_ap import model as m  # noqa: E402
from scripts.openwrt_ap import render as r  # noqa: E402
from scripts.openwrt_ap import stages as st  # noqa: E402
from scripts.openwrt_ap import uci  # noqa: E402

SITE_TOML = REPO_ROOT / "sites" / "wroclaw_01" / "network" / "openwrt-ap.toml"
DEVICE_TOML = REPO_ROOT / "sites" / "wroclaw_01" / "network" / "xiaomi_01" / "desired" / "ap.toml"
GOLDEN = REPO_ROOT / "tests" / "fixtures" / "openwrt_ap" / "golden"
FAKE_PSK = "Zz9SyntheticPskValue01"


def load():
    return m.load_model(SITE_TOML, DEVICE_TOML, "wroclaw_01", "xiaomi_01")


def approved_ntp_model():
    """Model with O3 decided, accepted only by a SYNTHETIC test architecture (I1-R8)."""
    servers = ["ntp1.example.org", "ntp2.example.org"]
    site, dev = m.read_toml(SITE_TOML), m.read_toml(DEVICE_TOML)
    site["system"]["ntp"]["servers_decision"] = "approved"
    site["system"]["ntp"]["servers"] = servers
    model = m.build_model(site, dev, "wroclaw_01", "xiaomi_01")
    raw = m.canonical(m.APPROVED_SITES)
    raw["wroclaw_01"]["system"]["ntp_servers_decision"] = "approved"
    raw["wroclaw_01"]["system"]["ntp_servers"] = servers
    with mock.patch.object(m, "APPROVED_SITES", m.freeze(raw)):
        m.check_architecture(model)
    return model


def unresolved_ntp_model():
    """Model with O3 still open (SYNTHETIC; build_model only, as before the decision)."""
    site, dev = m.read_toml(SITE_TOML), m.read_toml(DEVICE_TOML)
    site["system"]["ntp"]["servers_decision"] = "unresolved"
    del site["system"]["ntp"]["servers"]
    return m.build_model(site, dev, "wroclaw_01", "xiaomi_01")


def reverse_tables(value):
    """Reverse the key order of every TOML table (mapping), recursively; lists unchanged."""
    if isinstance(value, dict):
        return {k: reverse_tables(v) for k, v in reversed(list(value.items()))}
    if isinstance(value, list):
        return [reverse_tables(v) for v in value]
    return value


def text(lines):
    return "\n".join(lines) + "\n"


class QuotingTest(unittest.TestCase):
    def test_quote(self):
        self.assertEqual(uci.quote("plain"), "'plain'")
        self.assertEqual(uci.quote("it's"), "'it'\\''s'")
        self.assertEqual(uci.quote("a b\\c"), "'a b\\c'")
        self.assertEqual(uci.quote(""), "''")

    def test_rejects_controls(self):
        for bad in ("a\nb", "a\rb", "a\x00b", "a\x1bb", "a\tb", "café"):
            with self.subTest(value=repr(bad)), self.assertRaises(uci.UciError) as ctx:
                uci.quote(bad)
            self.assertNotIn(bad, str(ctx.exception))

    def test_quote_roundtrip(self):
        for value in ("it's", "a b", "x'y'z"):
            self.assertEqual(uci.unquote(uci.quote(value)), value)


class GoldenTest(unittest.TestCase):
    def test_goldens(self):
        model = load()
        for stage in st.STAGES:
            with self.subTest(stage=stage):
                expected = (GOLDEN / f"render_{stage}.txt").read_text(encoding="ascii")
                self.assertEqual(text(r.render_phase(model, stage)), expected)

    def test_repeated_rendering_is_byte_identical(self):
        for stage in st.STAGES:
            outputs = {text(r.render_phase(load(), stage)) for _ in range(3)}
            outputs.add(text(r.render_phase(load(), stage)))
            self.assertEqual(len(outputs), 1)
            targets = {text(r.render_target(load(), stage)) for _ in range(3)}
            self.assertEqual(len(targets), 1)


class PreviewContentTest(unittest.TestCase):
    def setUp(self):
        self.model = load()
        self.deltas = {s: r.phase_delta(self.model, s) for s in st.STAGES[1:]}
        self.all_text = "".join(text(r.render_phase(self.model, s)) + text(r.render_target(self.model, s))
                                for s in st.STAGES) + text(r.render_check(self.model))

    def ops(self, stage, kind=None):
        return [o for o in self.deltas[stage] if kind is None or o.kind is kind]

    def test_labels_and_status_in_every_view(self):
        unresolved = unresolved_ntp_model()
        for stage in st.STAGES:
            for lines in (r.render_phase(self.model, stage), r.render_target(self.model, stage)):
                out = text(lines)
                self.assertTrue(out.startswith(r.HEADER))
                self.assertNotIn("NOT DEPLOYABLE", out)              # O3 approved
                self.assertNotIn("UNRESOLVED", out)
                self.assertIn(r.CREDENTIAL_FOOTER, out)
                self.assertIn(r.BASELINE_FOOTER, out)
            for lines in (r.render_phase(unresolved, stage), r.render_target(unresolved, stage)):
                out = text(lines)
                self.assertIn("NOT DEPLOYABLE -- unresolved owner decisions: O3", out)
                self.assertIn("UNRESOLVED                O3:", out)

    def test_no_ntp_server_operation_while_unresolved(self):
        unresolved = unresolved_ntp_model()
        for stage in st.STAGES[1:]:
            for op in r.phase_delta(unresolved, stage):
                self.assertFalse(op.package == "system" and op.option == "server")
        ops = [o for o in self.deltas["S1"] if o.package == "system" and o.option == "server"]
        self.assertEqual([(o.kind, o.value) for o in ops],
                         [(r.OpKind.REPLACE_LIST, ("0.pl.pool.ntp.org", "1.pl.pool.ntp.org"))])

    def test_approved_ntp_renders_list_replacement_and_no_unresolved(self):
        model = approved_ntp_model()
        ops = [o for o in r.phase_delta(model, "S1") if o.option == "server"]
        self.assertEqual(len(ops), 1)
        self.assertIs(ops[0].kind, r.OpKind.REPLACE_LIST)
        self.assertEqual(ops[0].value, ("ntp1.example.org", "ntp2.example.org"))
        out = text(r.render_phase(model, "S1"))
        self.assertNotIn("UNRESOLVED", out)
        self.assertNotIn("NOT DEPLOYABLE", out)

    def test_phase_scope(self):
        """I1-C6: a phase delta contains only operations of its own phase."""
        for stage in st.STAGES[1:]:
            for op in self.deltas[stage]:
                if op.kind not in (r.OpKind.PREREQUISITE, r.OpKind.VERIFY, r.OpKind.CONFIRM_MARKER):
                    self.assertIn(op.package, r.PHASE_SCOPE[stage])
        self.assertFalse([o for o in self.deltas["S2"] if o.package == "wireless"])
        self.assertFalse([o for o in self.deltas["S2"] if o.option == "key"])
        self.assertFalse([o for o in self.deltas["S1"] if o.package in ("network", "firewall")])

    def test_trunk_membership(self):
        lists = {(o.section, o.option): o.value for o in self.ops("S2", r.OpKind.REPLACE_LIST)}
        for vid in (10, 20, 30, 40, 99):
            self.assertEqual(lists[(f"vlan{vid}", "ports")], ("wan:t", "lan1:t"))
        self.assertEqual(lists[("br_trunk", "ports")], ("wan", "lan1"))
        self.assertEqual(lists[("br_lan", "ports")], ("lan2",))
        sections = {o.section for o in self.ops("S2", r.OpKind.SECTION)}
        self.assertNotIn("vlan1", sections)
        self.assertNotIn("'lan2:t'", self.all_text)
        self.assertNotIn("'lan3:t'", self.all_text)

    def test_vap_network_mapping(self):
        sets = {(o.section, o.option): o.value for o in self.ops("S3", r.OpKind.SET)}
        for vap, net in (("ap_iot", "iot"), ("ap_work", "work"), ("ap_home", "home"),
                         ("ap_guest5", "guest"), ("ap_management", "management"),
                         ("ap_guest24", "guest")):
            self.assertEqual(sets[(vap, "network")], net)
            self.assertEqual(sets[(vap, "key")], st.SecretRef(sets[(vap, "ssid")].lower()))

    def test_s5_has_no_credential_operations(self):
        self.assertFalse([o for o in self.deltas["S5"] if o.option == "key"])
        self.assertFalse([o for o in self.deltas["S4"] if o.option == "key"])
        deleted = {o.section for o in self.ops("S5", r.OpKind.DELETE_OPTION) if o.option == "disabled"}
        self.assertEqual(deleted, {"radio0", "radio1", "radio2"})

    def test_ownership(self):
        for stage, ops in self.deltas.items():
            for op in ops:
                if op.section:
                    self.assertIn((op.package, op.section), r.OWNED_SECTIONS)

    def test_no_duplicate_operations(self):
        for ops in self.deltas.values():
            keys = [(o.kind, o.package, o.section, o.option) for o in ops
                    if o.package not in ("", "files", "services")]
            self.assertEqual(len(keys), len(set(keys)))

    def test_no_hardware_options_or_indexed_sections(self):
        for ops in self.deltas.values():
            for op in ops:
                self.assertNotIn(op.option, st.HARDWARE_SPECIFIC_OPTIONS)
        body = "\n".join(line for stage in st.STAGES[1:]
                         for line in r.render_phase(self.model, stage))
        self.assertIsNone(re.search(r"@[a-z_-]+\[\d*\]", body))
        self.assertIsNone(re.search(r"\.(path|macaddr|ula_prefix)\b", body))

    def test_no_blind_list_additions(self):
        """I1-C5: owned lists are replaced, never extended."""
        for ops in self.deltas.values():
            self.assertFalse([o for o in ops if o.kind is r.OpKind.ADD_LIST_ITEM])

    def test_group_order_and_marker_semantics(self):
        """I1-R9: prerequisites, changes, verification, then the confirmation marker."""
        group = {r.OpKind.PREREQUISITE: 0, r.OpKind.VERIFY: 2, r.OpKind.CONFIRM_MARKER: 3}
        for stage, ops in self.deltas.items():
            ranks = [group.get(o.kind, 1) for o in ops]
            self.assertEqual(ranks, sorted(ranks), stage)
            markers = [o for o in ops if o.kind is r.OpKind.CONFIRM_MARKER]
            self.assertEqual(len(markers), 1)
            self.assertIs(ops[-1], markers[0])
            self.assertEqual(markers[0].value.stage, stage)
            self.assertFalse([o for o in ops if o.package == "ap_provision"
                              and o.kind is not r.OpKind.CONFIRM_MARKER])
        s1 = self.deltas["S1"]
        file_idx = [i for i, o in enumerate(s1) if o.kind is r.OpKind.FILE
                    and o.value.path == m.MARKER_FILE]
        self.assertEqual(len(file_idx), 1)
        self.assertLess(file_idx[0], len(s1) - 1)
        self.assertIn("V-MARKER-PACKAGE", [o.value.id for o in s1 if o.kind is r.OpKind.VERIFY])
        out = text(r.render_phase(self.model, "S1"))
        self.assertIn(r.ORDER_NOTE, out)
        self.assertIn("not proof that they succeeded", out)

    def test_marker_never_a_configuration_operation(self):
        target = st.build_target(self.model, "S1")
        for kind in (r.OpKind.SET, r.OpKind.CONFIRM_MARKER, r.OpKind.VERIFY):
            with self.assertRaises(r.RenderError):
                r.check_ops((r.Op(kind, "ap_provision", "state", "stage", "S1"),), target)

    def test_recovery_deletion_once_and_not_repeated(self):
        """I1-R2: S4 deletes each recovery section exactly once; S5 deletes nothing."""
        dels = [(o.package, o.section) for o in self.ops("S4", r.OpKind.DELETE_SECTION)]
        self.assertEqual(len(dels), len(set(dels)))
        self.assertEqual(set(dels), {("dropbear", "recovery"), ("firewall", "recovery_zone"),
                                     ("firewall", "recovery_ssh"), ("network", "lan"),
                                     ("network", "br_lan"), ("dhcp", "lan")})
        self.assertFalse(self.ops("S5", r.OpKind.DELETE_SECTION))
        self.assertFalse([o for o in self.deltas["S5"] if o.option == "key"])
        target = text(r.render_target(self.model, "S5"))
        for name in ("dropbear.recovery", "firewall.recovery_zone", "firewall.recovery_ssh"):
            self.assertIn(f"TARGET_ABSENT             {name} (required absent)", target)
        self.assertIn("disabled ABSENT (required)", target)

    def test_gates_are_unverified(self):
        for line in self.all_text.splitlines():
            if line.startswith(("PREREQUISITE", "VERIFY")):
                self.assertIn("NOT VERIFIED", line)

    def test_prerequisites_are_blocking(self):
        """I1-R4: every prerequisite is mandatory (blocking), never advisory, and precedes
        every change; nothing the phase itself creates is a prerequisite of that phase."""
        for stage, ops in self.deltas.items():
            kinds = [o.kind for o in ops]
            prereqs = [o for o in ops if o.kind is r.OpKind.PREREQUISITE]
            self.assertTrue(prereqs, stage)
            self.assertEqual(kinds[:len(prereqs)], [r.OpKind.PREREQUISITE] * len(prereqs))
            created = {o.value.path for o in ops if o.kind is r.OpKind.FILE}
            for op in prereqs:
                line = r.format_op(op)[0]
                self.assertIn("[MANDATORY;", line)
                self.assertNotRegex(line.lower(), r"advisory|warning|optional|recommended")
                self.assertFalse([p for p in created if p in op.value.text], op.value.id)

    def test_secret_values_never_in_preview(self):
        self.assertNotIn(FAKE_PSK, self.all_text)
        for line in self.all_text.splitlines():
            if ".key = " in line:
                self.assertRegex(line, r"\.key = <secret:zeon-[a-z]+>$")


class CanonicalOrderTest(unittest.TestCase):
    """I1-R5: semantically unordered TOML changes do not change hashes, targets or previews."""

    def test_reordered_tables_in_both_files(self):
        site, dev = m.read_toml(SITE_TOML), m.read_toml(DEVICE_TOML)
        a = m.build_model(site, dev, "wroclaw_01", "xiaomi_01")
        b = m.build_model(reverse_tables(site), reverse_tables(dev), "wroclaw_01", "xiaomi_01")
        m.check_architecture(a)
        m.check_architecture(b)
        # sanity: the reversal really changed the input order of order-sensitive tables
        self.assertNotEqual(list(site["vlan_interfaces"]), list(reverse_tables(site)["vlan_interfaces"]))
        self.assertNotEqual(list(dev["radios"]), list(reverse_tables(dev)["radios"]))
        self.assertEqual(m.desired_sha256(a), m.desired_sha256(b))
        for stage in st.STAGES:
            with self.subTest(stage=stage):
                if stage != "S0":
                    self.assertEqual(st.build_target(a, stage), st.build_target(b, stage))
                self.assertEqual(r.render_phase(a, stage), r.render_phase(b, stage))
                self.assertEqual(r.render_target(a, stage), r.render_target(b, stage))
        self.assertEqual(r.render_check(a), r.render_check(b))

    def test_single_table_reorders(self):
        base = m.load_model(SITE_TOML, DEVICE_TOML, "wroclaw_01", "xiaomi_01")
        for path in (("vlan_interfaces",), ("sysctl", "values"), ("credentials",), ("wifi",),
                     ("vaps",), ("management", "addresses"), ("platform", "radios")):
            with self.subTest(table=".".join(path)):
                site, dev = m.read_toml(SITE_TOML), m.read_toml(DEVICE_TOML)
                node = site
                for key in path[:-1]:
                    node = node[key]
                node[path[-1]] = dict(reversed(list(node[path[-1]].items())))
                other = m.build_model(site, dev, "wroclaw_01", "xiaomi_01")
                m.check_architecture(other)
                self.assertEqual(m.desired_sha256(other), m.desired_sha256(base))
                for stage in st.STAGES[1:]:
                    self.assertEqual(text(r.render_phase(other, stage)),
                                     text(r.render_phase(base, stage)))

    def test_ordered_lists_stay_meaningful(self):
        site, dev = m.read_toml(SITE_TOML), m.read_toml(DEVICE_TOML)
        site["management"]["dns"] = ["10.69.99.1"]
        site["services"]["enabled"] = list(reversed(site["services"]["enabled"]))
        model = m.build_model(site, dev, "wroclaw_01", "xiaomi_01")
        with self.assertRaises(m.ConfigError):
            m.check_architecture(model)  # the service list order is part of the approval


class DiffSemanticsTest(unittest.TestCase):
    """I1-C5: deterministic list semantics suitable for idempotent application."""

    def target(self, *secs, absent=()):
        return st.StageTarget(stage="S2", sections=tuple(secs), absent=tuple(absent),
                              default_deletions=(), files=(), services=(), overlays=(),
                              marker=None)

    def trunk(self, ports, **extra):
        opts = [("name", "br-trunk"), ("ports", st.ListValue(ports))]
        opts += list(extra.items())
        return st.Section("network", "br_trunk", "device", st.Origin.CREATE, tuple(opts))

    def test_identical_targets_produce_no_operations(self):
        t = self.target(self.trunk(("wan", "lan1")))
        self.assertEqual(r.diff_targets(t, t), ())

    def test_changed_list_is_one_complete_replacement(self):
        old = self.target(self.trunk(("wan",)))
        new = self.target(self.trunk(("wan", "lan1")))
        ops = r.diff_targets(old, new)
        self.assertEqual([(o.kind, o.option, o.value) for o in ops],
                         [(r.OpKind.REPLACE_LIST, "ports", ("wan", "lan1"))])
        back = r.diff_targets(new, old)
        self.assertEqual([(o.kind, o.value) for o in back], [(r.OpKind.REPLACE_LIST, ("wan",))])

    def test_reordered_list_is_replaced(self):
        ops = r.diff_targets(self.target(self.trunk(("wan", "lan1"))),
                             self.target(self.trunk(("lan1", "wan"))))
        self.assertEqual([o.kind for o in ops], [r.OpKind.REPLACE_LIST])

    def test_removed_list_is_deleted(self):
        old = self.target(self.trunk(("wan",)))
        new = self.target(st.Section("network", "br_trunk", "device", st.Origin.CREATE,
                                     (("name", "br-trunk"),), absent_options=("ports",)))
        ops = r.diff_targets(old, new)
        self.assertEqual([(o.kind, o.option) for o in ops], [(r.OpKind.DELETE_OPTION, "ports")])
        self.assertEqual(r.diff_targets(new, new), ())

    def test_undeclared_disappearance_rejected(self):
        """I1-R2: removal must be represented as declared absence."""
        old = self.target(self.trunk(("wan",)))
        with self.assertRaises(r.RenderError):
            r.diff_targets(old, self.target(st.Section("network", "br_trunk", "device",
                                                       st.Origin.CREATE, (("name", "br-trunk"),))))
        with self.assertRaises(r.RenderError):
            r.diff_targets(old, self.target())
        ops = r.diff_targets(old, self.target(absent=(("network", "br_trunk"),)))
        self.assertEqual([(o.kind, o.section, o.note) for o in ops],
                         [(r.OpKind.DELETE_SECTION, "br_trunk", "")])

    def test_absent_option_on_existing_section_deleted_if_present(self):
        sec = st.Section("dropbear", "main", "dropbear", st.Origin.CLAIM, (("Port", "22"),),
                         absent_options=("Interface",))
        ops = r.diff_targets(st.EMPTY_TARGET, self.target(sec))
        delete = [o for o in ops if o.kind is r.OpKind.DELETE_OPTION]
        self.assertEqual([(o.option, o.note) for o in delete],
                         [("Interface", "deleted only if present")])
        self.assertEqual(r.diff_targets(self.target(sec), self.target(sec)), ())

    def test_new_section_lists_are_replacements(self):
        ops = r.diff_targets(st.EMPTY_TARGET, self.target(self.trunk(("wan", "lan1"))))
        self.assertEqual([o.kind for o in ops], [r.OpKind.SECTION, r.OpKind.SET, r.OpKind.REPLACE_LIST])

    def test_add_list_item_rejected_on_owned_list(self):
        t = self.target(self.trunk(("wan", "lan1")))
        op = r.Op(r.OpKind.ADD_LIST_ITEM, "network", "br_trunk", "ports", "lan2")
        with self.assertRaises(r.RenderError):
            r.check_ops((op,), t)

    def test_duplicate_replacement_rejected(self):
        t = self.target(self.trunk(("wan",)))
        op = r.Op(r.OpKind.REPLACE_LIST, "network", "br_trunk", "ports", ("wan", "wan"))
        with self.assertRaises(r.RenderError):
            r.check_ops((op,), t)
        with self.assertRaises(r.RenderError):
            r.check_ops((r.Op(r.OpKind.SET, "network", "br_trunk", "name", "a"),) * 2, t)

    def test_unowned_section_rejected(self):
        evil = st.Section("network", "evil", "device", st.Origin.CREATE, (("name", "x"),))
        with self.assertRaises(r.RenderError):
            r.diff_targets(st.EMPTY_TARGET, self.target(evil))

    def test_duplicate_section_definition_rejected(self):
        with self.assertRaises(r.RenderError):
            r.diff_targets(st.EMPTY_TARGET, self.target(self.trunk(("wan",)), self.trunk(("lan1",))))

    def test_hardware_option_rejected(self):
        sec = st.Section("wireless", "radio0", "wifi-device", st.Origin.EXISTING,
                         (("path", "platform/soc"),))
        with self.assertRaises(r.RenderError):
            r.diff_targets(st.EMPTY_TARGET, self.target(sec))

    def test_secret_refs_compared_by_reference(self):
        def vap(ref):
            return st.Section("wireless", "ap_work", "wifi-iface", st.Origin.CREATE,
                              (("key", st.SecretRef(ref)),))
        self.assertEqual(r.diff_targets(self.target(vap("zeon-work")), self.target(vap("zeon-work"))), ())
        ops = r.diff_targets(self.target(vap("zeon-work")), self.target(vap("zeon-home")))
        self.assertEqual(len(ops), 1)


if __name__ == "__main__":
    unittest.main()
