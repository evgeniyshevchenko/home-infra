"""Comparison blocks, source-stage detection, read-only plan, proposal and baseline binding
(I2-R7, I2-R8, I2-R12). The approved baseline used here is the SYNTHETIC abridged baseline
(``stages.synthetic_s0_baseline``) injected as a parameter; ``stages.APPROVED_S0`` itself
stays empty (tested). Observed stages S1-S5 are synthesized by a TEST-ONLY applier below; it
is not device code and nothing applies configuration to a device."""

import dataclasses
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from openwrt_ap_i2_support import (FAKE_SECRET, REPO_ROOT, device_outputs, ed25519_blob,  # noqa: E402
                                   temp_home)

from scripts.openwrt_ap import binding as bd  # noqa: E402
from scripts.openwrt_ap import compare as cmp  # noqa: E402
from scripts.openwrt_ap import model as m  # noqa: E402
from scripts.openwrt_ap import observe as ob  # noqa: E402
from scripts.openwrt_ap import stages as st  # noqa: E402
from scripts.openwrt_ap.uci import ParsedSection  # noqa: E402

MODEL = m.load_model(REPO_ROOT / "sites/wroclaw_01/network/openwrt-ap.toml",
                     REPO_ROOT / "sites/wroclaw_01/network/xiaomi_01/desired/ap.toml",
                     "wroclaw_01", "xiaomi_01")
SPEC = st.synthetic_s0_baseline(dict(MODEL.platform.radios))


def s0_state():
    out = device_outputs()
    return ob.observe(lambda k: out[k]).state


def with_section(state, package, section):
    """Replace or add one section in a copy of the observed exports."""
    exports = dict(state.exports)
    exports[package] = exports[package] + (section,)
    return dataclasses.replace(state, exports=exports)


def replace_sections(state, fn):
    exports = {}
    for s in state.sections():
        exports.setdefault(s.package, []).append(fn(s))
    return dataclasses.replace(state, exports={k: tuple(v) for k, v in exports.items()})


def _set(sec: ParsedSection, target: st.Section, name):
    opts = dict(sec.options) if sec else {}
    lists = dict(sec.lists) if sec else {}
    for k, v in target.options:
        if isinstance(v, st.ListValue):
            lists[k] = v.items
            opts.pop(k, None)
        elif isinstance(v, st.SecretRef):
            opts[k] = FAKE_SECRET
        else:
            opts[k] = v
            lists.pop(k, None)
    for k in target.absent_options:
        opts.pop(k, None)
        lists.pop(k, None)
    return ParsedSection(target.package, target.type, name, tuple(opts.items()), tuple(lists.items()))


def synthesize(stage: str):
    """TEST-ONLY: the synthetic S0 observation with the I1 target of ``stage`` applied."""
    state = s0_state()
    if stage == "S0":
        return state
    secs = list(state.sections())
    for n in range(1, st.STAGES.index(stage) + 1):   # cumulative, like real transitions
        secs = _apply(secs, st.build_target(MODEL, st.STAGES[n]))
    exports = {}
    for s in secs:
        exports.setdefault(s.package, []).append(s)
    marker = (ParsedSection("ap_provision", "state", "state", (("stage", stage),), ()),)
    return dataclasses.replace(state, exports={k: tuple(v) for k, v in exports.items()},
                               marker=marker)


def _apply(secs, t):
    for ts in t.sections:
        if ts.origin is st.Origin.UNIQUE:
            idx = [i for i, s in enumerate(secs) if s.package == ts.package and s.type == ts.type
                   and s.name is None]
            secs[idx[0]] = _set(secs[idx[0]], ts, None)
        elif ts.origin is st.Origin.CLAIM:
            named = [i for i, s in enumerate(secs) if (s.package, s.name) == (ts.package, ts.name)]
            idx = named or [i for i, s in enumerate(secs) if s.package == ts.package
                            and s.type == ts.type and s.name is None
                            and all(s.option(k) == v for k, v in ts.claim_match)]
            secs[idx[0]] = _set(secs[idx[0]], ts, ts.name)
        elif ts.origin is st.Origin.EXISTING:
            idx = [i for i, s in enumerate(secs) if (s.package, s.name) == (ts.package, ts.name)]
            secs[idx[0]] = _set(secs[idx[0]], ts, ts.name)
        else:
            idx = [i for i, s in enumerate(secs) if (s.package, s.name) == (ts.package, ts.name)]
            if idx:
                secs[idx[0]] = _set(secs[idx[0]], ts, ts.name)
            else:
                secs.append(_set(None, ts, ts.name))
    secs = [s for s in secs if (s.package, s.name) not in set(t.absent)]
    for d in t.default_deletions:
        secs = [s for s in secs if not (s.package == d.package and s.name is None and s.type in d.types)]
    return secs


