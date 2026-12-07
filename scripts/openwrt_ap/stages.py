"""Provisioning stage model S0-S5 (offline, I1).

The desired model describes only the final state (S5). Temporary provisioning conditions are
lifecycle overlays defined here, in reviewed code:

- ``recovery_lan``   temporary LAN on the recovery port (lan2) with 192.168.1.1/24 (S2-S3);
- ``recovery_zone``  firewall zone and SSH rule for that LAN (S2-S3);
- ``recovery_ssh``   second Dropbear listener on that LAN, key-only (S2-S3);
- ``vaps_off``       no active VAP (S2; asserted, not written: gate P-VAPS-OFF);
- ``radios_off``     all radios disabled (S3-S4; written).

In S1 the factory default LAN is untouched and is itself the recovery path. On the real S0
(I2.8 practical finding P4) the radios are NOT disabled; the default wifi-iface sections
are (``disabled '1'``), so no VAP broadcasts. In S2 (network phase) this is asserted as
``vaps_off`` (gate P-VAPS-OFF; a radio that is up is not broadcasting, and an up radio is
not evidence of an active VAP). Wireless sections are first written in S3, where every
radio is disabled before the production VAPs are created, so that every phase delta only
contains operations of its own phase (I1-C6). Production VAPs become active only in S5.

A stage target states what must be present (``sections``), which named sections must be
absent (``absent``), which options must be absent (``Section.absent_options``) and the stage
marker that a future transaction writes only on successful confirmation (``marker``).
Everything else on the device is unmanaged.

``build_target(model, stage)`` is a pure function: it builds new immutable objects on every
call and never mutates the model. S0 is not a target: it is an *expected* baseline
(``EXPECTED_S0`` and ``reference_s0_baseline``) that a real observation must be compared with
and approved by the owner in I2.
"""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass
from enum import Enum
from types import MappingProxyType

from . import model as m
from .uci import ParsedSection, check_name, check_package, check_type, check_value

STAGES = ("S0", "S1", "S2", "S3", "S4", "S5")
PHASES = MappingProxyType(
    {"S1": "base", "S2": "network", "S3": "wireless", "S4": "finalize", "S5": "radios"})
OVERLAYS = MappingProxyType({
    "S1": (),
    "S2": ("recovery_lan", "recovery_zone", "recovery_ssh", "vaps_off"),
    "S3": ("recovery_lan", "recovery_zone", "recovery_ssh", "radios_off"),
    "S4": ("radios_off",),
    "S5": (),
})


class StageError(ValueError):
    """Unknown stage or illegal transition."""


def check_stage(stage: object) -> str:
    if stage not in STAGES:
        raise StageError("unknown stage")
    return stage  # type: ignore[return-value]


def check_transition(current: str, target: str) -> None:
    """Only S(n) -> S(n+1) is legal. Skips, repeats and backward moves are refused."""
    check_stage(current)
    check_stage(target)
    if STAGES.index(target) != STAGES.index(current) + 1:
        raise StageError("illegal stage transition")


def previous_stage(stage: str) -> str:
    check_stage(stage)
    if stage == "S0":
        raise StageError("S0 has no previous stage")
    return STAGES[STAGES.index(stage) - 1]


# --------------------------------------------------------------------------- target types

@dataclass(frozen=True)
class SecretRef:
    """Reference to a credential that is entered interactively in a later milestone."""

    ref: str

    def __repr__(self) -> str:
        return f"<secret:{self.ref}>"


@dataclass(frozen=True)
class ListValue:
    """A UCI list option. Applied as a complete replacement, never as blind additions."""

    items: tuple[str, ...]

    def __post_init__(self) -> None:
        if len(set(self.items)) != len(self.items):
            raise ValueError("duplicate list entries")
        for item in self.items:
            check_value(item)


class Origin(Enum):
    CREATE = "create"      # named section created by the tool (must not pre-exist)
    EXISTING = "existing"  # named section expected from the baseline; owned options only
    CLAIM = "claim"        # single anonymous section renamed by the tool (observation needed)
    # (dropbear.main is EXISTING: it is already named 'main' on the real S0, I2.8 P4)
    UNIQUE = "unique"      # single anonymous section, options set without renaming


@dataclass(frozen=True)
class Section:
    package: str
    name: str            # for Origin.UNIQUE: "@<type>"
    type: str
    origin: Origin
    options: tuple[tuple[str, object], ...]  # value: str | ListValue | SecretRef
    claim_match: tuple[tuple[str, str], ...] = ()
    absent_options: tuple[str, ...] = ()     # options that must not exist (I1-R2)

    def __post_init__(self) -> None:
        check_package(self.package)
        check_type(self.type)
        if self.origin is Origin.UNIQUE:
            if self.name != "@" + self.type:
                raise ValueError("unique section name must be @<type>")
        else:
            check_name(self.name, "section name")
        seen = set()
        for opt, value in self.options:
            check_name(opt, "option name")
            if opt in seen:
                raise ValueError("duplicate option")
            seen.add(opt)
            if isinstance(value, str):
                check_value(value)
            elif not isinstance(value, (ListValue, SecretRef)):
                raise TypeError("unsupported option value")
        for opt in self.absent_options:
            check_name(opt, "option name")
            if opt in seen:
                raise ValueError("option both present and absent")
        if len(set(self.absent_options)) != len(self.absent_options):
            raise ValueError("duplicate absent option")

    @property
    def key(self) -> tuple[str, str]:
        return (self.package, self.name)

    def option_map(self) -> dict:
        return dict(self.options)


@dataclass(frozen=True)
class DefaultDeletion:
    """Delete anonymous default sections of the given types, only if all match the S0
    baseline approved in I2."""

    package: str
    types: tuple[str, ...]
    requirement: str


@dataclass(frozen=True)
class FileSpec:
    path: str
    mode: str
    content: tuple[str, ...] = ()        # complete file content (lines)
    required_lines: tuple[str, ...] = ()  # lines that must be present (other lines kept)


@dataclass(frozen=True)
class ServiceSpec:
    name: str
    enabled: bool
    running: bool


@dataclass(frozen=True)
class MarkerSpec:
    """Confirmed stage marker (UCI ap_provision.state).

    Written only by a successful completion of a future transaction, after the
    configuration changes, all VERIFY gates and the independent access checks (I1-R9).
    It is a record of a confirmation, never proof that changes or verification succeeded.
    No credentials or credential digests.
    """

    stage: str
    desired_sha256: str
    tool_version: str


@dataclass(frozen=True)
class Gate:
    """A condition the offline preview cannot establish.

    PREREQUISITE: mandatory; must hold (observed or confirmed) before a future apply of the
    phase; a future applier refuses the phase otherwise. VERIFY: practical runtime
    verification after a future apply, before confirmation. ``text`` may contain the
    placeholders {mgmt_address} and {mgmt_vlan} (see ``gates``)."""

    id: str
    kind: str  # "PREREQUISITE" | "VERIFY"
    text: str
    milestone: str


@dataclass(frozen=True)
class StageTarget:
    stage: str
    sections: tuple[Section, ...]
    absent: tuple[tuple[str, str], ...]
    default_deletions: tuple[DefaultDeletion, ...]
    files: tuple[FileSpec, ...]
    services: tuple[ServiceSpec, ...]
    overlays: tuple[str, ...]
    marker: MarkerSpec | None

    def section_map(self) -> dict:
        return {s.key: s for s in self.sections}


EMPTY_TARGET = StageTarget(stage="S0", sections=(), absent=(), default_deletions=(),
                           files=(), services=(), overlays=(), marker=None)

