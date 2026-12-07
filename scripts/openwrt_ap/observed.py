"""Observed device state: internal model, allowlisted presentation, eligibility (I2-R7).

Layers:
1. parse (``probes``): strict, value-free errors;
2. internal (``ObservedState``): holds values in memory; ``repr`` never shows them;
3. presentation (``present``): prints a value only when its section name, option name and
   value all pass an allowlist (known names; fixed enums or strict shapes). Anything else is
   shown as a fixed placeholder (``<unexpected-name>``, ``<value withheld>``) or as a
   count;
4. eligibility (``baseline_eligible``): whether an observation may be proposed as or bound
   to a baseline.

Credential-like and free-text values (keys, SSIDs, hostnames, NTP servers, command lines,
feed URLs and unknown packages) are never printed unless they equal a fixed expected value.
"""

from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass, field

from . import model as m
from . import stages as st

SAFE_ENUMS = {
    "proto": {"static", "dhcp", "dhcpv6", "none"},
    "type": {"bridge", "mac80211", "8021q"},
    "band": {"2g", "5g", "6g"},
    "input": {"ACCEPT", "REJECT", "DROP"}, "output": {"ACCEPT", "REJECT", "DROP"},
    "forward": {"ACCEPT", "REJECT", "DROP"}, "target": {"ACCEPT", "REJECT", "DROP"},
    "PasswordAuth": {"on", "off", "0", "1"}, "RootPasswordAuth": {"on", "off", "0", "1"},
    "mode": {"ap", "sta", "monitor", "mesh"},
    "encryption": {"none", "psk2", "psk2+ccmp", "psk-mixed", "sae", "sae-mixed", "owe"},
    "family": {"ipv4", "ipv6", "any"},
    "icmp_type": set(st.ICMPV6_INPUT_TYPES) | set(st.MLD_TYPES),
    "proto_fw": {"tcp", "udp", "icmp", "igmp", "esp", "all"},
    # dhcp lan service modes and RA flags (I2.8 P4)
    "dhcpv4": {"server", "relay", "hybrid", "disabled"},
    "dhcpv6": {"server", "relay", "hybrid", "disabled"},
    "ra": {"server", "relay", "hybrid", "disabled"},
    "ra_flags": {"managed-config", "other-config", "home-agent", "none"},
}
BOOL_OPTIONS = {"disabled", "enabled", "enable", "enable_server", "masq", "mtu_fix", "ignore",
                "vlan_filtering", "bridge_empty", "hidden", "isolate", "bridge_isolate",
                "wps_pushbutton", "ieee80211r", "synflood_protect", "syn_flood",
                "packet_steering", "maindhcp", "ra_slaac", "ttylogin", "urandom_seed",
                # dnsmasq switches (I2.8 P4)
                "domainneeded", "boguspriv", "filterwin2k", "localise_queries",
                "rebind_protection", "rebind_localhost", "expandhosts", "nonegcache",
                "authoritative", "readethers", "nonwildcard", "localservice", "filter_aaaa",
                "filter_a"}
NUMERIC_OPTIONS = {"Port", "dest_port", "vlan", "ip6assign", "start", "limit", "cachesize",
                   "ednspacket_max", "loglevel", "log_size"}
# Exact constant values of the reference S0 shape (I2.8 P4): printed and compared only when
# equal to one of these; anything else is withheld (and refuses a proposal).
CONSTANT_VALUES = {
    "local": {"/lan/"}, "domain": {"lan"},
    "leasefile": {"/tmp/dhcp.leases", "/tmp/odhcpd.leases"},
    "resolvfile": {"/tmp/resolv.conf.d/resolv.conf.auto"},
    "leasetrigger": {"/usr/sbin/odhcpd-update"}, "piodir": {"/tmp/odhcpd-piodir"},
    "hostsdir": {"/tmp/hosts"}, "src_ip": {"fe80::/10"},
}
# LED sections (system.led_*): preserved, never owned; values are board constants.
LED_VALUES = {
    "name": {"WAN-PORT-LINK", "LAN1-PORT-LINK", "LAN2-PORT-LINK", "LAN3-PORT-LINK", "WAN"},
    "sysfs": {"90000.mdio-1:01:green:wan", "90000.mdio-1:02:green:lan",
              "90000.mdio-1:03:green:lan", "90000.mdio-1:04:green:lan", "blue:network"},
    "trigger": {"netdev"},
    "mode": {"tx rx link_10 link_100 link_1000", "link tx rx"},
    "dev": {"wan", "lan1", "lan2", "lan3"},
}
_FW_LIMIT = re.compile(r"^\d{1,6}/(sec|second|min|minute|hour|day)$")
IPV4_OPTIONS = {"ipaddr", "netmask", "gateway", "dns"}
NAME_OPTIONS = {"device", "network", "ports", "interface", "name", "src", "dest",
                "DirectInterface", "Interface"}