class BlocksTest(unittest.TestCase):
    def test_approved_s0_is_empty_and_refuses(self):
        self.assertEqual(st.APPROVED_S0, ())
        with self.assertRaises(cmp.CompareError):
            cmp.compare_approved(s0_state(), st.APPROVED_S0)
        with self.assertRaises(cmp.CompareError):
            cmp.compare_stage(s0_state(), MODEL, st.APPROVED_S0, "S1")

    def test_expected_block(self):
        c = cmp.compare_expected(s0_state(), MODEL)
        self.assertTrue(c.matches)
        self.assertIn("hardware-specific option macaddr", c.not_compared)

    def test_approved_block_with_synthetic_spec(self):
        c = cmp.compare_approved(s0_state(), SPEC)
        self.assertTrue(c.matches, c.deviations)
        self.assertTrue(c.not_compared)   # names listed only in other=() are NOT_COMPARED
        self.assertIn("NOT_COMPARED", "\n".join(c.lines()))

    def test_deviation_names_no_values(self):
        state = synthesize("S0")
        secs = [dataclasses.replace(s, options=s.options + (("hostname_extra", FAKE_SECRET),))
                if s.package == "system" and s.type == "system" else s for s in state.sections()]
        exports = {}
        for s in secs:
            exports.setdefault(s.package, []).append(s)
        state = dataclasses.replace(state, exports={k: tuple(v) for k, v in exports.items()})
        c = cmp.compare_approved(state, SPEC)
        self.assertFalse(c.matches)
        self.assertNotIn(FAKE_SECRET, "\n".join(c.lines()))

    def test_digest_stable(self):
        self.assertEqual(cmp.baseline_digest(SPEC), cmp.baseline_digest(tuple(SPEC)))
        self.assertNotEqual(cmp.baseline_digest(SPEC), cmp.baseline_digest(SPEC[:-1]))


class StageDetectionTest(unittest.TestCase):
    def test_each_stage_detected_uniquely(self):
        for stage in st.STAGES:
            with self.subTest(stage=stage):
                state = synthesize(stage)
                if stage == "S0":
                    state = dataclasses.replace(state, marker=None)
                src, comps = cmp.detect_stage(state, MODEL, SPEC)
                self.assertEqual(src, stage)
                matching = [c for c in comps if c.matches]
                self.assertEqual(len(matching), 1)

    def test_secret_values_are_not_compared_never_equal(self):
        c = cmp.compare_stage(synthesize("S3"), MODEL, SPEC, "S3")
        self.assertTrue(c.matches)
        self.assertTrue(any("(credential)" in x for x in c.not_compared))
        self.assertNotIn(FAKE_SECRET, "\n".join(c.lines()))

    def test_marker_is_cross_check_only(self):
        state = dataclasses.replace(synthesize("S1"), marker=(ParsedSection(
            "ap_provision", "state", "state", (("stage", "S2"),), ()),))
        with self.assertRaises(cmp.CompareError):
            cmp.detect_stage(state, MODEL, SPEC)
        # a marker alone never makes S0 look like S1
        s0 = dataclasses.replace(synthesize("S0"), marker=(ParsedSection(
            "ap_provision", "state", "state", (("stage", "S1"),), ()),))
        with self.assertRaises(cmp.CompareError):
            cmp.detect_stage(s0, MODEL, SPEC)

    def test_partial_stage_matches_nothing(self):
        state = synthesize("S1")
        secs = [s for s in state.sections() if not (s.package == "dropbear")]
        exports = {}
        for s in secs:
            exports.setdefault(s.package, []).append(s)
        state = dataclasses.replace(state, exports={k: tuple(v) for k, v in exports.items()})
        with self.assertRaises(cmp.CompareError):
            cmp.detect_stage(state, MODEL, SPEC)

    def test_plan_only_adjacent_and_never_executed(self):
        lines = cmp.plan_lines(MODEL, "S1", "S2")
        self.assertIn("NOT EXECUTED", lines[0])
        self.assertTrue(any("UNRESOLVED O3" in ln for ln in lines))
        for bad in (("S1", "S3"), ("S2", "S1"), ("S5", "S5"), ("S1", "S1")):
            with self.subTest(bad=bad), self.assertRaises((cmp.CompareError, st.StageError)):
                cmp.plan_lines(MODEL, *bad)