RECOVERY_SECTIONS = (("dropbear", "recovery"), ("firewall", "recovery_zone"),
                     ("firewall", "recovery_ssh"), ("network", "lan"), ("network", "br_lan"),
                     ("dhcp", "lan"))


# --------------------------------------------------------------------------- builders

def _opts(*pairs) -> tuple:
    return tuple((k, v) for k, v in pairs if v is not None)


def _sec(package, name, sec_type, origin, *pairs, claim_match=(), absent_options=()) -> Section:
    return Section(package=package, name=name, type=sec_type, origin=origin,
                   options=_opts(*pairs), claim_match=tuple(claim_match),
                   absent_options=tuple(absent_options))


def build_target(model: m.DesiredModel, stage: str) -> StageTarget:
    """Build the complete owned target for a stage (S1-S5). Pure; no shared mutable state.

    Every iteration is over a tuple or a key-sorted FrozenMap, or uses an explicit order, so
    equivalent configurations produce identical targets (I1-R5).
    """
    check_stage(stage)
    if stage == "S0":
        raise StageError("S0 is an expected baseline, not a target; use EXPECTED_S0")
    n = STAGES.index(stage)
    overlays = OVERLAYS[stage]
    secs: list[Section] = []
    absent: list[tuple[str, str]] = []
    deletions: list[DefaultDeletion] = []
    mgmt_iface = model.ssh.interface
    prov = model.provisioning

    # ---- system (S1+). While O3 is unresolved the server list is unmanaged (not absent).
    secs.append(_sec("system", "@system", "system", Origin.UNIQUE,
                     ("hostname", model.hostname), ("zonename", model.system.zonename),
                     ("timezone", model.system.timezone)))
    secs.append(_sec("system", "ntp", "timeserver", Origin.EXISTING,
                     ("enabled", "1" if model.system.ntp.client else "0"),
                     ("enable_server", "1" if model.system.ntp.server else "0"),
                     ("server", ListValue(model.system.ntp.servers)
                      if model.system.ntp.servers_decision == "approved" else None)))

    # ---- dropbear (S1+)
    main = [("PasswordAuth", "off"), ("RootPasswordAuth", "off"), ("Port", str(model.ssh.port))]
    main_absent: tuple[str, ...] = ()
    if n >= 2:
        main.append(("DirectInterface", mgmt_iface))
        main_absent = ("Interface",)
    # I2.8 P4: the real S0 already names the section dropbear.main; it is used in place and
    # never renamed. Exactly one dropbear section must exist (P-DROPBEAR-UNIQUE).
    secs.append(_sec("dropbear", "main", "dropbear", Origin.EXISTING, *main,
                     absent_options=main_absent))
    if "recovery_ssh" in overlays:
        # Deployment finding (2026-12-07): with main on DirectInterface and recovery on
        # Interface, the recovery instance failed after reboot ("Address in use" on port 22).
        # Both instances bind with DirectInterface to their own Linux interface.
        secs.append(_sec("dropbear", "recovery", "dropbear", Origin.CREATE,
                         ("PasswordAuth", "off"), ("RootPasswordAuth", "off"),
                         ("Port", str(model.ssh.port)), ("DirectInterface", "lan"),
                         absent_options=("Interface",)))

    # ---- network (S2+)
    if n >= 2:
        trunks = model.trunk_ports()
        br = model.bridge.name
        secs.append(_sec("network", "br_trunk", "device", Origin.CREATE,
                         ("name", br), ("type", "bridge"), ("ports", ListValue(trunks)),
                         ("vlan_filtering", "1"), ("bridge_empty", "1")))
        for vid in model.bridge.vlans:
            secs.append(_sec("network", f"vlan{vid}", "bridge-vlan", Origin.CREATE,
                             ("device", br), ("vlan", str(vid)),
                             ("ports", ListValue(tuple(f"{p}:t" for p in trunks)))))
        mgmt_net = model.management.network
        for iface, vid in sorted(model.vlan_interfaces.items(), key=lambda kv: kv[1]):
            if vid == model.management.vlan:
                secs.append(_sec("network", iface, "interface", Origin.CREATE,
                                 ("device", f"{br}.{vid}"), ("proto", "static"),
                                 ("ipaddr", str(model.management_address)),
                                 ("netmask", str(mgmt_net.netmask)),
                                 ("gateway", str(model.management.gateway)),
                                 ("dns", ListValue(tuple(str(a) for a in model.management.dns)))))
            else:
                secs.append(_sec("network", iface, "interface", Origin.CREATE,
                                 ("device", f"{br}.{vid}"), ("proto", "none")))
        for port in model.disabled_ports():
            if port == prov.recovery_port and "recovery_lan" in overlays:
                continue
            secs.append(_sec("network", f"port_{port}", "device", Origin.CREATE,
                             ("name", port), ("enabled", "0")))
        if "recovery_lan" in overlays:
            secs.append(_sec("network", "br_lan", "device", Origin.CLAIM,
                             ("ports", ListValue((prov.recovery_port,))),
                             claim_match=(("name", "br-lan"),)))
            # I2.8 P4: the real S0 holds 'list ipaddr' with CIDR. The recovery address is
            # owned as the exact complete list (REPLACE_LIST deletes the option in either
            # form first, so no stale address survives); a scalar netmask must be absent.
            rif = ipaddress.IPv4Interface(f"{prov.recovery_address}/{prov.recovery_prefix}")
            secs.append(_sec("network", "lan", "interface", Origin.EXISTING,
                             ("device", "br-lan"), ("proto", "static"),
                             ("ipaddr", ListValue((rif.with_prefixlen,))),
                             absent_options=("netmask",)))
        absent += [("network", "wan"), ("network", "wan6")]
        if n >= 4:
            absent += [("network", "lan"), ("network", "br_lan")]

    # ---- dhcp (S2+)
    if n >= 2:
        absent.append(("dhcp", "wan"))
        if n >= 4:
            absent.append(("dhcp", "lan"))

    # ---- firewall (S2+)
    if n >= 2:
        fw = model.firewall
        deletions.append(DefaultDeletion(
            package="firewall", types=("zone", "forwarding", "rule"),
            requirement="every anonymous zone, forwarding and rule section must match the "
                        "S0 baseline approved in I2 (P-FW-DEFAULTS); otherwise refuse"))
        secs.append(_sec("firewall", "@defaults", "defaults", Origin.UNIQUE,
                         ("input", fw.input), ("output", fw.output), ("forward", fw.forward)))
        secs.append(_sec("firewall", "mgmt", "zone", Origin.CREATE,
                         ("name", mgmt_iface), ("network", ListValue((mgmt_iface,))),
                         ("input", "REJECT"), ("output", "ACCEPT"), ("forward", "REJECT")))
        for port in fw.management_tcp_ports:
            secs.append(_sec("firewall", f"mgmt_tcp_{port}", "rule", Origin.CREATE,
                             ("name", f"Allow-Management-TCP-{port}"), ("src", mgmt_iface),
                             ("proto", "tcp"), ("dest_port", str(port)), ("target", "ACCEPT")))
        if fw.management_icmpv4_echo:
            secs.append(_sec("firewall", "mgmt_ping", "rule", Origin.CREATE,
                             ("name", "Allow-Management-Ping"), ("src", mgmt_iface),
                             ("proto", "icmp"), ("icmp_type", ListValue(("echo-request",))),
                             ("family", "ipv4"), ("target", "ACCEPT")))
        if "recovery_zone" in overlays:
            secs.append(_sec("firewall", "recovery_zone", "zone", Origin.CREATE,
                             ("name", "recovery"), ("network", ListValue(("lan",))),
                             ("input", "REJECT"), ("output", "ACCEPT"), ("forward", "REJECT")))
            secs.append(_sec("firewall", "recovery_ssh", "rule", Origin.CREATE,
                             ("name", "Allow-Recovery-SSH"), ("src", "recovery"),
                             ("proto", "tcp"), ("dest_port", str(model.ssh.port)),
                             ("target", "ACCEPT")))

    # ---- recovery configuration must be absent from S4 on (I1-R2)
    if n >= 4:
        for key in RECOVERY_SECTIONS:
            if key not in absent:
                absent.append(key)

    # ---- wireless (S3+). In S2 radios_off is asserted (P-RADIOS-OFF), not written.
    if n >= 3:
        radio_off = "radios_off" in overlays
        by_role = {r.role: r for r in model.radios}
        for r in model.radios:  # sorted by UCI radio name in the model
            # band is owned (I2.8 P4): the real S0 radio0 is 5g, its approved role is 2g.
            pairs = [("band", r.band), ("channel", str(r.channel)), ("htmode", r.htmode),
                     ("country", model.security.country)]
            off = radio_off or not r.enabled
            if off:
                pairs.append(("disabled", "1"))
            secs.append(_sec("wireless", r.radio, "wifi-device", Origin.EXISTING, *pairs,
                             absent_options=() if off else ("disabled",)))
        absent += [("wireless", f"default_{r}") for r in model.platform.radios]
        for vap in model.vaps:  # sorted by section name in the model
            w = model.wifi[vap.wifi]
            no_isolation = () if w.isolate or w.bridge_isolate else ("isolate", "bridge_isolate")
            secs.append(_sec(
                "wireless", vap.section, "wifi-iface", Origin.CREATE,
                ("device", by_role[vap.radio_role].radio), ("mode", "ap"),
                ("network", w.interface), ("ssid", w.ssid),
                ("encryption", model.security.encryption), ("key", SecretRef(w.secret_ref)),
                ("hidden", "0"), ("wps_pushbutton", "0"), ("ieee80211r", "0"),
                ("isolate", "1" if w.isolate else None),
                ("bridge_isolate", "1" if w.bridge_isolate else None),
                absent_options=no_isolation))

    files = (
        FileSpec(path=model.sysctl.path, mode="0644",
                 content=tuple(f"{k}={v}" for k, v in model.sysctl.values.items())),
        FileSpec(path=m.SYSUPGRADE_FILE, mode="0644", required_lines=model.sysupgrade_include),
        FileSpec(path=m.MARKER_FILE, mode="0600"),
    )
    services = tuple(
        [ServiceSpec(s, enabled=False, running=False) for s in model.services.disabled]
        + [ServiceSpec(s, enabled=True, running=True) for s in model.services.enabled])

    return StageTarget(stage=stage, sections=tuple(secs), absent=tuple(absent),
                       default_deletions=tuple(deletions), files=files, services=services,
                       overlays=overlays,
                       marker=MarkerSpec(stage=stage, desired_sha256=m.desired_sha256(model),
                                         tool_version=m.TOOL_VERSION))