_NAME_VALUE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,31}(:t)?$")
_HTMODE = re.compile(r"^(HT|VHT|HE|EHT)(20|40|80|160)$")
WITHHELD = "<value withheld>"
UNEXPECTED_NAME = "<unexpected-name>"
UNEXPECTED_OPTION = "<unexpected-option>"
UNEXPECTED_TYPE = "<unexpected-section-type>"
KNOWN_PACKAGES = ("dropbear", "firewall4", "ip-bridge", "dnsmasq", "odhcpd-ipv6only",
                  "uhttpd", "luci", "apk-mbedtls", "busybox", "kernel", "nftables",
                  "netifd", "procd", "ubus", "uci", "wpad-basic-mbedtls", "hostapd-common")
KNOWN_SYSCTL_FILES = ("10-default.conf", "11-br-netfilter.conf", "99-l2-ap.conf")
FEED_RE = re.compile(r"^https://downloads\.openwrt\.org/releases/[0-9.]+/(targets|packages)/"
                     r"[a-z0-9_/]+/[a-z0-9_]+/packages\.adb$")


@dataclass(frozen=True, repr=False)
class ObservedState:
    board: dict
    release: dict
    boot_id: str
    uptime: float
    config_names: tuple[str, ...]
    pending_changes: int
    exports: dict               # package -> tuple[ParsedSection]
    marker: tuple | None
    interfaces: tuple
    carrier: dict
    routes: dict
    wireless: dict
    services_enabled: dict
    service_list: dict
    listeners: tuple
    packages: tuple
    apk: dict
    sysctl: dict
    firewall: dict
    system_info: dict
    txn: int | None
    clock: int
    sysupgrade: tuple
    authorized_keys: int | None
    residue: dict
    packages_raw: bytes = field(default=b"")   # package list for the backup set only
    # I2.8 P5: /etc/sysupgrade.conf classification and the digest of the raw content (memory
    # only, never printed). Defaults fail closed for the backup S0 exception.
    sysupgrade_class: str = "unknown"
    sysupgrade_sha256: str = ""

    def __repr__(self) -> str:
        return "ObservedState(<values withheld>)"

    __str__ = __repr__

    def sections(self) -> tuple:
        out = []
        for p in sorted(self.exports):
            out.extend(self.exports[p])
        return tuple(out)


@dataclass(frozen=True, repr=False)
class Observation:
    state: ObservedState
    stable: bool
    changed: tuple[str, ...]      # fixed names of bracket items that differed
    elapsed_s: float

    def __repr__(self) -> str:
        return f"Observation(stable={self.stable}, changed={self.changed})"


# --------------------------------------------------------------------------- allowlists

def known_names(model: m.DesiredModel) -> tuple[set, set]:
    """Section names and option names the presentation may print."""
    sec, opt = set(), set()
    for b in st.reference_s0_baseline(dict(model.platform.radios)):
        if b.name:
            sec.add(b.name)
        opt.update(k for k, _ in b.options)
        opt.update(k for k, _ in b.match)
        opt.update(k for k, _ in b.lists)
        opt.update(b.other)
    for stage in st.STAGES[1:]:
        t = st.build_target(model, stage)
        for s in t.sections:
            sec.add(s.name.lstrip("@"))
            opt.update(k for k, _ in s.options)
            opt.update(s.absent_options)
        sec.update(n for _, n in t.absent)
    return sec, opt


