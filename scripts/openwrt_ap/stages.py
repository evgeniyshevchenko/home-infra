"""Provisioning stage model S0-S5 (offline, I1).

The desired model describes only the final state (S5). Temporary provisioning conditions are
lifecycle overlays defined here, in reviewed code:

- ``recovery_lan``   temporary LAN on the recovery port (lan2) with 192.168.1.1/24 (S2-S3);
- ``recovery_zone``  firewall zone and SSH rule for that LAN (S2-S3);
- ``recovery_ssh``   second Dropbear listener on that LAN, key-only (S2-S3);
- ``radios_off``     all radios disabled while isolated (S2-S4).

In S1 the factory default LAN is untouched and is itself the recovery path. In S2 (network
phase) ``radios_off`` is an asserted precondition (the documented default is disabled radios,
gate P-RADIOS-OFF); wireless sections are first written in S3 so that every phase delta only
contains operations of its own phase (I1-C6).

A stage target states what must be present (``sections``), which named sections must be
absent (``absent``), which options must be absent (``Section.absent_options``) and the stage
marker that a future transaction writes only on successful confirmation (``marker``).
Everything else on the device is unmanaged.

``build_target(model, stage)`` is a pure function: it builds new immutable objects on every
call and never mutates the model. S0 is not a target: it is an *expected* baseline
(``EXPECTED_S0`` and ``synthetic_s0_baseline``) that a real observation must be compared with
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
    "S2": ("recovery_lan", "recovery_zone", "recovery_ssh", "radios_off"),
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
    secs.append(_sec("dropbear", "main", "dropbear", Origin.CLAIM, *main,
                     absent_options=main_absent))
    if "recovery_ssh" in overlays:
        secs.append(_sec("dropbear", "recovery", "dropbear", Origin.CREATE,
                         ("PasswordAuth", "off"), ("RootPasswordAuth", "off"),
                         ("Port", str(model.ssh.port)), ("Interface", "lan"),
                         absent_options=("DirectInterface",)))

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
            rnet = ipaddress.IPv4Network(f"{prov.recovery_address}/{prov.recovery_prefix}",
                                         strict=False)
            secs.append(_sec("network", "lan", "interface", Origin.EXISTING,
                             ("device", "br-lan"), ("proto", "static"),
                             ("ipaddr", str(prov.recovery_address)),
                             ("netmask", str(rnet.netmask))))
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
            pairs = [("channel", str(r.channel)), ("htmode", r.htmode),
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
        Gate("P-DROPBEAR-UNIQUE", "PREREQUISITE", "exactly one anonymous dropbear section exists "
             "before it is claimed as dropbear.main", "I2"),
        Gate("P-SYSTEM-UNIQUE", "PREREQUISITE", "exactly one anonymous system section exists", "I2"),
        Gate("P-NTP-SECTION", "PREREQUISITE", "named section system.ntp (type timeserver) exists", "I2"),
        Gate("P-KEY-ONLY", "PREREQUISITE", "key-only SSH login independently verified before "
             "password authentication is disabled (R5)", "I2"),
        # Not a prerequisite: the S1 change set creates the file, so it cannot block the phase
        # beforehand. It is verified after the change set, before CONFIRM_MARKER.
        Gate("V-MARKER-PACKAGE", "VERIFY", "the UCI package file /etc/config/ap_provision "
             "created by the change set exists before the confirmed stage marker is written; "
             "the marker is refused otherwise", "I3"),
        Gate("V-CLAIM-RENAME", "VERIFY", "renaming the anonymous dropbear section to "
             "dropbear.main keeps a single working listener; not established offline", "I4"),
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
        Gate("P-RADIOS-OFF", "PREREQUISITE", "all radios are observed disabled (E-WIFI-RADIOS); "
             "the network phase writes no wireless configuration; refuse otherwise", "I2"),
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
             "listener to the lan interface and key-only methods (R5, R18.4)", "I4"),
        Gate("V-MGMT-LISTENER", "VERIFY", "main Dropbear listener bound to br-trunk.99 "
             "(DirectInterface) and key-only (R5, R18.4)", "I4"),
    ),
    "S3": (
        Gate("P-DEFAULT-IFACES", "PREREQUISITE", "default wifi-iface section names "
             "default_radio0..2 are observed before deletion (deleted only if present)", "I2"),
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
    OBSERVED = "observed device export (I2; requires owner review)"
    APPROVED_OBSERVED = "owner-approved observed baseline (reviewed in Git; I2.9)"


# Layer 3 (I2-R8): the owner-approved S0 baseline, a reviewed structural specification in
# Git. EMPTY until the owner approves a real observation (I2.9); validate S1+, plan and
# baseline bind refuse while it is empty.
APPROVED_S0: tuple = ()


DOCUMENTED_DEFAULT_FW_RULES = (
    "Allow-DHCP-Renew", "Allow-Ping", "Allow-IGMP", "Allow-DHCPv6", "Allow-MLD",
    "Allow-ICMPv6-Input", "Allow-ICMPv6-Forward", "Allow-IPSec-ESP", "Allow-ISAKMP",
)

# Options that are hardware-specific: never asserted, never copied, never rendered.
HARDWARE_SPECIFIC_OPTIONS = ("path", "macaddr", "ula_prefix", "cell_density")


@dataclass(frozen=True)
class Expectation:
    id: str
    text: str


# Layer 1: partial expected-property assertions (documented defaults).
EXPECTED_S0: tuple[Expectation, ...] = (
    Expectation("E-NET-SECTIONS", "network holds exactly: interface loopback, globals globals, "
                "one anonymous device br-lan, interfaces lan, wan, wan6"),
    Expectation("E-NET-LAN", "network.lan: proto static, device br-lan, ipaddr 192.168.1.1, "
                "netmask 255.255.255.0"),
    Expectation("E-NET-BRLAN", "exactly one device named br-lan, type bridge, ports lan1 lan2 lan3"),
    Expectation("E-NET-WAN", "network.wan proto dhcp on device wan; network.wan6 proto dhcpv6"),
    Expectation("E-DHCP", "dhcp holds exactly: one anonymous dnsmasq, dhcp lan, dhcp wan, odhcpd odhcpd"),
    Expectation("E-DROPBEAR", "exactly one anonymous dropbear section, no named instances"),
    Expectation("E-SYSTEM", "system holds exactly one anonymous system section and the named "
                "timeserver ntp, nothing else"),
    Expectation("E-WIFI-RADIOS", "wifi-device radio0, radio1, radio2 with disabled=1 and the "
                "platform band; no other wifi-device"),
    Expectation("E-WIFI-IFACES", "wifi-iface default_radio0..2 only, encryption none, on "
                "their own radio; no other wifi-iface"),
    Expectation("E-FW-DEFAULTS", "firewall: one defaults section, zones named lan and wan only, "
                "one forwarding lan->wan, rules named only from the documented default list"),
    Expectation("E-NO-MARKER", "no ap_provision package"),
)

# Properties that cannot be known offline; they are established only by the owner-approved
# observation in I2 and are deliberately not asserted by EXPECTED_S0.
UNKNOWN_UNTIL_I2 = (
    "the complete default firewall rule set and every rule option (the synthetic baseline is abridged)",
    "default radio channel and width values, and any country setting",
    "the default NTP server list (unmanaged while O3 is unresolved)",
    "dnsmasq, odhcpd and dhcp lan pool options",
    "default hostname, time zone and zone name",
    "Dropbear options beyond Port, PasswordAuth and RootPasswordAuth defaults",
    "hardware-specific options (path, macaddr, ula_prefix, cell_density)",
    "whether additional packages ship UCI sections in the installed image",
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


def synthetic_s0_baseline(platform_radios=None) -> tuple[BaselineSection, ...]:
    """Layer 2: the exact baseline the synthetic fixture is compared with.

    SYNTHETIC and abridged. It encodes the security-relevant options of the documented
    defaults; it is not an approved device baseline. The real baseline is observed and
    approved by the owner in I2 (P-S0-BASELINE).
    """
    radios = dict(platform_radios or {"radio0": "2g", "radio1": "5g", "radio2": "2g"})
    B = BaselineSection
    spec = [
        B("network", "interface", "loopback", options=(("device", "lo"), ("proto", "static"),
          ("ipaddr", "127.0.0.1"), ("netmask", "255.0.0.0"))),
        B("network", "globals", "globals", other=("packet_steering", "ula_prefix")),
        B("network", "device", None, match=(("name", "br-lan"),), options=(("type", "bridge"),),
          lists=(("ports", ("lan1", "lan2", "lan3")),), other=("macaddr",)),
        B("network", "interface", "lan", options=(("device", "br-lan"), ("proto", "static"),
          ("ipaddr", "192.168.1.1"), ("netmask", "255.255.255.0")), other=("ip6assign",)),
        B("network", "interface", "wan", options=(("device", "wan"), ("proto", "dhcp"))),
        B("network", "interface", "wan6", options=(("device", "wan"), ("proto", "dhcpv6"))),
        B("dhcp", "dnsmasq", None, other=("domainneeded", "localise_queries", "local", "domain")),
        B("dhcp", "dhcp", "lan", options=(("interface", "lan"),),
          other=("start", "limit", "leasetime")),
        B("dhcp", "dhcp", "wan", options=(("interface", "wan"), ("ignore", "1"))),
        B("dhcp", "odhcpd", "odhcpd", other=("maindhcp",)),
        B("dropbear", "dropbear", None, options=(("PasswordAuth", "on"),
          ("RootPasswordAuth", "on"), ("Port", "22"))),
        B("system", "system", None, other=("hostname", "timezone", "zonename")),
        B("system", "timeserver", "ntp", options=(("enabled", "1"), ("enable_server", "0")),
          other=("server",)),
    ]
    for radio, band in radios.items():
        spec.append(B("wireless", "wifi-device", radio, options=(("type", "mac80211"),
                      ("band", band), ("disabled", "1")),
                      other=("channel", "htmode", "country", "path", "cell_density")))
    for radio in radios:
        spec.append(B("wireless", "wifi-iface", f"default_{radio}", options=(
            ("device", radio), ("network", "lan"), ("mode", "ap"), ("encryption", "none")),
            other=("ssid",)))
    spec += [
        B("firewall", "defaults", None, options=(("input", "REJECT"), ("output", "ACCEPT"),
          ("forward", "REJECT")), other=("synflood_protect",)),
        B("firewall", "zone", None, match=(("name", "lan"),), options=(("input", "ACCEPT"),
          ("output", "ACCEPT"), ("forward", "ACCEPT")), lists=(("network", ("lan",)),)),
        B("firewall", "zone", None, match=(("name", "wan"),), options=(("input", "REJECT"),
          ("output", "ACCEPT"), ("forward", "REJECT"), ("masq", "1")),
          lists=(("network", ("wan", "wan6")),), other=("mtu_fix",)),
        B("firewall", "forwarding", None, match=(("src", "lan"), ("dest", "wan"))),
        B("firewall", "rule", None, match=(("name", "Allow-DHCP-Renew"),), options=(
            ("src", "wan"), ("proto", "udp"), ("dest_port", "68"), ("target", "ACCEPT"),
            ("family", "ipv4"))),
        B("firewall", "rule", None, match=(("name", "Allow-Ping"),), options=(
            ("src", "wan"), ("proto", "icmp"), ("icmp_type", "echo-request"),
            ("family", "ipv4"), ("target", "ACCEPT"))),
        B("firewall", "rule", None, match=(("name", "Allow-IGMP"),), options=(
            ("src", "wan"), ("proto", "igmp"), ("family", "ipv4"), ("target", "ACCEPT"))),
    ]
    return tuple(spec)


@dataclass(frozen=True)
class S0Result:
    """Result of an offline S0 comparison. Deviations name sections and option names,
    never values."""

    provenance: Provenance
    expected_property_deviations: tuple[tuple[str, str], ...]  # layer 1 (partial)
    exact_deviations: tuple[tuple[str, str], ...]              # layer 2 (exact, synthetic)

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

    Layer 1 checks the partial documented assertions (EXPECTED_S0). Layer 2 compares the
    export exactly with the synthetic baseline: missing and unexpected sections, missing or
    different security-relevant options and unexpected options are deviations. Unexpected
    content is reported, never normalized away (C6). OBSERVED input is refused in I1: real
    observations are collected and approved by the owner in I2; the first observation is
    never adopted as trusted automatically.
    """
    if provenance is Provenance.OBSERVED:
        raise StageError("observed baselines are collected and reviewed in I2; refused in I1")
    if provenance is not Provenance.SYNTHETIC_TEST:
        raise StageError("only synthetic fixtures can be checked offline")
    radios = dict(platform_radios or {"radio0": "2g", "radio1": "5g", "radio2": "2g"})
    dev = expected_property_deviations(sections, radios)
    exact = _exact_deviations(sections, synthetic_s0_baseline(radios))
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
    if lan is None or (lan.option("proto"), lan.option("device"), lan.option("ipaddr"),
                       lan.option("netmask")) != ("static", "br-lan", "192.168.1.1", "255.255.255.0"):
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
    if len(dropbear) != 1 or dropbear[0].name is not None or dropbear[0].type != "dropbear":
        dev.append(("E-DROPBEAR", "dropbear sections differ (expected exactly one anonymous)"))

    system_sig = sorted((s.type, s.name or "@") for s in pkg("system"))
    if system_sig != [("system", "@"), ("timeserver", "ntp")]:
        dev.append(("E-SYSTEM", "system sections differ (expected one anonymous system and "
                                "system.ntp only)"))

    wifi = pkg("wireless")
    devices = [s for s in wifi if s.type == "wifi-device"]
    if sorted(s.name or "" for s in devices) != sorted(radios):
        dev.append(("E-WIFI-RADIOS", "wifi-device set differs from the platform radios"))
    for s in devices:
        if s.name in radios and (s.option("disabled") != "1" or s.option("band") != radios[s.name]):
            dev.append(("E-WIFI-RADIOS", f"wireless.{s.name} not disabled or band differs"))
    ifaces = [s for s in wifi if s.type == "wifi-iface"]
    if sorted(s.name or "" for s in ifaces) != sorted(f"default_{r}" for r in radios):
        dev.append(("E-WIFI-IFACES", "wifi-iface set differs from the expected defaults"))
    for s in ifaces:
        if s.option("encryption") != "none" or s.option("device") != (s.name or "").removeprefix("default_"):
            dev.append(("E-WIFI-IFACES", "a default wifi-iface differs in encryption or radio"))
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