# --------------------------------------------------------------------------- gates (C6, R3, R4)

_MGMT_ACCESS = ("fresh SSH connection to {mgmt_address} through Management VLAN {mgmt_vlan}, "
                "verified against the trusted device host identity, authenticated with the "
                "required administrative key, independent of the temporary lan2 recovery "
                "connection")
_TOPOLOGY = ("approved AD-16 physical topology in place: wan uplink to hex ether2, lan1 trunk "
             "to xiaomi_02, no other production cabling")

PHASE_GATES = MappingProxyType({
    "S1": (
        Gate("P-S0-BASELINE", "PREREQUISITE", "the real xiaomi_01 baseline is observed and "
             "approved by the owner as the exact S0 baseline (synthetic or expected baselines "
             "and the first observation are never trusted automatically)", "I2"),
        Gate("P-DROPBEAR-UNIQUE", "PREREQUISITE", "exactly one dropbear section exists and it is "
             "the named dropbear.main (no anonymous or additional named instance); it is used in "
             "place, never renamed", "I2"),
        Gate("P-SYSTEM-UNIQUE", "PREREQUISITE", "exactly one anonymous system section exists", "I2"),
        Gate("P-NTP-SECTION", "PREREQUISITE", "named section system.ntp (type timeserver) exists", "I2"),
        Gate("P-KEY-ONLY", "PREREQUISITE", "key-only SSH login independently verified before "
             "password authentication is disabled (R5)", "I2"),
        # Not a prerequisite: the S1 change set creates the file, so it cannot block the phase
        # beforehand. It is verified after the change set, before CONFIRM_MARKER.
        Gate("V-MARKER-PACKAGE", "VERIFY", "the UCI package file /etc/config/ap_provision "
             "created by the change set exists before the confirmed stage marker is written; "
             "the marker is refused otherwise", "I3"),
        Gate("V-DROPBEAR-SINGLE", "VERIFY", "exactly one Dropbear instance (dropbear.main) runs "
             "after the change set and offers public key authentication only; not established "
             "offline", "I4"),
        Gate("V-SYSCTL", "VERIFY", "runtime forwarding sysctls are 0 after all reloads (R18.3)", "I4"),
        Gate("V-SERVICES", "VERIFY", "dnsmasq, odhcpd, uhttpd disabled and stopped; "
             "dropbear, firewall, sysntpd enabled and running", "I4"),
    ),
    "S2": (
        Gate("P-BRLAN-UNIQUE", "PREREQUISITE", "exactly one anonymous device section with name "
             "br-lan exists before it is claimed as network.br_lan", "I2"),
        Gate("P-FW-DEFAULTS", "PREREQUISITE", "anonymous firewall zones, forwardings and rules "
             "match the approved S0 baseline exactly; any extra section refuses the phase", "I2"),
        Gate("P-FW-DEFAULTS-UNIQUE", "PREREQUISITE", "exactly one firewall defaults section exists", "I2"),
        Gate("P-WAN-SECTIONS", "PREREQUISITE", "named sections network.wan, network.wan6 and "
             "dhcp.wan are observed before deletion (deleted only if present)", "I2"),
        Gate("P-VAPS-OFF", "PREREQUISITE", "no active VAP: every wifi-iface is one of "
             "default_radio0..2 with disabled=1 (E-WIFI-IFACES) and runtime wireless status "
             "reports zero interfaces on every radio (a radio that is up without interfaces does "
             "not broadcast; radio state alone is not evidence of an active VAP); the network "
             "phase writes no wireless configuration; refuse otherwise", "I2"),
        Gate("P-IP-BRIDGE-READY", "PREREQUISITE", "ip-bridge prepared offline from a trusted "
             "source with verified integrity (I2) and installed on the isolated device only in "
             "an authorized I4 operation; nothing is downloaded or installed in I1", "I2/I4"),
        Gate("V-BRLAN-CLAIM", "VERIFY", "renaming the anonymous br-lan device section to "
             "network.br_lan keeps the recovery LAN on lan2 working; not established offline", "I4"),
        Gate("V-FW-DEFAULTS-REMOVED", "VERIFY", "after removal of the default zones, "
             "forwardings and rules only the management and recovery rules accept input "
             "(nft ruleset review); not established offline", "I4"),
        Gate("V-PORT-DISABLE", "VERIFY", "effect of device 'enabled=0' on lan3 (link down, "
             "outside any bridge) is not established offline", "I4"),
        Gate("V-BRIDGE-VLAN", "VERIFY", "kernel bridge VLAN membership on the isolated device "
             "after S2 and before any production cutover: wan and lan1 tagged members of "
             "exactly VLANs 10, 20, 30, 40 and 99; no PVID or untagged/native VLAN; no VLAN 1 "
             "(ip-bridge 'bridge vlan show')", "I4 (isolated, before M8e)"),
        Gate("V-RECOVERY-LISTENER", "VERIFY", "binding of the temporary recovery Dropbear "
             "listener to the lan interface (DirectInterface) and key-only methods (R5, "
             "R18.4)", "I4"),
        Gate("V-MGMT-LISTENER", "VERIFY", "main Dropbear listener bound to br-trunk.99 "
             "(DirectInterface) and key-only (R5, R18.4)", "I4"),
    ),
    "S3": (
        Gate("P-DEFAULT-IFACES", "PREREQUISITE", "default wifi-iface section names "
             "default_radio0..2 are observed before deletion (deleted only if present)", "I2"),
        Gate("P-RADIO-MAPPING", "PREREQUISITE", "radio-to-PHY mapping practically verified before "
             "radios are configured: radio0 (dual-band PHY, configured 2g for IoT), radio1 (5 GHz "
             "HE), radio2 (2.4 GHz HE); the observed mapping is consistent but not final", "I4"),
        Gate("V-RADIOS-OFF", "VERIFY", "no production SSID is broadcast while radios are "
             "disabled", "I4"),
    ),
    "S4": (
        Gate("P-TRUNK-VLAN-VERIFIED", "PREREQUISITE", "V-BRIDGE-VLAN passed on the isolated "
             "device after S2; no production cutover before this", "I4"),
        Gate("P-FAILSAFE-TEST", "PREREQUISITE", "the approved isolated Failsafe acceptance test "
             "passed (AD-37, R17) before the production cutover", "I4"),
        Gate("P-TOPOLOGY", "PREREQUISITE", _TOPOLOGY + " (authorized production cutover, M8e)", "I5"),
        Gate("P-MGMT-ACCESS-VERIFIED", "PREREQUISITE", _MGMT_ACCESS + "; required before the "
             "remaining recovery path is removed", "I5"),
        Gate("V-BRIDGE-VLAN-PRODUCTION", "VERIFY", "kernel bridge VLAN membership repeated after "
             "the production cutover (same criteria as V-BRIDGE-VLAN)", "I5"),
        Gate("V-RECOVERY-REMOVED", "VERIFY", "recovery LAN, zone and listener absent; "
             "192.168.1.1 no longer answers; one Dropbear listener remains", "I5"),
        Gate("V-PORT-DISABLE-LAN2", "VERIFY", "effect of device 'enabled=0' on lan2 is not "
             "established offline", "I5"),
        Gate("V-MGMT-ACCESS-AFTER", "VERIFY", "a new Management SSH connection succeeds after "
             "the recovery path is removed", "I5"),
    ),
    "S5": (
        Gate("P-S4-CONFIRMED", "PREREQUISITE", "the S4 transaction was confirmed (stage marker S4 "
             "written by a successful transaction completion)", "I5"),
        Gate("P-MGMT-ACCESS-VERIFIED", "PREREQUISITE", _MGMT_ACCESS, "I5"),
        Gate("P-TOPOLOGY", "PREREQUISITE", _TOPOLOGY, "I5"),
        Gate("V-RADIO-ACTIVATION", "VERIFY", "removing 'disabled' activates the radios with "
             "the approved channel, width and country; not established offline", "I5"),
        Gate("V-GUEST-ISOLATION", "VERIFY", "runtime brport isolated=1 on both Guest ports "
             "before confirm (AD-30); transient exposure before this check is not excluded", "I5"),
        Gate("V-CLIENTS", "VERIFY", "owner client acceptance tests per SSID; cross-AP Guest "
             "isolation stays open (U8)", "I6"),
    ),
})