def known_types(model: m.DesiredModel) -> set:
    """Section types the presentation and diagnostics may print: the reviewed S0 baseline
    types, the I1 target types of S1-S5 and the reviewed default-deletion types."""
    types = {b.type for b in st.reference_s0_baseline(dict(model.platform.radios))}
    for stage in st.STAGES[1:]:
        t = st.build_target(model, stage)
        types.update(s.type for s in t.sections)
        for d in t.default_deletions:
            types.update(d.types)
    return types


def safe_ident(name: str, allowed, placeholder: str) -> str:
    """An untrusted remote identifier is printed only if it is on an approved list."""
    return name if name in allowed else placeholder


def safe_value(option: str, value: str, model: m.DesiredModel, section_type: str,
               names: set | None = None) -> str:
    if option in ("key", "ssid", "server") or option.endswith("_key") or (
            "pass" in option.lower() and option not in SAFE_ENUMS):
        return WITHHELD
    if section_type == "led":
        return value if value in LED_VALUES.get(option, ()) else WITHHELD
    if option in CONSTANT_VALUES:
        return value if value in CONSTANT_VALUES[option] else WITHHELD
    if option == "limit" and section_type == "rule":
        return value if _FW_LIMIT.fullmatch(value) else WITHHELD
    if option == "dest" and section_type == "rule" and value == "*":
        return value
    if option == "ipaddr" and "/" in value:
        try:                                  # list ipaddr with CIDR (I2.8 P4)
            return value if ipaddress.IPv4Interface(value).with_prefixlen == value else WITHHELD
        except ValueError:
            return WITHHELD
    if option == "leasetime":
        return value if re.fullmatch(r"\d{1,6}[smhd]?", value) else WITHHELD
    if option == "hostname":
        return value if value in ("OpenWrt", model.hostname) else "<hostname: unexpected>"
    if option in ("zonename", "timezone"):
        return value if value in ("UTC", "GMT0", model.system.zonename,
                                  model.system.timezone) else WITHHELD
    if option in BOOL_OPTIONS:
        return value if value in ("0", "1") else WITHHELD
    if option in NUMERIC_OPTIONS:
        return value if re.fullmatch(r"\d{1,5}", value) else WITHHELD
    if option in IPV4_OPTIONS:
        try:
            ipaddress.IPv4Address(value)
            return value
        except ValueError:
            return WITHHELD
    if option == "channel":
        return value if re.fullmatch(r"\d{1,3}|auto", value) else WITHHELD
    if option == "htmode":
        return value if _HTMODE.fullmatch(value) else WITHHELD
    if option == "country":
        return value if re.fullmatch(r"[A-Z]{2}|00", value) else WITHHELD
    if option == "proto" and section_type in ("rule", "redirect"):
        return value if value in SAFE_ENUMS["proto_fw"] else WITHHELD
    if option in SAFE_ENUMS:
        return value if value in SAFE_ENUMS[option] else WITHHELD
    if option == "name" and section_type == "rule":
        return value if value in st.DOCUMENTED_DEFAULT_FW_RULES else WITHHELD
    if option in NAME_OPTIONS:
        names = set(names if names is not None else known_names(model)[0])
        names |= {"lo", "br-lan", "wan", "wan6", "lan", "lan1", "lan2", "lan3", "loopback",
                  model.bridge.name, "recovery"}
        base = value[:-2] if value.endswith(":t") else value
        base = base.split(".")[0] if base.startswith(model.bridge.name + ".") else base
        return value if _NAME_VALUE.fullmatch(value) and base in names else WITHHELD
    return WITHHELD


# --------------------------------------------------------------------------- presentation

def present_sections(sections, model: m.DesiredModel) -> list[str]:
    sec_names, opt_names = known_names(model)
    types = known_types(model)
    lines = []
    for s in sections:
        name = s.name if s.name is None or s.name in sec_names else UNEXPECTED_NAME
        stype = safe_ident(s.type, types, UNEXPECTED_TYPE)
        label = f"{s.package}.{name}" if name else f"{s.package} @{stype}"
        lines.append(f"  section {label} ({stype})")
        for k, v in s.options:
            if k not in opt_names:
                lines.append(f"    option {UNEXPECTED_OPTION} {WITHHELD}")
                continue
            lines.append(f"    option {k} {safe_value(k, v, model, s.type, sec_names)}")
        for k, vals in s.lists:
            if k not in opt_names:
                lines.append(f"    list {UNEXPECTED_OPTION} ({len(vals)} items) {WITHHELD}")
                continue
            shown = [safe_value(k, v, model, s.type, sec_names) for v in vals]
            lines.append(f"    list {k} [" + ", ".join(shown) + "]")
    return lines


