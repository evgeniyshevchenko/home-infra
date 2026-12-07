"""Comparisons of an observation with expectations, baselines and stages (I2.5, I2-R7/R8/R12).

Three separate blocks, never merged:
- **expected**: layer 1 documented-default assertions (``stages.EXPECTED_S0``);
- **approved**: exact comparison with the owner-approved S0 baseline
  (``stages.APPROVED_S0``; empty until I2.9, so this refuses today);
- **stage**: whether the observation equals E(Sn), the expected configuration of stage Sn.
  E(Sn) is the approved S0 baseline with the I1 target of Sn applied (owned sections and
  options, declared absences, default deletions).

NOT_COMPARED:
- hardware-specific options (``stages.HARDWARE_SPECIFIC_OPTIONS``), credential values
  (``SecretRef``) and options a baseline lists only by name (``other``; for proposals only
  the explicitly approved exclusions, ``APPROVED_EXCLUSIONS``) are excluded from comparison;
- they are reported as NOT_COMPARED and never count as equal. A match is always
  "exact on compared properties";
- consequence for source-stage detection: two stages that differ only in excluded
  properties cannot be told apart, so detection would be ambiguous and is refused. This
  does not apply to S0-S5 today: each stage differs from its neighbours in compared
  properties. A stage marker is a cross-check only, never the basis of detection.

Runtime facts (services running, carriers, listeners) are a separate validation block and
never decide stage detection.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from types import MappingProxyType

from . import model as m
from . import render
from . import stages as st
from .observed import (UNEXPECTED_OPTION, UNEXPECTED_TYPE, Observation, ObservedState,
                       known_names, known_types, safe_ident, safe_value)

NOT_COMPARED = "NOT_COMPARED"


class CompareError(Exception):
    def __init__(self, category: str) -> None:
        super().__init__(category)
        self.category = category


@dataclass(frozen=True)
class Comparison:
    block: str
    deviations: tuple[tuple[str, str], ...]   # (id, fixed text naming sections/options only)
    not_compared: tuple[str, ...]             # labels of excluded properties

    @property
    def matches(self) -> bool:
        """True only for an exact match on compared properties."""
        return not self.deviations

    def lines(self) -> list[str]:
        out = [f"[{self.block}] {'MATCH (exact on compared properties)' if self.matches else 'DEVIATIONS'}",
               "  scope: structural configuration comparison only; NOT a full device validation "
               "(runtime state, hardware-specific, credential and approved-excluded values are "
               "not compared)"]
        out += [f"  DEVIATION {i}: {t}" for i, t in self.deviations]
        if self.not_compared:
            out.append(f"  {NOT_COMPARED} ({len(self.not_compared)}; never counted as equal): "
                       + ", ".join(self.not_compared))
        return out


# --------------------------------------------------------------------------- digests

def spec_to_json(spec) -> list:
    return [{"package": b.package, "type": b.type, "name": b.name,
             "match": [list(x) for x in b.match], "options": [list(x) for x in b.options],
             "lists": [[k, list(v)] for k, v in b.lists], "other": list(b.other)} for b in spec]


def baseline_digest(spec) -> str:
    data = json.dumps({"schema": 1, "baseline": spec_to_json(spec)}, sort_keys=True,
                      separators=(",", ":"))
    return hashlib.sha256(data.encode("ascii")).hexdigest()


# --------------------------------------------------------------------------- blocks

def compare_expected(state: ObservedState, model: m.DesiredModel) -> Comparison:
    sections = state.sections() + (state.marker or ())
    dev = st.expected_property_deviations(sections, dict(model.platform.radios))
    return Comparison("expected (documented defaults, partial)", tuple(dev),
                      tuple(f"hardware-specific option {o}" for o in st.HARDWARE_SPECIFIC_OPTIONS))


def _not_compared(spec) -> tuple[str, ...]:
    out = []
    for b in spec:
        for k in b.other:
            out.append(f"{b.label()}: {k}")
    return tuple(out)


def identifier_allowlists(spec, model: m.DesiredModel | None = None) -> tuple[set, set]:
    """(section types, option names) that diagnostics may print: those of the reviewed
    baseline, plus the model-derived reviewed names when a model is given."""
    types = {b.type for b in spec}
    opts = {k for b in spec for k in ({x for x, _ in b.match} | {x for x, _ in b.options}
                                      | {x for x, _ in b.lists} | set(b.other))}
    if model is not None:
        types |= known_types(model)
        opts |= known_names(model)[1]
    return types, opts


def compare_approved(state: ObservedState, spec, model: m.DesiredModel | None = None) -> Comparison:
    if not spec:
        raise CompareError("no approved S0 baseline (APPROVED_S0 is empty until the owner "
                           "approves an observation in I2.9)")
    sections = state.sections() + (state.marker or ())
    types, opts = identifier_allowlists(spec, model)
    dev = st._exact_deviations(sections, spec, types=types, options=opts)
    return Comparison("approved S0 baseline (exact)", tuple(dev), _not_compared(spec))


# --------------------------------------------------------------------------- E(Sn)

def _spec_for_target(sec: st.Section, spec) -> int | None:
    """Index of the S0 spec entry a target section corresponds to (None for CREATE)."""
    for i, b in enumerate(spec):
        if b.package != sec.package or b.type != sec.type:
            continue
        if sec.origin is st.Origin.EXISTING and b.name == sec.name:
            return i
        if sec.origin is st.Origin.UNIQUE and b.name is None and not b.match:
            return i
        if sec.origin is st.Origin.CLAIM and b.name is None and \
                tuple(b.match) == tuple(sec.claim_match):
            return i
    return None


def _spec_for_absent(pkg: str, name: str, target_sections, spec, all_targets) -> int | None:
    for i, b in enumerate(spec):
        if b.package == pkg and b.name == name:
            return i
    # a claimed section that later becomes absent (e.g. network.br_lan from S4)
    for t in all_targets:
        for s in t.sections:
            if (s.package, s.name) == (pkg, name) and s.origin is st.Origin.CLAIM:
                return _spec_for_target(s, spec)
    return None


def compare_stage(state: ObservedState, model: m.DesiredModel, spec, stage: str) -> Comparison:
    if not spec:
        raise CompareError("no approved S0 baseline")
    st.check_stage(stage)
    marker = state.marker or ()
    if stage == "S0":
        c = compare_approved(state, spec, model)
        return Comparison("stage S0", c.deviations, c.not_compared)
    target = st.build_target(model, stage)
    all_targets = [st.build_target(model, s) for s in st.STAGES[1:]]
    types, opts = identifier_allowlists(spec, model)
    observed = list(state.sections())
    dev: list[tuple[str, str]] = []
    nc: list[str] = []
    consumed_obs: set[int] = set()
    consumed_spec: set[int] = set()

    def find(sec: st.Section) -> list[int]:
        if sec.origin is st.Origin.UNIQUE:
            return [i for i, o in enumerate(observed) if o.package == sec.package
                    and o.type == sec.type and o.name is None]
        return [i for i, o in enumerate(observed) if o.package == sec.package
                and o.name == sec.name]

    for sec in target.sections:
        label = f"{sec.package}.{sec.name}"
        idx = find(sec)
        if len(idx) != 1:
            dev.append(("S-SECTION", f"{label}: missing or not unique"))
            continue
        o = observed[idx[0]]
        consumed_obs.add(idx[0])
        if o.type != sec.type:
            dev.append(("S-SECTION", f"{label}: section type differs"))
            continue
        si = _spec_for_target(sec, spec)
        if si is not None:
            consumed_spec.add(si)
        owned = dict(sec.options)
        for opt, value in sec.options:
            if isinstance(value, st.SecretRef):
                nc.append(f"{label}: {opt} (credential)")
                continue
            if isinstance(value, st.ListValue):
                if o.list(opt) != value.items:
                    dev.append(("S-OPTION", f"{label}: list {opt} differs"))
            elif o.option(opt) != value:
                dev.append(("S-OPTION", f"{label}: option {opt} differs"))
        for opt in sec.absent_options:
            if o.option(opt) is not None or o.list(opt):
                dev.append(("S-OPTION", f"{label}: option {opt} must be absent"))
        # options not owned by the target: must match the S0 baseline entry (or not exist)
        b = spec[si] if si is not None else None
        base_opts = dict(b.options) if b else {}
        base_lists = dict(b.lists) if b else {}
        allowed = set(base_opts) | set(base_lists) | {k for k, _ in (b.match if b else ())} | \
            set(b.other if b else ())
        for k, v in o.options:
            if k in owned or k in sec.absent_options or k in st.HARDWARE_SPECIFIC_OPTIONS:
                continue
            if k not in allowed:
                dev.append(("S-OPTION", f"{label}: unexpected option "
                                        f"{safe_ident(k, opts, UNEXPECTED_OPTION)}"))
            elif k in base_opts and base_opts[k] != v:
                dev.append(("S-OPTION", f"{label}: unowned option {k} differs from S0"))
            elif b and k in b.other:
                nc.append(f"{label}: {k}")
        # unowned baseline lists must still be present (final review F4), like options below
        for k, v in o.lists:
            if k in owned or k in sec.absent_options:
                continue
            if k not in allowed:
                dev.append(("S-OPTION", f"{label}: unexpected list "
                                        f"{safe_ident(k, opts, UNEXPECTED_OPTION)}"))
            elif k in base_lists and base_lists[k] != v:
                dev.append(("S-OPTION", f"{label}: unowned list {k} differs from S0"))
        for k, v in base_opts.items():
            if k not in owned and k not in sec.absent_options and o.option(k) is None:
                dev.append(("S-OPTION", f"{label}: unowned option {k} missing"))
        for k, v in base_lists.items():
            if k not in owned and k not in sec.absent_options and not o.list(k):
                dev.append(("S-OPTION", f"{label}: unowned list {k} missing"))

    for pkg, name in target.absent:
        si = _spec_for_absent(pkg, name, target.sections, spec, all_targets)
        if si is not None:
            consumed_spec.add(si)
        if any(o.package == pkg and o.name == name for o in observed):
            dev.append(("S-ABSENT", f"{pkg}.{name}: must be absent"))
    for d in target.default_deletions:
        for i, b in enumerate(spec):
            if b.package == d.package and b.name is None and b.type in d.types:
                consumed_spec.add(i)
        for i, o in enumerate(observed):
            if o.package == d.package and o.name is None and o.type in d.types:
                consumed_obs.add(i)
                dev.append(("S-DEFAULTS", f"{d.package}: anonymous {o.type} section must be deleted"))

    rest_obs = tuple(o for i, o in enumerate(observed) if i not in consumed_obs)
    rest_spec = tuple(b for i, b in enumerate(spec) if i not in consumed_spec)
    # A leftover observed section of a package whose spec entries are all consumed (e.g. a
    # second dropbear instance from S1, an extra firewall section from S2) is unexpected. It
    # was previously reported only as X-PACKAGE and then dropped (fail-open, found in I2.8 P4).
    rest_packages = {b.package for b in rest_spec}
    for o in rest_obs:
        if o.package not in rest_packages:
            kind = "named" if o.name is not None else "anonymous"
            dev.append(("X-UNEXPECTED", f"{o.package}: unexpected {kind} "
                                        f"{safe_ident(o.type, types, UNEXPECTED_TYPE)} section"))
    dev += [(k, t) for k, t in st._exact_deviations(rest_obs, rest_spec, types=types,
                                                    options=opts)
            if k != "X-PACKAGE"]
    nc += [x for x in _not_compared(rest_spec)]
    return Comparison(f"stage {stage}", tuple(dev), tuple(nc))


def marker_stage(state: ObservedState) -> str | None:
    """Cross-check only: the confirmed stage recorded by a future transaction."""
    for s in state.marker or ():
        if s.name == "state":
            v = s.option("stage")
            return v if v in st.STAGES else "<invalid>"
    return None


def detect_stage(state: ObservedState, model: m.DesiredModel, spec) -> tuple[str, list[Comparison]]:
    comps = [compare_stage(state, model, spec, s) for s in st.STAGES]
    matched = [s for s, c in zip(st.STAGES, comps) if c.matches]
    if len(matched) != 1:
        raise CompareError("source stage not determined: " +
                           ("no stage matches exactly" if not matched else "ambiguous match"))
    src = matched[0]
    mk = marker_stage(state)
    if src == "S0" and mk is not None:
        raise CompareError("stage marker present on a device matching S0")
    if src != "S0" and mk != src:
        raise CompareError("stage marker does not confirm the detected stage")
    return src, comps


# --------------------------------------------------------------------------- proposal

_CREDENTIAL_OPTIONS = ("key", "password", "sae_password", "auth_secret", "acct_secret")

# Explicitly approved comparison exclusions (final review F4): per (package, section type),
# the options a baseline may list by name only (NOT_COMPARED). They are exactly the name-only
# entries of the reviewed reference S0 shape (stages.reference_s0_baseline; tested). Since
# I2.8 P4 every other S0 value is compared:
# - system.ntp server: the NTP server list is unmanaged while O3 is unresolved;
# - wifi-iface ssid: the default SSID is free text and never printed.
# Hardware- or device-specific options (stages.HARDWARE_SPECIFIC_OPTIONS: path, macaddr,
# ula_prefix, cell_density, dhcp_default_duid) and credential options are excluded for every
# section; their values stay on the device and are never printed or committed. Any other
# value the presentation allowlist cannot print is NOT excluded: it makes the proposal refuse
# until the owner reviews it (and the allowlists are extended).
APPROVED_EXCLUSIONS = MappingProxyType({
    ("network", "globals"): frozenset({"dhcp_default_duid", "ula_prefix"}),
    ("system", "timeserver"): frozenset({"server"}),
    ("wireless", "wifi-device"): frozenset({"path"}),
    ("wireless", "wifi-iface"): frozenset({"ssid"}),
})


def approved_exclusion(package: str, section_type: str, option: str) -> bool:
    return (option in st.HARDWARE_SPECIFIC_OPTIONS or option in _CREDENTIAL_OPTIONS
            or option in APPROVED_EXCLUSIONS.get((package, section_type), ()))


def propose(state: ObservedState, model: m.DesiredModel) -> tuple[st.BaselineSection, ...]:
    """Read-only S0 proposal for owner review.

    - A value is included (compared) where the presentation allowlist prints it unchanged.
    - Otherwise the option becomes a name-only ``other`` entry (NOT_COMPARED) only if it is an
      explicitly approved exclusion (``APPROVED_EXCLUSIONS``, hardware-specific, credential).
    - Any other unsupported comparison-relevant value refuses the whole proposal until it is
      reviewed; it is never silently excluded (final review F4). The diagnostic names the
      section and option with approved identifiers only, never the value.
    - Unexpected section or option names also refuse (no secret-bearing names in Git)."""
    sec_names, opt_names = known_names(model)
    types = known_types(model)
    unsupported: list[str] = []
    out = []
    for s in state.sections():
        if s.type not in types:
            raise CompareError("observation contains unexpected section types; not proposable")
        if s.name is not None and s.name not in sec_names:
            raise CompareError("observation contains unexpected section names; not proposable")
        match = ()
        if s.name is None and s.option("name") is not None:
            v = safe_value("name", s.option("name"), model, s.type, sec_names)
            if v == s.option("name"):
                match = (("name", v),)
        opts, lists, other = [], [], []
        for k, v in s.options:
            if k not in opt_names:
                raise CompareError("observation contains unexpected option names; not proposable")
            if match and k == "name":
                continue
            if k in st.HARDWARE_SPECIFIC_OPTIONS or k in _CREDENTIAL_OPTIONS:
                other.append(k)
                continue
            if safe_value(k, v, model, s.type, sec_names) == v:
                opts.append((k, v))
            elif approved_exclusion(s.package, s.type, k):
                other.append(k)
            else:
                unsupported.append(_where(s, k, types))
        for k, vals in s.lists:
            if k not in opt_names:
                raise CompareError("observation contains unexpected option names; not proposable")
            if all(safe_value(k, v, model, s.type, sec_names) == v for v in vals):
                lists.append((k, tuple(vals)))
            elif approved_exclusion(s.package, s.type, k):
                other.append(k)
            else:
                unsupported.append(_where(s, k, types) + " (list)")
        out.append(st.BaselineSection(s.package, s.type, s.name, match, tuple(opts),
                                      tuple(lists), tuple(sorted(set(other)))))
    if unsupported:
        raise CompareError("observation contains comparison-relevant values that are neither "
                           "supported by the presentation allowlist nor approved exclusions; not "
                           "proposable until reviewed (values withheld): "
                           + "; ".join(sorted(set(unsupported))))
    return tuple(out)


def _where(s, option: str, types: set) -> str:
    """Section and option with approved identifiers only (names were checked by the caller;
    the type is sanitized here)."""
    stype = safe_ident(s.type, types, "<unexpected-section-type>")
    return f"{s.package}.{s.name if s.name is not None else '@' + stype} {option}"


def proposal_lines(spec) -> list[str]:
    lines = ["# PROPOSED S0 BASELINE -- for owner review only; NOT approved; nothing was written",
             f"# proposed baseline digest: {baseline_digest(spec)}",
             "# options listed in other=(...) are NOT_COMPARED (names only, values withheld)"]
    for b in spec:
        lines.append(f"B({b.package!r}, {b.type!r}, {b.name!r}, match={b.match!r}, "
                     f"options={b.options!r}, lists={b.lists!r}, other={b.other!r}),")
    return lines


# --------------------------------------------------------------------------- plan

def plan_lines(model: m.DesiredModel, source: str, stage: str) -> list[str]:
    st.check_stage(stage)
    if source == "S5" or st.STAGES.index(stage) != st.STAGES.index(source) + 1:
        raise CompareError("only the adjacent next stage can be planned")
    lines = ["# READ-ONLY PLAN -- NOT EXECUTED; not deployment authorization; no device change",
             f"# detected source stage: {source} (unique exact match on compared properties; "
             "marker cross-checked)",
             f"# planned transition: {source}->{stage}",
             f"# desired_sha256={m.desired_sha256(model)}"]
    for oid, text in model.unresolved_decisions():
        lines.append(f"# UNRESOLVED {oid}: {text}")
    for op in render.phase_delta(model, stage):
        lines += render.format_op(op)
    lines.append("# PREREQUISITE and VERIFY entries are NOT VERIFIED by this plan")
    return lines


def observation_required(obs: Observation) -> None:
    if not obs.stable:
        raise CompareError("observation inconsistent; repeat the observation")