def gates(model: m.DesiredModel, stage: str) -> tuple[Gate, ...]:
    """Gates of a stage with the device-specific placeholders filled in."""
    check_stage(stage)
    if stage == "S0":
        return ()
    values = {"mgmt_address": str(model.management_address), "mgmt_vlan": str(model.management.vlan)}
    return tuple(Gate(g.id, g.kind, g.text.format(**values), g.milestone)
                 for g in PHASE_GATES[stage])


# --------------------------------------------------------------------------- S0 baseline (R18.5, I1-R1)

class Provenance(Enum):
    EXPECTED_DOCUMENTED = "expected (documented OpenWrt 25.12.6 defaults; not observed)"
    SYNTHETIC_TEST = "synthetic unit-test fixture (not an observed device export)"
    RECONSTRUCTED_TEST = ("reference S0 shape reconstructed from owner-reported live exports "
                          "(I2.8 P4), withheld identifiers replaced by synthetic values; not an "
                          "observed export, not an approved baseline")
    OBSERVED = "observed device export (I2; requires owner review)"
    APPROVED_OBSERVED = "owner-approved observed baseline (reviewed in Git; I2.9)"


# Layer 3 (I2-R8): the owner-approved S0 baseline, a reviewed structural specification in
# Git. EMPTY until the owner approves a real observation (I2.9); validate S1+, plan and
# baseline bind refuse while it is empty.



DOCUMENTED_DEFAULT_FW_RULES = (
    "Allow-DHCP-Renew", "Allow-Ping", "Allow-IGMP", "Allow-DHCPv6", "Allow-MLD",
    "Allow-ICMPv6-Input", "Allow-ICMPv6-Forward", "Allow-IPSec-ESP", "Allow-ISAKMP",
)

# Options that are hardware- or device-specific: never asserted, never copied, never rendered
# (their values stay on the device). dhcp_default_duid (network.globals, I2.8 P4) is a
# device-generated DHCP unique identifier, like ula_prefix a per-device value.
HARDWARE_SPECIFIC_OPTIONS = ("path", "macaddr", "ula_prefix", "cell_density", "dhcp_default_duid")

# Default radio bands of the real S0 (I2.8 P4, owner-reported exports). They differ from the
# approved target bands (model.platform.radios): radio0 is 5g on S0 and becomes 2g in S3.
S0_RADIO_BANDS = MappingProxyType({"radio0": "5g", "radio1": "5g", "radio2": "2g"})

# The five LED sections of the real S0: preserved, never claimed or modified (I2.8 P4).
S0_LED_SECTIONS = ("led_wan_port_link", "led_lan1_port_link", "led_lan2_port_link",
                   "led_lan3_port_link", "led_wan")


@dataclass(frozen=True)
class Expectation:
    id: str
    text: str


# Layer 1: partial expected-property assertions (documented defaults).
EXPECTED_S0: tuple[Expectation, ...] = (
    Expectation("E-NET-SECTIONS", "network holds exactly: interface loopback, globals globals, "
                "one anonymous device br-lan, interfaces lan, wan, wan6"),
    Expectation("E-NET-LAN", "network.lan: proto static, device br-lan, list ipaddr exactly "
                "192.168.1.1/24, no netmask"),
    Expectation("E-NET-BRLAN", "exactly one device named br-lan, type bridge, ports lan1 lan2 lan3"),
    Expectation("E-NET-WAN", "network.wan proto dhcp on device wan; network.wan6 proto dhcpv6"),
    Expectation("E-DHCP", "dhcp holds exactly: one anonymous dnsmasq, dhcp lan, dhcp wan, odhcpd odhcpd"),
    Expectation("E-DROPBEAR", "exactly one dropbear section, the named dropbear.main; no "
                "anonymous or other named instance"),
    Expectation("E-SYSTEM", "system holds exactly one anonymous system section, the named "
                "timeserver ntp and the five named led sections " + ", ".join(S0_LED_SECTIONS)
                + "; nothing else"),
    Expectation("E-WIFI-RADIOS", "wifi-device radio0, radio1, radio2 with the S0 default bands "
                "5g, 5g, 2g; no other wifi-device; radios are not required to be disabled"),
    Expectation("E-WIFI-IFACES", "wifi-iface default_radio0..2 only, each disabled=1, encryption "
                "none, on its own radio; no other wifi-iface (no active VAP)"),
    Expectation("E-FW-DEFAULTS", "firewall: one defaults section, zones named lan and wan only, "
                "one forwarding lan->wan, rules named only from the documented default list"),
    Expectation("E-NO-MARKER", "no ap_provision package"),
)