def present(obs: Observation, model: m.DesiredModel) -> list[str]:
    s = obs.state
    p = model.platform
    out = ["# observed state (read-only; stable observed snapshot, not atomic)",
           f"# consistency: {'STABLE' if obs.stable else 'INCONSISTENT'}"
           + ("" if obs.stable else " (changed: " + ", ".join(obs.changed) + ")"),
           f"# observation time: {obs.elapsed_s:.1f} s"]
    out.append("[identity]")
    out.append(f"  board_name: {s.board['board_name'] if s.board['board_name'] == p.board else '<differs from the approved platform>'}")
    out.append(f"  release: {s.board['version'] if s.board['version'] == p.openwrt_version else '<differs>'} "
               f"{s.board['revision'] if s.board['revision'] == p.openwrt_revision else '<differs>'} "
               f"{s.board['target'] if s.board['target'] == p.target else '<differs>'}")
    rel_ok = (s.release["DISTRIB_RELEASE"], s.release["DISTRIB_REVISION"],
              s.release["DISTRIB_TARGET"]) == (p.openwrt_version, p.openwrt_revision, p.target)
    out.append(f"  /etc/openwrt_release agrees with the approved platform: {'yes' if rel_ok else 'NO'}")
    out.append(f"  uptime: {int(s.uptime)} s; device clock (UTC epoch): {s.clock}")
    out.append("[state]")
    out.append(f"  pending uci changes: {s.pending_changes}")
    out.append(f"  /etc/ap-txn: {'absent' if s.txn is None else f'present ({s.txn} entries)'}")
    out.append(f"  stage marker (ap_provision): {'absent' if s.marker is None else 'PRESENT'}")
    out.append("  enrollment/backup residue: " + ", ".join(
        f"{k.rsplit('/', 1)[1]}={'PRESENT' if v else 'absent'}" for k, v in sorted(s.residue.items())))
    out.append(f"  authorized_keys lines: {'absent' if s.authorized_keys is None else s.authorized_keys}")
    known = [n for n in s.config_names if n in model.ownership.uci_packages
             or n in ("network", "dhcp", "firewall", "system", "dropbear", "wireless", "luci",
                      "ucitrack", "uhttpd", "rpcd", "ubootenv", "ap_provision")]
    out.append(f"  /etc/config: {', '.join(known)}"
               + (f" (+{len(s.config_names) - len(known)} other)" if len(known) != len(s.config_names) else ""))
    out.append("[configuration]")
    out.extend(present_sections(s.sections(), model))
    if s.marker:
        out.append("  ap_provision marker: present (values withheld)")
    out.append("[runtime]")
    for it in s.interfaces:
        name = it["interface"] if it["interface"] in known_names(model)[0] | {"loopback", "lan", "wan", "wan6"} \
            else UNEXPECTED_NAME
        proto = it["proto"] if it["proto"] in SAFE_ENUMS["proto"] else WITHHELD
        out.append(f"  interface {name}: up={'yes' if it['up'] else 'no'} proto={proto} "
                   f"ipv4={','.join(it['ipv4']) or '-'}")
    out.append("  carrier: " + ", ".join(f"{k}={'-' if v is None else int(v)}" for k, v in sorted(s.carrier.items())))
    r = s.routes
    out.append(f"  routes: ipv4={r['ipv4_routes']} (default {r['ipv4_default']}), "
               f"ipv6={r['ipv6_routes']} (default {r['ipv6_default']})")
    for radio, w in sorted(s.wireless.items()):
        out.append(f"  {radio}: up={'yes' if w['up'] else 'no'} disabled={'yes' if w['disabled'] else 'no'} "
                   f"interfaces={w['interfaces']}")
    vaps = sum(w["interfaces"] for w in s.wireless.values())
    out.append(f"  active VAPs (wireless interfaces): {vaps} (a radio that is up without "
               "wireless interfaces does not broadcast)")
    out.append("  services enabled: " + ", ".join(
        f"{k}={'-' if v is None else int(v)}" for k, v in sorted(s.services_enabled.items())))
    known_svc = {k: v for k, v in s.service_list.items() if k in probes_services()}
    out.append("  services running: " + ", ".join(f"{k}={v}" for k, v in sorted(known_svc.items()))
               + (f" (+{len(s.service_list) - len(known_svc)} other)" if len(known_svc) != len(s.service_list) else ""))
    out.append("  tcp listeners (port): " + ", ".join(f"{f}/{port}" for f, port in s.listeners))
    names = {n for n, _ in s.packages}
    out.append(f"  packages installed: {len(s.packages)}; "
               + ", ".join(f"{n}={'yes' if n in names else 'no'}"
                           for n in sorted(set(model.packages.validation) | {"dropbear", "firewall4"})))
    feeds_ok = sum(1 for f in s.apk["feeds"] if FEED_RE.fullmatch(f))
    out.append(f"  apk: {s.apk['version']}; signing keys: {len(s.apk['keys'])}; feeds: "
               f"{len(s.apk['feeds'])} ({feeds_ok} official-shaped)")
    sc = s.sysctl
    out.append(f"  forwarding: ipv4={int(sc['ipv4_forward'])} ipv6.all={int(sc['ipv6_forward_all'])} "
               f"ipv6.default={int(sc['ipv6_forward_default'])}; sysctl.d: "
               + ", ".join(f for f in sc["sysctl_d"] if f in KNOWN_SYSCTL_FILES)
               + (f" (+{sum(1 for f in sc['sysctl_d'] if f not in KNOWN_SYSCTL_FILES)} other)"
                  if any(f not in KNOWN_SYSCTL_FILES for f in sc["sysctl_d"]) else ""))
    fw = s.firewall
    out.append(f"  nftables: tables {len(fw['tables'])} "
               f"({', '.join(f'{a} {b}' for a, b in fw['tables'] if b == 'fw4')}), "
               f"chains {fw['chains']}, rules {fw['rules']}")
    inc = [x for x in s.sysupgrade if x in model.sysupgrade_include]
    out.append(f"  /etc/sysupgrade.conf entries: {len(s.sysupgrade)} ({len(inc)} desired)")
    return out