class ProposalTest(unittest.TestCase):
    def test_proposal_has_no_withheld_values(self):
        spec = cmp.propose(s0_state(), MODEL)
        text = "\n".join(cmp.proposal_lines(spec))
        self.assertIn("NOT approved", text)
        ssid_entries = [b for b in spec if b.type == "wifi-iface"]
        self.assertTrue(all("ssid" in b.other for b in ssid_entries))
        self.assertTrue(cmp.compare_approved(s0_state(), spec).matches)

    def test_unexpected_names_not_proposable(self):
        state = s0_state()
        bad = ParsedSection("network", "interface", FAKE_SECRET.lower()[:20], (("proto", "none"),), ())
        state = dataclasses.replace(state, exports={**state.exports,
                                                    "network": state.exports["network"] + (bad,)})
        with self.assertRaises(cmp.CompareError) as cm:
            cmp.propose(state, MODEL)
        self.assertNotIn(FAKE_SECRET.lower()[:20], str(cm.exception))

    def test_unexpected_section_type_not_proposable(self):
        """F2 follow-up: an unknown section type never reaches proposal_lines()."""
        state = with_section(s0_state(), "network",
                             ParsedSection("network", FAKE_SECRET.lower(), None, (), ()))
        with self.assertRaises(cmp.CompareError) as cm:
            cmp.propose(state, MODEL)
        self.assertEqual(str(cm.exception),
                         "observation contains unexpected section types; not proposable")
        self.assertNotIn(FAKE_SECRET.lower(), str(cm.exception))


class IdentifierSanitizationTest(unittest.TestCase):
    """F2: unexpected remote section types and option names never reach diagnostics."""
    BAD = FAKE_SECRET.lower()          # syntactically valid UCI identifier, adversarial

    def assert_clean(self, comp):
        text = "\n".join(comp.lines())
        self.assertNotIn(self.BAD, text)
        self.assertNotIn(FAKE_SECRET, text)
        return text

    def test_approved_unexpected_type_and_option(self):
        state = with_section(s0_state(), "network",
                             ParsedSection("network", self.BAD, None, ((self.BAD, "x"),), ()))
        state = replace_sections(state, lambda s: dataclasses.replace(
            s, options=s.options + ((self.BAD, "1"),), lists=s.lists + ((self.BAD + "l", ("a",)),))
            if s.package == "dropbear" else s)
        c = cmp.compare_approved(state, SPEC, MODEL)
        self.assertFalse(c.matches)
        text = self.assert_clean(c)
        self.assertIn("unexpected anonymous <unexpected-section-type> section", text)
        self.assertIn("unexpected option <unexpected-option>", text)
        self.assertIn("unexpected list <unexpected-option>", text)
        # without a model the allowlist is the reviewed baseline only: still sanitized
        self.assert_clean(cmp.compare_approved(state, SPEC))

    def test_stage_unexpected_option_names(self):
        state = replace_sections(synthesize("S1"), lambda s: dataclasses.replace(
            s, options=s.options + ((self.BAD, "1"),), lists=s.lists + ((self.BAD + "l", ("a",)),))
            if s.package in ("dropbear", "system") else s)
        state = with_section(state, "firewall",
                             ParsedSection("firewall", self.BAD, None, (), ()))
        c = cmp.compare_stage(state, MODEL, SPEC, "S1")
        self.assertFalse(c.matches)
        text = self.assert_clean(c)
        self.assertIn("<unexpected-option>", text)
        self.assertIn("<unexpected-section-type>", text)

    def test_i1_synthetic_check_unchanged(self):
        # I1 call path passes no allowlists: behaviour (and goldens) unchanged
        dev = st._exact_deviations((ParsedSection("network", "zzz", None, (), ()),), SPEC)
        self.assertIn(("X-UNEXPECTED", "network: unexpected anonymous zzz section"), dev)