# Properties that cannot be known offline; they are established only by the owner-approved
# observation in I2 and are deliberately not asserted by EXPECTED_S0.
UNKNOWN_UNTIL_I2 = (
    "the exact S0 baseline: the reference shape is reconstructed from owner-reported exports "
    "(I2.8 P4); only the owner-approved observation (I2.9) is authoritative",
    "the NTP server list (unmanaged while O3 is unresolved)",
    "hardware- and device-specific values (path, macaddr, ula_prefix, cell_density, "
    "dhcp_default_duid) and the default SSID: never compared",
    "the final radio-to-PHY mapping (practical gate P-RADIO-MAPPING)",
    "the exact APK feed list (official-shaped classification is not authenticity)",
)


@dataclass(frozen=True)
class BaselineSection:
    """One section of an exact baseline. Every option or list present on the matching
    section must be listed in ``options``, ``lists``, ``match`` or ``other``; ``other``
    names are allowed with any value (their values are unknown until I2)."""

    package: str
    type: str
    name: str | None
    match: tuple[tuple[str, str], ...] = ()
    options: tuple[tuple[str, str], ...] = ()
    lists: tuple[tuple[str, tuple[str, ...]], ...] = ()
    other: tuple[str, ...] = ()

    def label(self) -> str:
        if self.name is not None:
            return f"{self.package}.{self.name}"
        cond = "".join(f" {k}={v}" for k, v in self.match)
        return f"{self.package} anonymous {self.type}{cond}"


# Owner-approved observed S0 (I2.9, 2026-12-07).
APPROVED_S0: tuple[BaselineSection, ...] = (
    BaselineSection('dhcp', 'dnsmasq', None, match=(), options=(('domainneeded', '1'), ('boguspriv', '1'), ('filterwin2k', '0'), ('localise_queries', '1'), ('rebind_protection', '1'), ('rebind_localhost', '1'), ('local', '/lan/'), ('domain', 'lan'), ('expandhosts', '1'), ('nonegcache', '0'), ('cachesize', '1000'), ('authoritative', '1'), ('readethers', '1'), ('leasefile', '/tmp/dhcp.leases'), ('resolvfile', '/tmp/resolv.conf.d/resolv.conf.auto'), ('nonwildcard', '1'), ('localservice', '1'), ('ednspacket_max', '1232'), ('filter_aaaa', '0'), ('filter_a', '0')), lists=(), other=()),
    BaselineSection('dhcp', 'dhcp', 'lan', match=(), options=(('interface', 'lan'), ('start', '100'), ('limit', '150'), ('leasetime', '12h'), ('dhcpv4', 'server'), ('dhcpv6', 'server'), ('ra', 'server'), ('ra_slaac', '1')), lists=(('ra_flags', ('managed-config', 'other-config')),), other=()),
    BaselineSection('dhcp', 'dhcp', 'wan', match=(), options=(('interface', 'wan'), ('ignore', '1')), lists=(), other=()),
    BaselineSection('dhcp', 'odhcpd', 'odhcpd', match=(), options=(('maindhcp', '0'), ('leasefile', '/tmp/odhcpd.leases'), ('leasetrigger', '/usr/sbin/odhcpd-update'), ('loglevel', '4'), ('piodir', '/tmp/odhcpd-piodir'), ('hostsdir', '/tmp/hosts')), lists=(), other=()),
    BaselineSection('dropbear', 'dropbear', 'main', match=(), options=(('enable', '1'), ('PasswordAuth', 'on'), ('RootPasswordAuth', 'on'), ('Port', '22')), lists=(), other=()),
    BaselineSection('firewall', 'defaults', None, match=(), options=(('syn_flood', '1'), ('input', 'REJECT'), ('output', 'ACCEPT'), ('forward', 'REJECT')), lists=(), other=()),
    BaselineSection('firewall', 'zone', None, match=(('name', 'lan'),), options=(('input', 'ACCEPT'), ('output', 'ACCEPT'), ('forward', 'ACCEPT')), lists=(('network', ('lan',)),), other=()),
    BaselineSection('firewall', 'zone', None, match=(('name', 'wan'),), options=(('input', 'REJECT'), ('output', 'ACCEPT'), ('forward', 'DROP'), ('masq', '1'), ('mtu_fix', '1')), lists=(('network', ('wan', 'wan6')),), other=()),
    BaselineSection('firewall', 'forwarding', None, match=(), options=(('src', 'lan'), ('dest', 'wan')), lists=(), other=()),
    BaselineSection('firewall', 'rule', None, match=(('name', 'Allow-DHCP-Renew'),), options=(('src', 'wan'), ('proto', 'udp'), ('dest_port', '68'), ('target', 'ACCEPT'), ('family', 'ipv4')), lists=(), other=()),
    BaselineSection('firewall', 'rule', None, match=(('name', 'Allow-Ping'),), options=(('src', 'wan'), ('proto', 'icmp'), ('icmp_type', 'echo-request'), ('family', 'ipv4'), ('target', 'ACCEPT')), lists=(), other=()),
    BaselineSection('firewall', 'rule', None, match=(('name', 'Allow-IGMP'),), options=(('src', 'wan'), ('proto', 'igmp'), ('family', 'ipv4'), ('target', 'ACCEPT')), lists=(), other=()),
    BaselineSection('firewall', 'rule', None, match=(('name', 'Allow-DHCPv6'),), options=(('src', 'wan'), ('proto', 'udp'), ('dest_port', '546'), ('family', 'ipv6'), ('target', 'ACCEPT')), lists=(), other=()),
    BaselineSection('firewall', 'rule', None, match=(('name', 'Allow-MLD'),), options=(('src', 'wan'), ('proto', 'icmp'), ('src_ip', 'fe80::/10'), ('family', 'ipv6'), ('target', 'ACCEPT')), lists=(('icmp_type', ('130/0', '131/0', '132/0', '143/0')),), other=()),
    BaselineSection('firewall', 'rule', None, match=(('name', 'Allow-ICMPv6-Input'),), options=(('src', 'wan'), ('proto', 'icmp'), ('limit', '1000/sec'), ('family', 'ipv6'), ('target', 'ACCEPT')), lists=(('icmp_type', ('echo-request', 'echo-reply', 'destination-unreachable', 'packet-too-big', 'time-exceeded', 'bad-header', 'unknown-header-type', 'router-solicitation', 'neighbour-solicitation', 'router-advertisement', 'neighbour-advertisement')),), other=()),
    BaselineSection('firewall', 'rule', None, match=(('name', 'Allow-ICMPv6-Forward'),), options=(('src', 'wan'), ('dest', '*'), ('proto', 'icmp'), ('limit', '1000/sec'), ('family', 'ipv6'), ('target', 'ACCEPT')), lists=(('icmp_type', ('echo-request', 'echo-reply', 'destination-unreachable', 'packet-too-big', 'time-exceeded', 'bad-header', 'unknown-header-type')),), other=()),
    BaselineSection('firewall', 'rule', None, match=(('name', 'Allow-IPSec-ESP'),), options=(('src', 'wan'), ('dest', 'lan'), ('proto', 'esp'), ('target', 'ACCEPT')), lists=(), other=()),
    BaselineSection('firewall', 'rule', None, match=(('name', 'Allow-ISAKMP'),), options=(('src', 'wan'), ('dest', 'lan'), ('dest_port', '500'), ('proto', 'udp'), ('target', 'ACCEPT')), lists=(), other=()),
    BaselineSection('network', 'interface', 'loopback', match=(), options=(('device', 'lo'), ('proto', 'static')), lists=(('ipaddr', ('127.0.0.1/8',)),), other=()),
    BaselineSection('network', 'globals', 'globals', match=(), options=(), lists=(), other=('dhcp_default_duid', 'ula_prefix')),
    BaselineSection('network', 'device', None, match=(('name', 'br-lan'),), options=(('type', 'bridge'),), lists=(('ports', ('lan1', 'lan2', 'lan3')),), other=()),
    BaselineSection('network', 'interface', 'lan', match=(), options=(('device', 'br-lan'), ('proto', 'static'), ('ip6assign', '60')), lists=(('ipaddr', ('192.168.1.1/24',)),), other=()),
    BaselineSection('network', 'interface', 'wan', match=(), options=(('device', 'wan'), ('proto', 'dhcp')), lists=(), other=()),
    BaselineSection('network', 'interface', 'wan6', match=(), options=(('device', 'wan'), ('proto', 'dhcpv6')), lists=(), other=()),
    BaselineSection('system', 'system', None, match=(), options=(('hostname', 'OpenWrt'), ('timezone', 'GMT0'), ('zonename', 'UTC'), ('ttylogin', '0'), ('log_size', '128'), ('urandom_seed', '0')), lists=(), other=()),
    BaselineSection('system', 'timeserver', 'ntp', match=(), options=(('enabled', '1'), ('enable_server', '0')), lists=(), other=('server',)),
    BaselineSection('system', 'led', 'led_wan_port_link', match=(), options=(('name', 'WAN-PORT-LINK'), ('sysfs', '90000.mdio-1:01:green:wan'), ('trigger', 'netdev'), ('mode', 'tx rx link_10 link_100 link_1000'), ('dev', 'wan')), lists=(), other=()),
    BaselineSection('system', 'led', 'led_lan1_port_link', match=(), options=(('name', 'LAN1-PORT-LINK'), ('sysfs', '90000.mdio-1:02:green:lan'), ('trigger', 'netdev'), ('mode', 'tx rx link_10 link_100 link_1000'), ('dev', 'lan1')), lists=(), other=()),
    BaselineSection('system', 'led', 'led_lan2_port_link', match=(), options=(('name', 'LAN2-PORT-LINK'), ('sysfs', '90000.mdio-1:03:green:lan'), ('trigger', 'netdev'), ('mode', 'tx rx link_10 link_100 link_1000'), ('dev', 'lan2')), lists=(), other=()),
    BaselineSection('system', 'led', 'led_lan3_port_link', match=(), options=(('name', 'LAN3-PORT-LINK'), ('sysfs', '90000.mdio-1:04:green:lan'), ('trigger', 'netdev'), ('mode', 'tx rx link_10 link_100 link_1000'), ('dev', 'lan3')), lists=(), other=()),
    BaselineSection('system', 'led', 'led_wan', match=(), options=(('name', 'WAN'), ('sysfs', 'blue:network'), ('trigger', 'netdev'), ('mode', 'link tx rx'), ('dev', 'wan')), lists=(), other=()),
    BaselineSection('wireless', 'wifi-device', 'radio0', match=(), options=(('type', 'mac80211'), ('band', '5g'), ('channel', '36'), ('htmode', 'VHT80')), lists=(), other=('path',)),
    BaselineSection('wireless', 'wifi-iface', 'default_radio0', match=(), options=(('device', 'radio0'), ('network', 'lan'), ('mode', 'ap'), ('encryption', 'none'), ('disabled', '1')), lists=(), other=('ssid',)),
    BaselineSection('wireless', 'wifi-device', 'radio1', match=(), options=(('type', 'mac80211'), ('band', '5g'), ('channel', '36'), ('htmode', 'HE80')), lists=(), other=('path',)),
    BaselineSection('wireless', 'wifi-iface', 'default_radio1', match=(), options=(('device', 'radio1'), ('network', 'lan'), ('mode', 'ap'), ('encryption', 'none'), ('disabled', '1')), lists=(), other=('ssid',)),
    BaselineSection('wireless', 'wifi-device', 'radio2', match=(), options=(('type', 'mac80211'), ('band', '2g'), ('channel', '1'), ('htmode', 'HE20')), lists=(), other=('path',)),
    BaselineSection('wireless', 'wifi-iface', 'default_radio2', match=(), options=(('device', 'radio2'), ('network', 'lan'), ('mode', 'ap'), ('encryption', 'none'), ('disabled', '1')), lists=(), other=('ssid',)),
)