def probes_services() -> tuple[str, ...]:
    return ("dnsmasq", "odhcpd", "uhttpd", "dropbear", "firewall", "sysntpd", "network",
            "log", "rpcd", "ubus", "wpad", "hostapd", "urandom_seed", "urngd")


# --------------------------------------------------------------------------- eligibility

def baseline_eligible(obs: Observation, model: m.DesiredModel) -> tuple[str, ...]:
    """Reasons why the observation cannot be proposed as or bound to an S0 baseline."""
    s = obs.state
    p = model.platform
    reasons = []
    if not obs.stable:
        reasons.append("observation inconsistent between start and end")
    if s.pending_changes:
        reasons.append("pending uci changes present (clean state required)")
    if s.txn is not None:
        reasons.append("transaction directory /etc/ap-txn present")
    if s.marker is not None:
        reasons.append("stage marker present (not an S0 device)")
    if any(s.residue.values()):
        reasons.append("enrollment or backup residue present")
    if (s.board["board_name"], s.board["version"], s.board["revision"], s.board["target"]) != \
            (p.board, p.openwrt_version, p.openwrt_revision, p.target):
        reasons.append("board or release differs from the approved platform")
    if (s.release["DISTRIB_RELEASE"], s.release["DISTRIB_REVISION"],
            s.release["DISTRIB_TARGET"]) != (p.openwrt_version, p.openwrt_revision, p.target):
        reasons.append("/etc/openwrt_release differs from the approved platform")
    return tuple(reasons)


def clean_state_reasons(obs: Observation) -> tuple[str, ...]:
    """Conditions blocking operations that require clean state (backup, bind, plan).
    Non-empty pending changes block even when identical at both observation boundaries."""
    s = obs.state
    r = []
    if not obs.stable:
        r.append("observation inconsistent")
    if s.pending_changes:
        r.append("pending uci changes present")
    if s.txn is not None:
        r.append("transaction directory present")
    if any(s.residue.values()):
        r.append("remote residue present")
    return tuple(r)