class BaselineExclusionTest(unittest.TestCase):
    """F4: explicit approved exclusions; unsupported values refuse; missing unowned lists."""

    def test_exclusions_equal_reviewed_baseline_name_only_entries(self):
        reviewed = {}
        for b in SPEC:
            names = set(b.other) - set(st.HARDWARE_SPECIFIC_OPTIONS)
            if names:
                reviewed.setdefault((b.package, b.type), set()).update(names)
        approved = {k: set(v) - set(st.HARDWARE_SPECIFIC_OPTIONS)
                    for k, v in cmp.APPROVED_EXCLUSIONS.items()}
        self.assertEqual({k: v for k, v in approved.items() if v}, reviewed)

    def test_unsupported_value_refuses_proposal(self):
        for pkg, typ, opt in (("network", "interface", "proto"), ("firewall", "defaults", "input"),
                              ("dropbear", "dropbear", "PasswordAuth")):
            with self.subTest(opt=opt):
                state = replace_sections(s0_state(), lambda s: dataclasses.replace(
                    s, options=tuple((k, FAKE_SECRET if k == opt else v) for k, v in s.options))
                    if (s.package, s.type) == (pkg, typ) else s)
                with self.assertRaises(cmp.CompareError) as cm:
                    cmp.propose(state, MODEL)
                msg = str(cm.exception)
                self.assertIn("not proposable until reviewed", msg)
                self.assertIn(f" {opt}", msg)
                self.assertNotIn(FAKE_SECRET, msg)
                self.assertNotIn(FAKE_SECRET.lower(), msg)

    def test_unsupported_list_value_refuses_proposal(self):
        state = replace_sections(s0_state(), lambda s: dataclasses.replace(
            s, lists=tuple((k, vals + (FAKE_SECRET,)) for k, vals in s.lists))
            if (s.package, s.type) == ("network", "device") else s)
        with self.assertRaises(cmp.CompareError) as cm:
            cmp.propose(state, MODEL)
        self.assertIn("ports (list)", str(cm.exception))
        self.assertNotIn(FAKE_SECRET, str(cm.exception))

    def test_approved_exclusion_still_name_only(self):
        state = replace_sections(s0_state(), lambda s: dataclasses.replace(
            s, options=tuple((k, FAKE_SECRET if k == "hostname" else v) for k, v in s.options))
            if s.type == "system" else s)
        spec = cmp.propose(state, MODEL)
        sysb = [b for b in spec if b.type == "system"][0]
        self.assertIn("hostname", sysb.other)
        self.assertNotIn(FAKE_SECRET, "\n".join(cmp.proposal_lines(spec)))

    def test_missing_unowned_list_detected(self):
        target = st.build_target(MODEL, "S1")
        sec, si = next((s, cmp._spec_for_target(s, SPEC)) for s in target.sections
                       if cmp._spec_for_target(s, SPEC) is not None)
        b = SPEC[si]
        extended = dataclasses.replace(b, lists=b.lists + (("extra_list", ("a",)),))
        spec = SPEC[:si] + (extended,) + SPEC[si + 1:]
        c = cmp.compare_stage(synthesize("S1"), MODEL, spec, "S1")
        self.assertIn(("S-OPTION", f"{sec.package}.{sec.name}: unowned list extra_list missing"),
                      c.deviations)
        present = replace_sections(synthesize("S1"), lambda s: dataclasses.replace(
            s, lists=s.lists + (("extra_list", ("a",)),))
            if (s.package, s.type, s.name) == (sec.package, sec.type, None if sec.origin is
                                               st.Origin.UNIQUE else sec.name) else s)
        c2 = cmp.compare_stage(present, MODEL, spec, "S1")
        self.assertNotIn(("S-OPTION", f"{sec.package}.{sec.name}: unowned list extra_list missing"),
                         c2.deviations)

    def test_structural_scope_stated(self):
        c = cmp.compare_approved(s0_state(), SPEC, MODEL)
        self.assertTrue(c.matches)
        self.assertIn("NOT a full device validation", "\n".join(c.lines()))


class BindingTest(unittest.TestCase):
    FACTS = {"board_name": "xiaomi,ax3600", "version": "25.12.6", "revision": "r33311-981c978eff",
             "target": "qualcommax/ipq807x"}

    def test_lifecycle(self):
        digest = cmp.baseline_digest(SPEC)
        with temp_home() as home:
            kw = dict(baseline_digest=digest, host_key_blob=ed25519_blob(), facts=self.FACTS, home=home)
            self.assertIs(bd.check("wroclaw_01", "xiaomi_01", **kw).state, bd.BindingState.MISSING)
            self.assertFalse((home / ".local").exists())  # read-only check creates nothing
            bd.create("wroclaw_01", "xiaomi_01", now="2026-12-07T00:00:00Z", **kw)
            self.assertIs(bd.check("wroclaw_01", "xiaomi_01", **kw).state, bd.BindingState.VALID)
            with self.assertRaises(bd.BindingError):
                bd.create("wroclaw_01", "xiaomi_01", **kw)
            other_key = dict(kw, host_key_blob=ed25519_blob(9))
            self.assertIs(bd.check("wroclaw_01", "xiaomi_01", **other_key).state,
                          bd.BindingState.MISMATCH)
            other_digest = dict(kw, baseline_digest="0" * 64)
            self.assertIs(bd.check("wroclaw_01", "xiaomi_01", **other_digest).state,
                          bd.BindingState.MISMATCH)
            other_facts = dict(kw, facts={**self.FACTS, "revision": "r1"})
            self.assertIs(bd.check("wroclaw_01", "xiaomi_01", **other_facts).state,
                          bd.BindingState.MISMATCH)
            path = home / ".local/state/home-infra/wroclaw_01/xiaomi_01/baselines/S0.binding.json"
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertNotIn(ed25519_blob().hex(), path.read_text())


if __name__ == "__main__":
    unittest.main()