ICMPV6_INPUT_TYPES = ("echo-request", "echo-reply", "destination-unreachable", "packet-too-big",
                      "time-exceeded", "bad-header", "unknown-header-type", "router-solicitation",
                      "neighbour-solicitation", "router-advertisement", "neighbour-advertisement")
MLD_TYPES = ("130/0", "131/0", "132/0", "143/0")


def reference_s0_baseline(platform_radios=None) -> tuple[BaselineSection, ...]:
    """Layer 2: the reference S0 shape (I2.8 practical finding P4).

    Reconstructed from the owner-reported read-only UCI exports of xiaomi_01 (OpenWrt 25.12.6,
    r33311-981c978eff). Every section, option and list is listed; values are compared except
    hardware- or device-specific options (``HARDWARE_SPECIFIC_OPTIONS``), the NTP server list
    (O3) and the default SSID, which are listed by name only (``other``). It is NOT an
    approved baseline: ``APPROVED_S0`` stays empty until the owner approves an observation
    (I2.9, P-S0-BASELINE). ``platform_radios`` only names the radios; the S0 bands are
    ``S0_RADIO_BANDS``.
    """
    radios = list(platform_radios or S0_RADIO_BANDS)
    B = BaselineSection
    spec = [
        B("network", "interface", "loopback", options=(("device", "lo"), ("proto", "static")),
          lists=(("ipaddr", ("127.0.0.1/8",)),)),
        B("network", "globals", "globals", other=("dhcp_default_duid", "ula_prefix")),
        B("network", "device", None, match=(("name", "br-lan"),), options=(("type", "bridge"),),
          lists=(("ports", ("lan1", "lan2", "lan3")),)),
        B("network", "interface", "lan", options=(("device", "br-lan"), ("proto", "static"),
          ("ip6assign", "60")), lists=(("ipaddr", ("192.168.1.1/24",)),)),
        B("network", "interface", "wan", options=(("device", "wan"), ("proto", "dhcp"))),
        B("network", "interface", "wan6", options=(("device", "wan"), ("proto", "dhcpv6"))),
        B("dhcp", "dnsmasq", None, options=(
            ("domainneeded", "1"), ("boguspriv", "1"), ("filterwin2k", "0"),
            ("localise_queries", "1"), ("rebind_protection", "1"), ("rebind_localhost", "1"),
            ("local", "/lan/"), ("domain", "lan"), ("expandhosts", "1"), ("nonegcache", "0"),
            ("cachesize", "1000"), ("authoritative", "1"), ("readethers", "1"),
            ("leasefile", "/tmp/dhcp.leases"),
            ("resolvfile", "/tmp/resolv.conf.d/resolv.conf.auto"), ("nonwildcard", "1"),
            ("localservice", "1"), ("ednspacket_max", "1232"), ("filter_aaaa", "0"),
            ("filter_a", "0"))),
        B("dhcp", "dhcp", "lan", options=(
            ("interface", "lan"), ("start", "100"), ("limit", "150"), ("leasetime", "12h"),
            ("dhcpv4", "server"), ("dhcpv6", "server"), ("ra", "server"), ("ra_slaac", "1")),
          lists=(("ra_flags", ("managed-config", "other-config")),)),
        B("dhcp", "dhcp", "wan", options=(("interface", "wan"), ("ignore", "1"))),
        B("dhcp", "odhcpd", "odhcpd", options=(
            ("maindhcp", "0"), ("leasefile", "/tmp/odhcpd.leases"),
            ("leasetrigger", "/usr/sbin/odhcpd-update"), ("loglevel", "4"),
            ("piodir", "/tmp/odhcpd-piodir"), ("hostsdir", "/tmp/hosts"))),
        B("dropbear", "dropbear", "main", options=(("enable", "1"), ("PasswordAuth", "on"),
          ("RootPasswordAuth", "on"), ("Port", "22"))),
        B("system", "system", None, options=(
            ("hostname", "OpenWrt"), ("timezone", "GMT0"), ("zonename", "UTC"),
            ("ttylogin", "0"), ("log_size", "128"), ("urandom_seed", "0"))),
        B("system", "timeserver", "ntp", options=(("enabled", "1"), ("enable_server", "0")),
          other=("server",)),
    ]
    leds = (("led_wan_port_link", "WAN-PORT-LINK", "90000.mdio-1:01:green:wan",
             "tx rx link_10 link_100 link_1000", "wan"),
            ("led_lan1_port_link", "LAN1-PORT-LINK", "90000.mdio-1:02:green:lan",
             "tx rx link_10 link_100 link_1000", "lan1"),
            ("led_lan2_port_link", "LAN2-PORT-LINK", "90000.mdio-1:03:green:lan",
             "tx rx link_10 link_100 link_1000", "lan2"),
            ("led_lan3_port_link", "LAN3-PORT-LINK", "90000.mdio-1:04:green:lan",
             "tx rx link_10 link_100 link_1000", "lan3"),
            ("led_wan", "WAN", "blue:network", "link tx rx", "wan"))
    for name, label, sysfs, mode, dev in leds:
        spec.append(B("system", "led", name, options=(("name", label), ("sysfs", sysfs),
                      ("trigger", "netdev"), ("mode", mode), ("dev", dev))))
    s0_radio = {"radio0": ("36", "VHT80"), "radio1": ("36", "HE80"), "radio2": ("1", "HE20")}
    for radio in radios:
        channel, htmode = s0_radio[radio]
        spec.append(B("wireless", "wifi-device", radio, options=(
            ("type", "mac80211"), ("band", S0_RADIO_BANDS[radio]), ("channel", channel),
            ("htmode", htmode)), other=("path",)))
        spec.append(B("wireless", "wifi-iface", f"default_{radio}", options=(
            ("device", radio), ("network", "lan"), ("mode", "ap"), ("encryption", "none"),
            ("disabled", "1")), other=("ssid",)))
    rule = lambda name, *opts, lists=(): B("firewall", "rule", None,  # noqa: E731
                                          match=(("name", name),), options=opts, lists=lists)
    spec += [
        B("firewall", "defaults", None, options=(("syn_flood", "1"), ("input", "REJECT"),
          ("output", "ACCEPT"), ("forward", "REJECT"))),
        B("firewall", "zone", None, match=(("name", "lan"),), options=(("input", "ACCEPT"),
          ("output", "ACCEPT"), ("forward", "ACCEPT")), lists=(("network", ("lan",)),)),
        B("firewall", "zone", None, match=(("name", "wan"),), options=(("input", "REJECT"),
          ("output", "ACCEPT"), ("forward", "DROP"), ("masq", "1"), ("mtu_fix", "1")),
          lists=(("network", ("wan", "wan6")),)),
        B("firewall", "forwarding", None, match=(("src", "lan"), ("dest", "wan"))),
        rule("Allow-DHCP-Renew", ("src", "wan"), ("proto", "udp"), ("dest_port", "68"),
             ("target", "ACCEPT"), ("family", "ipv4")),
        rule("Allow-Ping", ("src", "wan"), ("proto", "icmp"), ("icmp_type", "echo-request"),
             ("family", "ipv4"), ("target", "ACCEPT")),
        rule("Allow-IGMP", ("src", "wan"), ("proto", "igmp"), ("family", "ipv4"),
             ("target", "ACCEPT")),
        rule("Allow-DHCPv6", ("src", "wan"), ("proto", "udp"), ("dest_port", "546"),
             ("family", "ipv6"), ("target", "ACCEPT")),
        rule("Allow-MLD", ("src", "wan"), ("proto", "icmp"), ("src_ip", "fe80::/10"),
             ("family", "ipv6"), ("target", "ACCEPT"), lists=(("icmp_type", MLD_TYPES),)),
        rule("Allow-ICMPv6-Input", ("src", "wan"), ("proto", "icmp"), ("limit", "1000/sec"),
             ("family", "ipv6"), ("target", "ACCEPT"),
             lists=(("icmp_type", ICMPV6_INPUT_TYPES),)),
        rule("Allow-ICMPv6-Forward", ("src", "wan"), ("dest", "*"), ("proto", "icmp"),
             ("limit", "1000/sec"), ("family", "ipv6"), ("target", "ACCEPT"),
             lists=(("icmp_type", ICMPV6_INPUT_TYPES[:7]),)),
        rule("Allow-IPSec-ESP", ("src", "wan"), ("dest", "lan"), ("proto", "esp"),
             ("target", "ACCEPT")),
        rule("Allow-ISAKMP", ("src", "wan"), ("dest", "lan"), ("dest_port", "500"),
             ("proto", "udp"), ("target", "ACCEPT")),
    ]
    return tuple(spec)


