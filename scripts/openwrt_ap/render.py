"""Deterministic offline preview rendering (I1).

The preview is an *offline desired-state preview*: it is computed only from the reviewed
desired model and the stage model. It is not a live-device diff, not ``uci batch`` syntax,
not an executable sequence and not an approved deployment script. Nothing here executes
``uci`` or contacts a device.

A phase preview has four groups (I1-R9). The order of lines is presentation, not execution
order:

1. ``PREREQUISITE``  mandatory conditions; a future applier refuses the phase unless all hold;
2. configuration changes, applied by a future transaction mechanism (I3) as one change set;
3. ``VERIFY``        runtime verification and independent access checks;
4. ``CONFIRM_MARKER`` the confirmed stage marker, written only when the transaction
                      completes successfully after groups 2 and 3. It records a
                      confirmation and is never proof that changes or verification succeeded.

Operation semantics (I1-C5):

- ``SET`` / ``SET_UNIQUE``  scalar option set (named section / single anonymous section); a
                            list of the same name is replaced completely (uci set
                            semantics), never merged;
- ``REPLACE_LIST``          complete, ordered, duplicate-free replacement of a list option.
                            A future applier deletes the option first, whatever its current
                            form (list or scalar of the same name), and adds the items in
                            order, so no stale entry survives a scalar/list form change
                            (I2.8 P4, network.lan ipaddr); applying it twice yields the same
                            result;
- ``ADD_LIST_ITEM``         optional single-item addition. Never emitted for an owned list
                            (bridge ports, VLAN ports, firewall networks, DNS, NTP servers);
                            ``check_ops`` rejects it there;
- ``DELETE_OPTION``         removes a scalar or a whole list option.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from types import MappingProxyType

from . import model as m
from . import stages as st
from .uci import quote

PACKAGE_ORDER = ("system", "dropbear", "network", "dhcp", "firewall", "wireless", "files",
                 "services", "ap_provision")

# Packages each phase may change (I1-C6). Files and services are written in the base phase
# only. ap_provision is written only by CONFIRM_MARKER.
PHASE_SCOPE = MappingProxyType({
    "S1": frozenset({"system", "dropbear", "files", "services"}),
    "S2": frozenset({"network", "dhcp", "firewall", "dropbear"}),
    "S3": frozenset({"wireless"}),
    "S4": frozenset({"network", "dhcp", "firewall", "dropbear"}),
    "S5": frozenset({"wireless"}),
})

# Every UCI section the tool may create, set, claim or delete (approved architecture).
OWNED_SECTIONS = frozenset(
    {("system", "@system"), ("system", "ntp"),
     ("dropbear", "main"), ("dropbear", "recovery"),
     ("network", "br_trunk"), ("network", "br_lan"), ("network", "lan"), ("network", "wan"),
     ("network", "wan6"), ("network", "port_lan2"), ("network", "port_lan3")}
    | {("network", f"vlan{v}") for v in (10, 20, 30, 40, 99)}
    | {("network", i) for i in ("work", "home", "iot", "guest", "management")}
    | {("dhcp", "lan"), ("dhcp", "wan"),
       ("firewall", "@defaults"), ("firewall", "mgmt"), ("firewall", "mgmt_tcp_22"),
       ("firewall", "mgmt_ping"), ("firewall", "recovery_zone"), ("firewall", "recovery_ssh")}
    | {("wireless", r) for r in ("radio0", "radio1", "radio2")}
    | {("wireless", f"default_radio{i}") for i in range(3)}
    | {("wireless", s) for s in ("ap_iot", "ap_work", "ap_home", "ap_guest5", "ap_management",
                                  "ap_guest24")}
    | {("ap_provision", "state")})

# Options the tool never owns (hardware-specific or generated on the device).
NEVER_OWNED_OPTIONS = frozenset(st.HARDWARE_SPECIFIC_OPTIONS)

HEADER = ("# OFFLINE DESIRED-STATE PREVIEW -- not a live-device diff, "
          "not an approved deployment script")
ORDER_NOTE = ("# groups: PREREQUISITE (mandatory) / changes (one future transaction) / VERIFY / "
              "CONFIRM_MARKER; line order is presentation, not an executable sequence")
CREDENTIAL_FOOTER = ("# credentials: references only; presence / policy compliance / "
                     "exact equality / cross-AP parity NOT VERIFIED (offline)")
BASELINE_FOOTER = ("# expected and synthetic baselines never authorize device mutations; "
                   "PREREQUISITE and VERIFY gates are unverified")


class RenderError(RuntimeError):
    """Internal invariant violated (programming error, reported as internal error)."""


class OpKind(Enum):
    PREREQUISITE = "PREREQUISITE"
    DELETE_OBSERVED_DEFAULTS = "DELETE_OBSERVED_DEFAULTS"
    DELETE_SECTION = "DELETE_SECTION"
    CLAIM_UNIQUE = "CLAIM_UNIQUE"
    SECTION = "SECTION"
    SET = "SET"
    SET_UNIQUE = "SET_UNIQUE"
    REPLACE_LIST = "REPLACE_LIST"
    ADD_LIST_ITEM = "ADD_LIST_ITEM"
    DELETE_OPTION = "DELETE_OPTION"
    FILE = "FILE"
    SERVICE = "SERVICE"
    VERIFY = "VERIFY"
    CONFIRM_MARKER = "CONFIRM_MARKER"


GATE_KINDS = (OpKind.PREREQUISITE, OpKind.VERIFY)


@dataclass(frozen=True)
class Op:
    kind: OpKind
    package: str = ""
    section: str = ""
    option: str = ""
    value: object = None
    note: str = ""


# --------------------------------------------------------------------------- delta

def diff_targets(prev: st.StageTarget, target: st.StageTarget) -> tuple[Op, ...]:
    """Ordered configuration operations turning ``prev`` into ``target`` (group 2 only).

    Pure and deterministic. ``diff_targets(t, t)`` is empty (idempotence). The stage marker
    is not a configuration operation (see ``marker_ops``).
    """
    for t in (prev, target):
        if len(t.section_map()) != len(t.sections):
            raise RenderError("duplicate section definition in a stage target")
        if len(set(t.absent)) != len(t.absent):
            raise RenderError("duplicate absent declaration")
    prev_map = prev.section_map()
    tmap = target.section_map()
    body: list[Op] = []

    for d in target.default_deletions:
        if d not in prev.default_deletions:
            body.append(Op(OpKind.DELETE_OBSERVED_DEFAULTS, d.package, value=d))

    for key in target.absent:
        if key in tmap:
            raise RenderError("section is both present and absent")
    for key in prev_map:
        if key not in tmap and key not in target.absent:
            raise RenderError("a section disappears without a declared absence")
    for pkg, name in target.absent:
        if (pkg, name) in prev.absent:
            continue
        if name.startswith("@"):
            raise RenderError("anonymous sections are never deleted by name")
        note = "" if (pkg, name) in prev_map else "deleted only if present"
        body.append(Op(OpKind.DELETE_SECTION, pkg, name, note=note))

    for sec in target.sections:
        old = prev_map.get(sec.key)
        if old is None:
            if sec.origin is st.Origin.CREATE:
                body.append(Op(OpKind.SECTION, sec.package, sec.name, value=sec.type))
            elif sec.origin is st.Origin.CLAIM:
                body.append(Op(OpKind.CLAIM_UNIQUE, sec.package, sec.name,
                               value=(sec.type, sec.claim_match)))
            old_opts: dict = {}
            old_absent: tuple[str, ...] = ()
        else:
            if (old.type, old.origin, old.claim_match) != (sec.type, sec.origin, sec.claim_match):
                raise RenderError("section identity changed between stages")
            old_opts = old.option_map()
            old_absent = old.absent_options
        new_opts = sec.option_map()
        for opt, value in sec.options:
            if opt in NEVER_OWNED_OPTIONS:
                raise RenderError("hardware-specific option is never owned")
            if opt in old_opts and old_opts[opt] == value:
                continue
            if isinstance(value, st.ListValue):
                body.append(Op(OpKind.REPLACE_LIST, sec.package, sec.name, opt, value.items))
            elif sec.origin is st.Origin.UNIQUE:
                body.append(Op(OpKind.SET_UNIQUE, sec.package, sec.name, opt, value))
            else:
                body.append(Op(OpKind.SET, sec.package, sec.name, opt, value))
        for opt in old_opts:
            if opt not in new_opts and opt not in sec.absent_options:
                raise RenderError("an option disappears without a declared absence")
        for opt in sec.absent_options:
            if opt in old_opts:
                body.append(Op(OpKind.DELETE_OPTION, sec.package, sec.name, opt))
            elif opt not in old_absent and sec.origin is not st.Origin.CREATE:
                # A section the tool did not create may carry the option already.
                body.append(Op(OpKind.DELETE_OPTION, sec.package, sec.name, opt,
                               note="deleted only if present"))

    prev_files = {f.path: f for f in prev.files}
    for f in target.files:
        if prev_files.get(f.path) != f:
            body.append(Op(OpKind.FILE, "files", value=f))
    prev_services = {s.name: s for s in prev.services}
    for s in target.services:
        if prev_services.get(s.name) != s:
            body.append(Op(OpKind.SERVICE, "services", value=s))

    body.sort(key=lambda op: PACKAGE_ORDER.index(op.package))  # stable within a package
    ops = tuple(body)
    check_ops(ops, target)
    return ops


def marker_ops(prev: st.StageTarget, target: st.StageTarget) -> tuple[Op, ...]:
    """Group 4: the confirmed stage marker (never part of the configuration change set)."""
    if target.marker is None or target.marker == prev.marker:
        return ()
    return (Op(OpKind.CONFIRM_MARKER, "ap_provision", "state", value=target.marker),)


def check_ops(ops: tuple[Op, ...], target: st.StageTarget) -> None:
    """Invariants: ownership, no duplicates, no blind additions to owned lists."""
    owned_lists = {(s.package, s.name, opt) for s in target.sections
                   for opt, v in s.options if isinstance(v, st.ListValue)}
    seen = set()
    for op in ops:
        if op.kind in GATE_KINDS or op.kind is OpKind.CONFIRM_MARKER:
            raise RenderError("gates and the marker are not configuration operations")
        if op.package == "ap_provision":
            raise RenderError("the stage marker is written only by CONFIRM_MARKER")
        if op.section and (op.package, op.section) not in OWNED_SECTIONS:
            raise RenderError("operation on a section the tool does not own")
        if op.kind is OpKind.ADD_LIST_ITEM and (op.package, op.section, op.option) in owned_lists:
            raise RenderError("owned lists are replaced completely, never extended blindly")
        if op.kind is OpKind.REPLACE_LIST:
            if not isinstance(op.value, tuple) or len(set(op.value)) != len(op.value):
                raise RenderError("list replacement must be a duplicate-free tuple")
        ident = (op.kind, op.package, op.section, op.option,
                 op.value.path if op.kind is OpKind.FILE else
                 op.value.name if op.kind is OpKind.SERVICE else None)
        if ident in seen:
            raise RenderError("duplicate operation")
        seen.add(ident)


def phase_delta(model: m.DesiredModel, stage: str) -> tuple[Op, ...]:
    """Groups 1-4 of one phase: target(S[n-1]) -> target(S[n])."""
    st.check_stage(stage)
    if stage == "S0":
        raise st.StageError("S0 has no phase delta")
    target = st.build_target(model, stage)
    prev = st.EMPTY_TARGET if stage == "S1" else st.build_target(model, st.previous_stage(stage))
    body = diff_targets(prev, target)
    scope = PHASE_SCOPE[stage]
    for op in body:
        if op.package not in scope:
            raise RenderError("operation outside the phase scope")
    gates = st.gates(model, stage)
    return (tuple(Op(OpKind.PREREQUISITE, value=g) for g in gates if g.kind == "PREREQUISITE")
            + body
            + tuple(Op(OpKind.VERIFY, value=g) for g in gates if g.kind == "VERIFY")
            + marker_ops(prev, target))


# --------------------------------------------------------------------------- formatting

def fmt_value(value: object) -> str:
    if isinstance(value, st.SecretRef):
        return repr(value)
    if isinstance(value, tuple):
        return "[" + ", ".join(quote(v) for v in value) + "]"
    if isinstance(value, str):
        return quote(value)
    raise RenderError("unsupported value type")


def _gate_line(g: st.Gate) -> str:
    if g.kind == "PREREQUISITE":
        return f"{g.id}: {g.text} [MANDATORY; establish in {g.milestone}; NOT VERIFIED]"
    return (f"{g.id}: {g.text} [practical verification in {g.milestone}; NOT VERIFIED; "
            f"runtime effect not claimed]")


def format_op(op: Op) -> list[str]:
    k = op.kind
    head = f"{k.value:<25} "
    note = f" ({op.note})" if op.note else ""
    if k in GATE_KINDS:
        return [head + _gate_line(op.value)]
    if k is OpKind.DELETE_OBSERVED_DEFAULTS:
        d = op.value
        return [head + f"{d.package} anonymous {', '.join(d.types)} sections: {d.requirement}"]
    if k is OpKind.DELETE_SECTION:
        return [head + f"{op.package}.{op.section}{note}"]
    if k is OpKind.CLAIM_UNIQUE:
        sec_type, match = op.value
        cond = "".join(f"[{key}={quote(val)}]" for key, val in match)
        return [head + f"{op.package} anonymous {sec_type}{cond} -> {op.section} "
                       f"(exactly one matching anonymous section required; renamed)"]
    if k is OpKind.SECTION:
        return [head + f"{op.package}.{op.section} type={op.value}"]
    if k in (OpKind.SET, OpKind.SET_UNIQUE):
        return [head + f"{op.package}.{op.section}.{op.option} = {fmt_value(op.value)}"]
    if k is OpKind.REPLACE_LIST:
        return [head + f"{op.package}.{op.section}.{op.option} = {fmt_value(op.value)} "
                       f"(complete list; replaces all existing entries)"]
    if k is OpKind.ADD_LIST_ITEM:
        return [head + f"{op.package}.{op.section}.{op.option} += {fmt_value(op.value)}"]
    if k is OpKind.DELETE_OPTION:
        return [head + f"{op.package}.{op.section}.{op.option}{note}"]
    if k is OpKind.FILE:
        f = op.value
        if f.content:
            lines = [head + f"{f.path} mode={f.mode} complete content:"]
            lines += [f"{'':<26}| {line}" for line in f.content]
            return lines
        if f.required_lines:
            lines = [head + f"{f.path} mode={f.mode} ensure lines present (other lines kept):"]
            lines += [f"{'':<26}| {line}" for line in f.required_lines]
            return lines
        return [head + f"{f.path} mode={f.mode} exists (UCI package file for the stage marker)"]
    if k is OpKind.SERVICE:
        s = op.value
        return [head + f"{s.name} enabled={'yes' if s.enabled else 'no'} "
                       f"running={'yes' if s.running else 'no'}"]
    if k is OpKind.CONFIRM_MARKER:
        mk = op.value
        return [head + f"ap_provision.state stage={quote(mk.stage)} "
                       f"desired_sha256={quote(mk.desired_sha256)} "
                       f"tool_version={quote(mk.tool_version)}",
                f"{'':<26}written only by a successful future transaction completion after all "
                f"changes, VERIFY gates and access checks; not proof that they succeeded"]
    raise RenderError("unknown operation kind")


def _status_lines(model: m.DesiredModel) -> list[str]:
    unresolved = model.unresolved_decisions()
    if unresolved:
        ids = ", ".join(i for i, _ in unresolved)
        lines = [f"# status: NOT DEPLOYABLE -- unresolved owner decisions: {ids}; this applies "
                 f"to every stage, including phases without operations for the decision"]
        lines += [f"{'UNRESOLVED':<25} {i}: {text}" for i, text in unresolved]
        return lines
    return ["# status: offline preview only; no owner decision unresolved; deployment "
            "additionally requires the I2-I5 gates"]


def _header(model: m.DesiredModel, stage: str, view: str) -> list[str]:
    phase = st.PHASES.get(stage, "baseline")
    transition = f"{st.previous_stage(stage)}->{stage}" if stage != "S0" else "none"
    lines = [HEADER,
             f"# site={model.site} device={model.device} stage={stage} phase={phase} "
             f"transition={transition} view={view}",
             f"# desired_sha256={m.desired_sha256(model)} tool_version={m.TOOL_VERSION}",
             f"# overlays: {', '.join(st.OVERLAYS.get(stage, ())) or 'none'}"]
    if stage != "S0":
        lines.append(ORDER_NOTE)
    return lines


def _footer() -> list[str]:
    return [CREDENTIAL_FOOTER, BASELINE_FOOTER]


def render_s0(model: m.DesiredModel) -> list[str]:
    lines = _header(model, "S0", "expected-baseline")
    lines += _status_lines(model)
    lines.append(f"# provenance: EXPECTED_DOCUMENTED = {st.Provenance.EXPECTED_DOCUMENTED.value}")
    lines.append(f"# other provenances: SYNTHETIC_TEST = {st.Provenance.SYNTHETIC_TEST.value}; "
                 f"OBSERVED = {st.Provenance.OBSERVED.value}")
    lines.append("# no operations: S0 is the state before S1; live S0 validation is not claimed")
    lines.append("# layer 1: partial expected-property assertions (EXPECT); layer 2: exact "
                 f"comparison with the reference S0 shape reconstructed from owner-reported "
                 f"exports ({len(st.reference_s0_baseline(model.platform.radios))} sections; "
                 f"tests only; not approved)")
    lines.append("# approved device baseline: NONE -- observed and approved by the owner in I2; "
                 "the first observation is never trusted automatically")
    lines += [f"{'EXPECT':<25} {e.id}: {e.text}" for e in st.EXPECTED_S0]
    lines += [f"{'UNKNOWN_UNTIL_I2':<25} {text}" for text in st.UNKNOWN_UNTIL_I2]
    lines.append(f"{'IGNORED':<25} hardware- or device-specific options are never asserted, "
                 f"copied or rendered: {', '.join(st.HARDWARE_SPECIFIC_OPTIONS)}")
    lines += _footer()
    return lines


def render_phase(model: m.DesiredModel, stage: str) -> list[str]:
    if stage == "S0":
        return render_s0(model)
    lines = _header(model, stage, "phase-delta")
    lines += _status_lines(model)
    for op in phase_delta(model, stage):
        lines += format_op(op)
    lines += _footer()
    return lines


def render_target(model: m.DesiredModel, stage: str) -> list[str]:
    if stage == "S0":
        return render_s0(model)
    target = st.build_target(model, stage)
    diff_targets(st.EMPTY_TARGET, target)  # enforces ownership and list invariants
    lines = _header(model, stage, "complete-target")
    lines += _status_lines(model)
    for g in st.gates(model, stage):
        if g.kind == "PREREQUISITE":
            lines += format_op(Op(OpKind.PREREQUISITE, value=g))
    for sec in sorted(target.sections, key=lambda s: PACKAGE_ORDER.index(s.package)):
        lines.append(f"{'TARGET_SECTION':<25} {sec.package}.{sec.name} type={sec.type} "
                     f"origin={sec.origin.value}")
        for opt, value in sec.options:
            v = fmt_value(value.items if isinstance(value, st.ListValue) else value)
            suffix = " (complete list)" if isinstance(value, st.ListValue) else ""
            lines.append(f"{'':<26}{opt} = {v}{suffix}")
        for opt in sec.absent_options:
            lines.append(f"{'':<26}{opt} ABSENT (required)")
    for pkg, name in sorted(target.absent, key=lambda k: (PACKAGE_ORDER.index(k[0]), k[1])):
        lines.append(f"{'TARGET_ABSENT':<25} {pkg}.{name} (required absent)")
    for d in target.default_deletions:
        lines.append(f"{'TARGET_NO_DEFAULTS':<25} {d.package} anonymous {', '.join(d.types)}")
    for f in target.files:
        lines += [line.replace(OpKind.FILE.value, "TARGET_FILE", 1)
                  for line in format_op(Op(OpKind.FILE, "files", value=f))]
    for s in target.services:
        lines += [line.replace(OpKind.SERVICE.value, "TARGET_SERVICE", 1)
                  for line in format_op(Op(OpKind.SERVICE, "services", value=s))]
    for g in st.gates(model, stage):
        if g.kind == "VERIFY":
            lines += format_op(Op(OpKind.VERIFY, value=g))
    lines += format_op(Op(OpKind.CONFIRM_MARKER, value=target.marker))
    lines.append("# not listed: unmanaged sections and options (left as observed)")
    lines += _footer()
    return lines


def render_check(model: m.DesiredModel) -> list[str]:
    lines = ["# OFFLINE CONFIGURATION CHECK -- no device access; not a live validation",
             f"# site={model.site} device={model.device}",
             f"# desired_sha256={m.desired_sha256(model)} tool_version={m.TOOL_VERSION}"]
    lines += _status_lines(model)
    lines.append(f"{'OK':<25} generic schema validation")
    lines.append(f"{'OK':<25} approved architecture for {model.site}/{model.device} "
                 f"(site-specific constraints)")
    for stage in st.STAGES[1:]:
        lines.append(f"{'STAGE':<25} {stage} phase={st.PHASES[stage]} overlays="
                     f"{','.join(st.OVERLAYS[stage]) or 'none'} "
                     f"preview_entries={len(phase_delta(model, stage))}")
    for ref, pol in model.credentials.items():
        lines.append(f"{'CREDENTIAL':<25} {ref} length={pol.length} charset={pol.charset} "
                     f"random_required={'yes' if pol.random_required else 'no'}: presence, "
                     f"policy compliance, exact equality and cross-AP parity NOT VERIFIED "
                     f"(no values handled in I1)")
    lines += _footer()
    return lines