@dataclass(frozen=True)
class S0Result:
    """Result of an offline S0 comparison. Deviations name sections and option names,
    never values."""

    provenance: Provenance
    expected_property_deviations: tuple[tuple[str, str], ...]  # layer 1 (partial)
    exact_deviations: tuple[tuple[str, str], ...]              # layer 2 (exact, reference)

    @property
    def deviations(self) -> tuple[tuple[str, str], ...]:
        return self.expected_property_deviations + self.exact_deviations

    @property
    def expected_property_match(self) -> bool:
        return not self.expected_property_deviations

    @property
    def exact_synthetic_match(self) -> bool:
        return not self.exact_deviations

    @property
    def matches(self) -> bool:
        return not self.deviations

    @property
    def approved_baseline(self) -> str:
        return "NOT APPROVED: the real baseline is observed and approved by the owner in I2"

    @property
    def authorizes_mutation(self) -> bool:
        """Always False: neither expected nor synthetic baselines authorize changes (C6)."""
        return False


def _exact_deviations(sections, spec, *, types=None, options=None) -> list[tuple[str, str]]:
    """``types``/``options``: approved identifier allowlists for untrusted (observed) input.
    When given, an unlisted section type or option name is replaced by a fixed placeholder
    in the diagnostic (I2 final review F2). I1 synthetic checks pass neither."""
    def t_(name):
        return name if types is None or name in types else "<unexpected-section-type>"

    def o_(name):
        return name if options is None or name in options else "<unexpected-option>"
    dev: list[tuple[str, str]] = []
    spec_packages = {b.package for b in spec}
    for package in sorted({s.package for s in sections} - spec_packages):
        dev.append(("X-PACKAGE", f"unexpected package {package}"))
    matched: dict[int, ParsedSection] = {}
    for s in sections:
        if s.package not in spec_packages:
            continue
        cands = [i for i, b in enumerate(spec)
                 if b.package == s.package and b.type == s.type and b.name == s.name
                 and (s.name is not None or all(s.option(k) == v for k, v in b.match))]
        if not cands:
            kind = "named" if s.name is not None else "anonymous"
            dev.append(("X-UNEXPECTED", f"{s.package}: unexpected {kind} {t_(s.type)} section"))
            continue
        i = cands[0]
        if i in matched:
            dev.append(("X-DUPLICATE", f"{spec[i].label()}: duplicate section"))
            continue
        matched[i] = s
    for i, b in enumerate(spec):
        s = matched.get(i)
        if s is None:
            dev.append(("X-MISSING", f"{b.label()}: missing section"))
            continue
        allowed = ({k for k, _ in b.match} | {k for k, _ in b.options}
                   | {k for k, _ in b.lists} | set(b.other))
        for k, v in b.options:
            if s.option(k) != v:
                dev.append(("X-OPTION", f"{b.label()}: option {k} missing or different"))
        for k, v in b.lists:
            if s.list(k) != v:
                dev.append(("X-OPTION", f"{b.label()}: list {k} missing or different"))
        for k, _ in s.options:
            if k not in allowed:
                dev.append(("X-OPTION", f"{b.label()}: unexpected option {o_(k)}"))
        for k, _ in s.lists:
            if k not in allowed:
                dev.append(("X-OPTION", f"{b.label()}: unexpected list {o_(k)}"))
    return dev


def check_expected_s0(sections: tuple[ParsedSection, ...], provenance: Provenance,
                      platform_radios=None) -> S0Result:
    """Compare a parsed export with the S0 expectations.

    Layer 1 checks the partial assertions (EXPECTED_S0). Layer 2 compares the export exactly
    with the reference S0 shape (``reference_s0_baseline``): missing and unexpected sections, missing or
    different security-relevant options and unexpected options are deviations. Unexpected
    content is reported, never normalized away (C6). OBSERVED input is refused in I1: real
    observations are collected and approved by the owner in I2; the first observation is
    never adopted as trusted automatically.
    """
    if provenance is Provenance.OBSERVED:
        raise StageError("observed baselines are collected and reviewed in I2; refused in I1")
    if provenance not in (Provenance.SYNTHETIC_TEST, Provenance.RECONSTRUCTED_TEST):
        raise StageError("only offline test fixtures can be checked offline")
    radios = dict(platform_radios or S0_RADIO_BANDS)
    dev = expected_property_deviations(sections, radios)
    exact = _exact_deviations(sections, reference_s0_baseline(radios))
    return S0Result(provenance=provenance, expected_property_deviations=tuple(dev),
                    exact_deviations=tuple(exact))


def expected_property_deviations(sections: tuple[ParsedSection, ...],
                                 radios: dict) -> list[tuple[str, str]]:
    """Layer 1 (EXPECTED_S0) checks, shared by the offline synthetic check and the I2
    observation comparison. Deviations carry fixed ids and texts, never values."""
    dev: list[tuple[str, str]] = []

    def pkg(name):
        return [s for s in sections if s.package == name]

    def named(package, name):
        found = [s for s in sections if s.package == package and s.name == name]
        return found[0] if len(found) == 1 else None

    net = pkg("network")
    sig = sorted((s.type, s.name or ("@" + (s.option("name") or ""))) for s in net)
    expected_sig = sorted([("interface", "loopback"), ("globals", "globals"),
                           ("device", "@br-lan"), ("interface", "lan"),
                           ("interface", "wan"), ("interface", "wan6")])
    if sig != expected_sig:
        dev.append(("E-NET-SECTIONS", "network sections differ from the expected set"))
    lan = named("network", "lan")
    if lan is None or (lan.option("proto"), lan.option("device"), lan.list("ipaddr"),
                       lan.option("ipaddr"), lan.option("netmask")) != \
            ("static", "br-lan", ("192.168.1.1/24",), None, None):
        dev.append(("E-NET-LAN", "network.lan differs from the expected recovery address"))
    brlan = [s for s in net if s.type == "device" and s.name is None and s.option("name") == "br-lan"]
    if len(brlan) != 1 or brlan[0].option("type") != "bridge" or brlan[0].list("ports") != ("lan1", "lan2", "lan3"):
        dev.append(("E-NET-BRLAN", "br-lan device missing, duplicated or with other ports"))
    wan, wan6 = named("network", "wan"), named("network", "wan6")
    if (wan is None or (wan.option("proto"), wan.option("device")) != ("dhcp", "wan")
            or wan6 is None or wan6.option("proto") != "dhcpv6"):
        dev.append(("E-NET-WAN", "wan/wan6 differ from the expected DHCP clients"))

    dhcp_sig = sorted((s.type, s.name or "@") for s in pkg("dhcp"))
    if dhcp_sig != sorted([("dnsmasq", "@"), ("dhcp", "lan"), ("dhcp", "wan"), ("odhcpd", "odhcpd")]):
        dev.append(("E-DHCP", "dhcp sections differ from the expected set"))

    dropbear = pkg("dropbear")
    if len(dropbear) != 1 or dropbear[0].name != "main" or dropbear[0].type != "dropbear":
        dev.append(("E-DROPBEAR", "dropbear sections differ (expected exactly one, the named "
                                  "dropbear.main)"))

    system_sig = sorted((s.type, s.name or "@") for s in pkg("system"))
    if system_sig != sorted([("system", "@"), ("timeserver", "ntp")]
                            + [("led", n) for n in S0_LED_SECTIONS]):
        dev.append(("E-SYSTEM", "system sections differ (expected one anonymous system, "
                                "system.ntp and the five LED sections only)"))

    wifi = pkg("wireless")
    devices = [s for s in wifi if s.type == "wifi-device"]
    if sorted(s.name or "" for s in devices) != sorted(radios):
        dev.append(("E-WIFI-RADIOS", "wifi-device set differs from the platform radios"))
    for s in devices:
        if s.name in radios and s.option("band") != S0_RADIO_BANDS.get(s.name):
            dev.append(("E-WIFI-RADIOS", f"wireless.{s.name} band differs from the S0 default"))
    ifaces = [s for s in wifi if s.type == "wifi-iface"]
    if sorted(s.name or "" for s in ifaces) != sorted(f"default_{r}" for r in radios):
        dev.append(("E-WIFI-IFACES", "wifi-iface set differs from the expected defaults"))
    for s in ifaces:
        if s.option("encryption") != "none" or s.option("device") != (s.name or "").removeprefix("default_"):
            dev.append(("E-WIFI-IFACES", "a default wifi-iface differs in encryption or radio"))
        if s.option("disabled") != "1":
            dev.append(("E-WIFI-IFACES", "a default wifi-iface is not disabled (active VAP)"))
    if [s for s in wifi if s.type not in ("wifi-device", "wifi-iface")]:
        dev.append(("E-WIFI-IFACES", "unexpected wireless section types"))

    fw = pkg("firewall")
    zones = sorted(s.option("name") or "" for s in fw if s.type == "zone")
    fwd = [(s.option("src"), s.option("dest")) for s in fw if s.type == "forwarding"]
    rules = [s.option("name") or "" for s in fw if s.type == "rule"]
    defaults = [s for s in fw if s.type == "defaults"]
    others = [s for s in fw if s.type not in ("zone", "forwarding", "rule", "defaults")]
    named_fw = [s for s in fw if s.name is not None]
    if (len(defaults) != 1 or zones != ["lan", "wan"] or fwd != [("lan", "wan")]
            or any(r not in DOCUMENTED_DEFAULT_FW_RULES for r in rules)
            or len(set(rules)) != len(rules) or others or named_fw):
        dev.append(("E-FW-DEFAULTS", "firewall sections differ from the documented defaults"))

    if pkg("ap_provision"):
        dev.append(("E-NO-MARKER", "ap_provision package present"))
    return dev
