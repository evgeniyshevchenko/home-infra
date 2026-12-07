"""Strict TOML configuration model for the OpenWrt AP provisioning tool (offline, I1).

Two validation layers, kept separate:

1. ``build_model`` (generic): schema, exact types, unknown keys, identifiers, forbidden
   secret material and internal consistency (VLANs, ports, radios, addressing, security).
2. ``check_architecture`` (site-specific): the configuration must equal the approved
   architecture of the site and device (AD-16, AD-18/23, AD-25, AD-27 to AD-30, D2, D4,
   R16). Syntactically valid but unapproved values are rejected.

``load_model`` runs both. Errors carry a key path and a fixed reason, never a value.
The resulting model is deeply immutable (frozen dataclasses, tuples and FrozenMap).
"""

from __future__ import annotations

import functools
import hashlib
import ipaddress
import json
import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, fields, is_dataclass
from enum import Enum
from pathlib import Path
from types import MappingProxyType

from . import __version__

SCHEMA_VERSION = 1
TOOL_VERSION = __version__

SITE_RE = re.compile(r"^[a-z]+_[0-9]{2}$")
DEVICE_RE = re.compile(r"^[a-z0-9]+_[0-9]{2}$")
NAME_RE = re.compile(r"^[a-z][a-z0-9_]{0,31}$")
SECRET_REF_RE = re.compile(r"^zeon-[a-z]{1,16}$")
HOSTNAME_RE = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")
SERVICE_RE = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")
PACKAGE_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9.+-]{0,63}$")
SYSCTL_RE = re.compile(r"^[a-z0-9_]+(\.[a-z0-9_]+)+$")
ETC_PATH_RE = re.compile(r"^/etc/[A-Za-z0-9._/-]{1,120}$")
MAC_RE = re.compile(r"(?i)\b[0-9a-f]{2}([:-])[0-9a-f]{2}(\1[0-9a-f]{2}){4}\b")
FORBIDDEN_KEYS = frozenset({"key", "psk", "password", "passphrase", "secret", "private_key",
                            "wpa_psk", "sae_password"})

TRUNK = "trunk"
DISABLED = "disabled"
PORT_ROLES = (TRUNK, DISABLED)

SUPPORTED_UCI_PACKAGES = ("system", "dropbear", "network", "dhcp", "firewall", "wireless",
                          "ap_provision")
MARKER_FILE = "/etc/config/ap_provision"
SYSUPGRADE_FILE = "/etc/sysupgrade.conf"

CHANNELS_2G = tuple(range(1, 14))
NON_DFS_5G = (36, 40, 44, 48)
HTMODES_2G = ("HT20", "HE20")
HTMODES_5G = ("HT20", "HT40", "VHT20", "VHT40", "VHT80", "HE20", "HE40", "HE80")
FIREWALL_TARGETS = ("ACCEPT", "REJECT", "DROP")
CHARSETS = ("printable-ascii",)


class ConfigError(ValueError):
    """Configuration rejected. ``path`` and ``reason`` never contain configuration values."""

    def __init__(self, path: str, reason: str) -> None:
        self.path = path
        self.reason = reason
        super().__init__(f"{path}: {reason}")


# --------------------------------------------------------------------------- immutability

class FrozenMap(Mapping):
    """Read-only mapping with canonical (key-sorted) iteration order.

    TOML tables are semantically unordered, so iteration is always by sorted key: equal
    mappings iterate identically regardless of input order (I1-R5). The backing store is a
    ``MappingProxyType`` over a private dict, so even the internal attribute refuses item
    assignment. FrozenMap is deliberately unhashable (I1-R6): no use requires hashing, and an
    unhashable type cannot violate the hash/equality contract.
    """

    __slots__ = ("_data",)
    __hash__ = None  # type: ignore[assignment]

    def __init__(self, items=()) -> None:
        data = dict(items)
        object.__setattr__(self, "_data", MappingProxyType(dict(sorted(data.items()))))

    def __setattr__(self, name, value):  # noqa: D401
        raise AttributeError("FrozenMap is immutable")

    def __delattr__(self, name):
        raise AttributeError("FrozenMap is immutable")

    def __getitem__(self, key):
        return self._data[key]

    def __iter__(self):
        return iter(self._data)

    def __len__(self) -> int:
        return len(self._data)

    def __eq__(self, other) -> bool:
        if isinstance(other, Mapping):
            return dict(self.items()) == dict(other.items())
        return NotImplemented

    def __repr__(self) -> str:
        return f"FrozenMap({dict(self._data)!r})"

    def __reduce__(self):
        return (FrozenMap, (tuple(self._data.items()),))

    def __copy__(self):
        return self

    def __deepcopy__(self, memo):
        return self


def freeze(value):
    """Recursively convert dicts to FrozenMap and lists to tuples."""
    if isinstance(value, Mapping):
        return FrozenMap((k, freeze(v)) for k, v in value.items())
    if isinstance(value, (list, tuple)):
        return tuple(freeze(v) for v in value)
    return value


# --------------------------------------------------------------------------- model types

class Verification(Enum):
    NOT_VERIFIED = "not verified"


@dataclass(frozen=True)
class Platform:
    openwrt_version: str
    openwrt_revision: str
    target: str
    board: str
    physical_ports: tuple[str, ...]
    radios: FrozenMap  # radio name -> band ("2g"/"5g")

    __hash__ = None  # contains an unhashable FrozenMap (I1-R6)


@dataclass(frozen=True)
class Ntp:
    client: bool
    server: bool
    servers_decision: str  # "unresolved" | "approved"
    servers: tuple[str, ...]


@dataclass(frozen=True)
class System:
    zonename: str
    timezone: str
    ntp: Ntp


@dataclass(frozen=True)
class Management:
    vlan: int
    network: ipaddress.IPv4Network
    gateway: ipaddress.IPv4Address
    dns: tuple[ipaddress.IPv4Address, ...]
    addresses: FrozenMap  # device -> IPv4Address

    __hash__ = None  # contains an unhashable FrozenMap (I1-R6)


@dataclass(frozen=True)
class Bridge:
    name: str
    vlans: tuple[int, ...]


@dataclass(frozen=True)
class WifiNetwork:
    name: str
    ssid: str
    interface: str
    secret_ref: str
    isolate: bool
    bridge_isolate: bool


@dataclass(frozen=True)
class Vap:
    section: str
    radio_role: str
    wifi: str


@dataclass(frozen=True)
class CredentialPolicy:
    ref: str
    length: int
    charset: str
    random_required: bool


@dataclass(frozen=True)
class Security:
    encryption: str
    wps: bool
    wpa3: bool
    ieee80211r: bool
    hidden: bool
    dfs_allowed: bool
    max_width_mhz: int
    country: str


@dataclass(frozen=True)
class Ssh:
    port: int
    interface: str
    password_auth: bool
    root_password_auth: bool


@dataclass(frozen=True)
class Firewall:
    input: str
    output: str
    forward: str
    management_tcp_ports: tuple[int, ...]
    management_icmpv4_echo: bool


@dataclass(frozen=True)
class Services:
    disabled: tuple[str, ...]
    enabled: tuple[str, ...]


@dataclass(frozen=True)
class Sysctl:
    path: str
    values: FrozenMap  # key -> int

    __hash__ = None  # contains an unhashable FrozenMap (I1-R6)


@dataclass(frozen=True)
class Ownership:
    uci_packages: tuple[str, ...]
    files: tuple[str, ...]
    services: tuple[str, ...]


@dataclass(frozen=True)
class Packages:
    required_runtime: tuple[str, ...]
    validation: tuple[str, ...]


@dataclass(frozen=True)
class Radio:
    role: str
    radio: str
    band: str
    channel: int
    htmode: str
    enabled: bool


@dataclass(frozen=True)
class Provisioning:
    recovery_port: str
    recovery_address: ipaddress.IPv4Address
    recovery_prefix: int


@dataclass(frozen=True)
class DesiredModel:
    """Final intended state of one device (site profile merged with the device file)."""

    site: str
    device: str
    hostname: str
    platform: Platform
    system: System
    management: Management
    bridge: Bridge
    vlan_interfaces: FrozenMap  # interface name -> VLAN ID
    wifi: FrozenMap  # network name -> WifiNetwork
    vaps: tuple[Vap, ...]  # sorted by section name
    credentials: FrozenMap  # secret_ref -> CredentialPolicy
    security: Security
    ssh: Ssh
    firewall: Firewall
    services: Services
    sysctl: Sysctl
    ownership: Ownership
    packages: Packages
    sysupgrade_include: tuple[str, ...]
    ports: FrozenMap  # physical port -> role
    radios: tuple[Radio, ...]  # sorted by UCI radio name
    provisioning: Provisioning

    __hash__ = None  # contains unhashable FrozenMaps (I1-R6)

    @property
    def management_address(self) -> ipaddress.IPv4Address:
        return self.management.addresses[self.device]

    def unresolved_decisions(self) -> tuple[tuple[str, str], ...]:
        """Owner decisions that keep the configuration from being deployable."""
        out = []
        if self.system.ntp.servers_decision == "unresolved":
            out.append(("O3", "NTP server selection unresolved: system.ntp server list is not "
                              "managed and is not rendered; existing servers are left unchanged"))
        return tuple(out)

    def trunk_ports(self) -> tuple[str, ...]:
        return tuple(p for p in self.platform.physical_ports if self.ports[p] == TRUNK)

    def disabled_ports(self) -> tuple[str, ...]:
        return tuple(p for p in self.platform.physical_ports if self.ports[p] == DISABLED)

    def vlan_of(self, interface: str) -> int:
        return self.vlan_interfaces[interface]


# --------------------------------------------------------------------------- raw helpers

# Field names that may appear in error paths. Any other key (an unknown or user-chosen
# name, which could itself be sensitive) is shown as "<key>".
SCHEMA_KEYS = frozenset({
    "schema", "site", "platform", "system", "management", "bridge", "vlan_interfaces", "wifi",
    "vaps", "credentials", "security", "ssh", "firewall", "services", "sysctl", "ownership",
    "packages", "sysupgrade", "device", "hostname", "ports", "radios", "provisioning",
    "openwrt_version", "openwrt_revision", "target", "board", "physical_ports", "zonename",
    "timezone", "ntp", "client", "server", "servers_decision", "servers", "vlan", "network",
    "gateway", "dns", "addresses", "name", "vlans", "ssid", "interface", "secret_ref", "isolate",
    "bridge_isolate", "radio_role", "length", "charset", "random_required", "encryption", "wps",
    "wpa3", "ieee80211r", "hidden", "dfs_allowed", "max_width_mhz", "country", "port",
    "password_auth", "root_password_auth", "input", "output", "forward", "management_tcp_ports",
    "management_icmpv4_echo", "disabled", "enabled", "path", "values", "uci_packages", "files",
    "required_runtime", "validation", "include", "radio", "channel", "htmode", "recovery_port",
    "recovery_address", "recovery_prefix",
})


@functools.lru_cache(maxsize=1)
def _approved_names() -> frozenset:
    names: set[str] = set()

    def walk(value) -> None:
        if isinstance(value, Mapping):
            for k, v in value.items():
                names.add(k)
                walk(v)

    walk(APPROVED_SITES)
    return frozenset(names)


def _safe_key(key: object) -> str:
    if isinstance(key, str) and (key in SCHEMA_KEYS or key in FORBIDDEN_KEYS
                                 or key in _approved_names()):
        return key
    return "<key>"


def _join(path: str, key: object) -> str:
    k = _safe_key(key)
    return f"{path}.{k}" if path else k


def _table(raw: object, path: str, required: tuple[str, ...], optional: tuple[str, ...] = ()) -> dict:
    if not isinstance(raw, dict):
        raise ConfigError(path or "<root>", "must be a table")
    allowed = set(required) | set(optional)
    for key in raw:
        if key not in allowed:
            raise ConfigError(_join(path, key), "unknown key")
    for key in required:
        if key not in raw:
            raise ConfigError(_join(path, key), "missing required key")
    return raw


def _str(raw: object, path: str, regex: re.Pattern | None = None, choices: tuple | None = None) -> str:
    if type(raw) is not str:
        raise ConfigError(path, "must be a string")
    if choices is not None and raw not in choices:
        raise ConfigError(path, "unsupported value")
    if regex is not None and not regex.fullmatch(raw):
        raise ConfigError(path, "invalid format")
    return raw


def _int(raw: object, path: str, lo: int, hi: int) -> int:
    if type(raw) is not int:
        raise ConfigError(path, "must be an integer")
    if not lo <= raw <= hi:
        raise ConfigError(path, "out of range")
    return raw


def _bool(raw: object, path: str) -> bool:
    if type(raw) is not bool:
        raise ConfigError(path, "must be a boolean")
    return raw


def _list(raw: object, path: str, item, unique: bool = True, allow_empty: bool = False) -> tuple:
    if type(raw) is not list:
        raise ConfigError(path, "must be an array")
    if not raw and not allow_empty:
        raise ConfigError(path, "must not be empty")
    out = tuple(item(v, f"{path}[{i}]") for i, v in enumerate(raw))
    if unique and len(set(out)) != len(out):
        raise ConfigError(path, "duplicate entries")
    return out


def _ipv4(raw: object, path: str) -> ipaddress.IPv4Address:
    text = _str(raw, path)
    try:
        return ipaddress.IPv4Address(text)
    except ValueError:
        raise ConfigError(path, "invalid IPv4 address") from None


def _scan_forbidden(raw: object, path: str) -> None:
    """Fail closed on secret material or device identifiers anywhere in a raw TOML tree."""
    if isinstance(raw, dict):
        for key, value in raw.items():
            sub = _join(path, key)
            if isinstance(key, str) and key.lower() in FORBIDDEN_KEYS:
                raise ConfigError(sub, "secret material is not allowed in configuration")
            _scan_forbidden(value, sub)
    elif isinstance(raw, list):
        for i, value in enumerate(raw):
            _scan_forbidden(value, f"{path}[{i}]")
    elif isinstance(raw, str):
        if any(ord(ch) < 0x20 or ord(ch) > 0x7E for ch in raw):
            raise ConfigError(path, "control or non-ASCII characters are not allowed")
        if "-----BEGIN" in raw or "PRIVATE KEY" in raw:
            raise ConfigError(path, "key material is not allowed in configuration")
        if MAC_RE.search(raw):
            raise ConfigError(path, "hardware identifiers (MAC addresses) are not allowed")
        if (len(raw) >= 20 and not any(ch.isspace() for ch in raw)
                and any(ch.islower() for ch in raw) and any(ch.isupper() for ch in raw)
                and any(ch.isdigit() for ch in raw)):
            raise ConfigError(path, "suspected secret material is not allowed")


# --------------------------------------------------------------------------- loading

def read_toml(path: Path) -> dict:
    """Read a TOML file. Raises ConfigError without echoing content or OS error text."""
    try:
        data = path.read_bytes()
    except OSError:
        raise ConfigError(str(path.name), "cannot read file") from None
    try:
        return tomllib.loads(data.decode("utf-8"))
    except UnicodeDecodeError:
        raise ConfigError(str(path.name), "file is not valid UTF-8") from None
    except tomllib.TOMLDecodeError as exc:
        match = re.search(r"line (\d+)", str(exc))
        where = f" (line {match.group(1)})" if match else ""
        raise ConfigError(str(path.name), f"TOML syntax error{where}") from None


def load_model(site_path: Path, device_path: Path, site: str, device: str) -> DesiredModel:
    model = build_model(read_toml(site_path), read_toml(device_path), site, device)
    check_architecture(model)
    return model


def build_model(site_raw: dict, device_raw: dict, site: str, device: str) -> DesiredModel:
    """Generic validation. Does not check the site-specific approved architecture."""
    if not isinstance(site, str) or not SITE_RE.fullmatch(site):
        raise ConfigError("site", "invalid site identifier")
    if not isinstance(device, str) or not DEVICE_RE.fullmatch(device):
        raise ConfigError("device", "invalid device identifier")
    _scan_forbidden(site_raw, "site_profile")
    _scan_forbidden(device_raw, "device")

    s = _table(site_raw, "site_profile", (
        "schema", "site", "platform", "system", "management", "bridge", "vlan_interfaces",
        "wifi", "vaps", "credentials", "security", "ssh", "firewall", "services", "sysctl",
        "ownership", "packages", "sysupgrade"))
    d = _table(device_raw, "device", (
        "schema", "site", "device", "hostname", "ports", "radios", "provisioning"))

    if _int(s["schema"], "site_profile.schema", 0, 10**6) != SCHEMA_VERSION:
        raise ConfigError("site_profile.schema", "unsupported schema version")
    if _int(d["schema"], "device.schema", 0, 10**6) != SCHEMA_VERSION:
        raise ConfigError("device.schema", "unsupported schema version")
    if _str(s["site"], "site_profile.site", SITE_RE) != site:
        raise ConfigError("site_profile.site", "does not match the requested site")
    if _str(d["site"], "device.site", SITE_RE) != site:
        raise ConfigError("device.site", "does not match the requested site")
    if _str(d["device"], "device.device", DEVICE_RE) != device:
        raise ConfigError("device.device", "does not match the requested device")
    hostname = _str(d["hostname"], "device.hostname", HOSTNAME_RE)

    platform = _platform(s["platform"])
    system = _system(s["system"])
    bridge, vlan_interfaces = _bridge(s["bridge"], s["vlan_interfaces"])
    management = _management(s["management"], vlan_interfaces)
    if device not in management.addresses:
        raise ConfigError("site_profile.management.addresses", "no address for the device")
    credentials = _credentials(s["credentials"])
    wifi = _wifi(s["wifi"], vlan_interfaces, credentials)
    vaps = _vaps(s["vaps"], wifi)
    security = _security(s["security"])
    ssh = _ssh(s["ssh"], vlan_interfaces)
    firewall = _firewall(s["firewall"])
    services = _services(s["services"])
    sysctl = _sysctl(s["sysctl"])
    ownership = _ownership(s["ownership"], services, sysctl)
    packages = _packages(s["packages"])
    sysupgrade = _table(s["sysupgrade"], "site_profile.sysupgrade", ("include",))
    sysupgrade_include = _list(sysupgrade["include"], "site_profile.sysupgrade.include",
                               lambda v, p: _str(v, p, ETC_PATH_RE))
    if sysctl.path not in sysupgrade_include:
        raise ConfigError("site_profile.sysupgrade.include", "must include the sysctl file")

    ports = _ports(d["ports"], platform)
    radios = _radios(d["radios"], platform, vaps, security)
    provisioning = _provisioning(d["provisioning"], platform, ports, management)

    return DesiredModel(
        site=site, device=device, hostname=hostname, platform=platform, system=system,
        management=management, bridge=bridge, vlan_interfaces=vlan_interfaces, wifi=wifi,
        vaps=vaps, credentials=credentials, security=security, ssh=ssh, firewall=firewall,
        services=services, sysctl=sysctl, ownership=ownership, packages=packages,
        sysupgrade_include=sysupgrade_include, ports=ports, radios=radios,
        provisioning=provisioning)


def _platform(raw: object) -> Platform:
    p = "site_profile.platform"
    t = _table(raw, p, ("openwrt_version", "openwrt_revision", "target", "board",
                        "physical_ports", "radios"))
    ports = _list(t["physical_ports"], f"{p}.physical_ports", lambda v, q: _str(v, q, NAME_RE))
    radios_raw = t["radios"]
    if not isinstance(radios_raw, dict) or not radios_raw:
        raise ConfigError(f"{p}.radios", "must be a non-empty table")
    radios = FrozenMap(
        (_str(k, _join(f"{p}.radios", k), re.compile(r"^radio[0-9]$")),
         _str(v, _join(f"{p}.radios", k), choices=("2g", "5g")))
        for k, v in radios_raw.items())
    return Platform(
        openwrt_version=_str(t["openwrt_version"], f"{p}.openwrt_version",
                             re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+$")),
        openwrt_revision=_str(t["openwrt_revision"], f"{p}.openwrt_revision",
                              re.compile(r"^r[0-9]+-[0-9a-f]{10}$")),
        target=_str(t["target"], f"{p}.target", re.compile(r"^[a-z0-9_]+/[a-z0-9_]+$")),
        board=_str(t["board"], f"{p}.board", re.compile(r"^[a-z0-9_-]+,[a-z0-9_-]+$")),
        physical_ports=ports, radios=radios)


def _system(raw: object) -> System:
    p = "site_profile.system"
    t = _table(raw, p, ("zonename", "timezone", "ntp"))
    n = _table(t["ntp"], f"{p}.ntp", ("client", "server", "servers_decision"), ("servers",))
    decision = _str(n["servers_decision"], f"{p}.ntp.servers_decision",
                    choices=("unresolved", "approved"))
    servers: tuple[str, ...] = ()
    if decision == "unresolved":
        if "servers" in n:
            raise ConfigError(f"{p}.ntp.servers", "must be absent while the decision is unresolved")
    else:
        if "servers" not in n:
            raise ConfigError(f"{p}.ntp.servers", "required when the decision is approved")
        servers = _list(n["servers"], f"{p}.ntp.servers",
                        lambda v, q: _str(v, q, re.compile(r"^[a-z0-9]([a-z0-9.-]{0,251}[a-z0-9])?$")))
    return System(
        zonename=_str(t["zonename"], f"{p}.zonename", re.compile(r"^[A-Za-z_]+/[A-Za-z_]+$")),
        timezone=_str(t["timezone"], f"{p}.timezone", re.compile(r"^[A-Za-z0-9,./+-]{3,64}$")),
        ntp=Ntp(client=_bool(n["client"], f"{p}.ntp.client"),
                server=_bool(n["server"], f"{p}.ntp.server"),
                servers_decision=decision, servers=servers))


def _bridge(raw: object, raw_ifaces: object) -> tuple[Bridge, FrozenMap]:
    p = "site_profile.bridge"
    t = _table(raw, p, ("name", "vlans"))
    vlans = _list(t["vlans"], f"{p}.vlans", lambda v, q: _vlan(v, q))
    if list(vlans) != sorted(vlans):
        raise ConfigError(f"{p}.vlans", "must be sorted ascending")
    if not isinstance(raw_ifaces, dict) or not raw_ifaces:
        raise ConfigError("site_profile.vlan_interfaces", "must be a non-empty table")
    ifaces = FrozenMap(
        (_str(k, _join("site_profile.vlan_interfaces", k), NAME_RE),
         _vlan(v, _join("site_profile.vlan_interfaces", k)))
        for k, v in raw_ifaces.items())
    if len(set(ifaces.values())) != len(ifaces):
        raise ConfigError("site_profile.vlan_interfaces", "duplicate VLAN IDs")
    if sorted(ifaces.values()) != list(vlans):
        raise ConfigError("site_profile.vlan_interfaces", "must map exactly the bridge VLANs")
    name = _str(t["name"], f"{p}.name", re.compile(r"^br-[a-z0-9]{1,10}$"))
    return Bridge(name=name, vlans=vlans), ifaces


def _vlan(raw: object, path: str) -> int:
    vid = _int(raw, path, 1, 4094)
    if vid == 1:
        raise ConfigError(path, "VLAN 1 is not allowed")
    return vid


def _management(raw: object, ifaces: FrozenMap) -> Management:
    p = "site_profile.management"
    t = _table(raw, p, ("vlan", "network", "gateway", "dns", "addresses"))
    vlan = _vlan(t["vlan"], f"{p}.vlan")
    if vlan not in ifaces.values():
        raise ConfigError(f"{p}.vlan", "not a bridge VLAN")
    try:
        network = ipaddress.IPv4Network(_str(t["network"], f"{p}.network"), strict=True)
    except ValueError:
        raise ConfigError(f"{p}.network", "invalid IPv4 network") from None
    if network.prefixlen > 30:
        raise ConfigError(f"{p}.network", "prefix too small for host addresses")
    gateway = _ipv4(t["gateway"], f"{p}.gateway")
    dns = _list(t["dns"], f"{p}.dns", _ipv4)

    def host(addr: ipaddress.IPv4Address, path: str) -> None:
        if addr not in network or addr in (network.network_address, network.broadcast_address):
            raise ConfigError(path, "must be a host address inside the management network")

    host(gateway, f"{p}.gateway")
    for i, a in enumerate(dns):
        host(a, f"{p}.dns[{i}]")
    raw_addr = t["addresses"]
    if not isinstance(raw_addr, dict) or not raw_addr:
        raise ConfigError(f"{p}.addresses", "must be a non-empty table")
    addresses = {}
    for k, v in raw_addr.items():
        path = _join(f"{p}.addresses", k)
        name = _str(k, path, re.compile(r"^[a-z0-9_]{1,32}$"))
        addr = _ipv4(v, path)
        host(addr, path)
        addresses[name] = addr
    if len(set(addresses.values())) != len(addresses):
        raise ConfigError(f"{p}.addresses", "duplicate addresses")
    if gateway not in addresses.values():
        raise ConfigError(f"{p}.gateway", "must be a reserved infrastructure address")
    return Management(vlan=vlan, network=network, gateway=gateway, dns=dns,
                      addresses=FrozenMap(addresses))


def _credentials(raw: object) -> FrozenMap:
    p = "site_profile.credentials"
    if not isinstance(raw, dict) or not raw:
        raise ConfigError(p, "must be a non-empty table")
    out = {}
    for ref, body in raw.items():
        path = _join(p, ref)
        _str(ref, path, SECRET_REF_RE)
        t = _table(body, path, ("length", "charset", "random_required"))
        out[ref] = CredentialPolicy(
            ref=ref, length=_int(t["length"], f"{path}.length", 8, 63),
            charset=_str(t["charset"], f"{path}.charset", choices=CHARSETS),
            random_required=_bool(t["random_required"], f"{path}.random_required"))
    return FrozenMap(out)


def _wifi(raw: object, ifaces: FrozenMap, credentials: FrozenMap) -> FrozenMap:
    p = "site_profile.wifi"
    if not isinstance(raw, dict) or not raw:
        raise ConfigError(p, "must be a non-empty table")
    out = {}
    for name, body in raw.items():
        path = _join(p, name)
        _str(name, path, NAME_RE)
        t = _table(body, path, ("ssid", "interface", "secret_ref", "isolate", "bridge_isolate"))
        iface = _str(t["interface"], f"{path}.interface", NAME_RE)
        if iface not in ifaces:
            raise ConfigError(f"{path}.interface", "not a VLAN interface")
        ref = _str(t["secret_ref"], f"{path}.secret_ref", SECRET_REF_RE)
        if ref not in credentials:
            raise ConfigError(f"{path}.secret_ref", "no credential policy for this reference")
        out[name] = WifiNetwork(
            name=name, ssid=_str(t["ssid"], f"{path}.ssid", re.compile(r"^[ -~]{1,32}$")),
            interface=iface, secret_ref=ref,
            isolate=_bool(t["isolate"], f"{path}.isolate"),
            bridge_isolate=_bool(t["bridge_isolate"], f"{path}.bridge_isolate"))
    ssids = [w.ssid for w in out.values()]
    if len(set(ssids)) != len(ssids):
        raise ConfigError(p, "duplicate SSIDs")
    used_ifaces = [w.interface for w in out.values()]
    if len(set(used_ifaces)) != len(used_ifaces):
        raise ConfigError(p, "an interface is used by more than one SSID")
    unused = set(credentials) - {w.secret_ref for w in out.values()}
    if unused:
        raise ConfigError("site_profile.credentials", "policy without a referencing SSID")
    return FrozenMap(out)


def _vaps(raw: object, wifi: FrozenMap) -> tuple[Vap, ...]:
    p = "site_profile.vaps"
    if not isinstance(raw, dict) or not raw:
        raise ConfigError(p, "must be a non-empty table")
    out = []
    for section, body in raw.items():
        path = _join(p, section)
        _str(section, path, re.compile(r"^ap_[a-z0-9_]{1,24}$"))
        t = _table(body, path, ("radio_role", "wifi"))
        w = _str(t["wifi"], f"{path}.wifi", NAME_RE)
        if w not in wifi:
            raise ConfigError(f"{path}.wifi", "unknown wifi network")
        out.append(Vap(section=section, radio_role=_str(t["radio_role"], f"{path}.radio_role", NAME_RE),
                       wifi=w))
    pairs = [(v.radio_role, v.wifi) for v in out]
    if len(set(pairs)) != len(pairs):
        raise ConfigError(p, "duplicate wifi network on the same radio role")
    if {v.wifi for v in out} != set(wifi):
        raise ConfigError(p, "every wifi network needs at least one VAP")
    return tuple(sorted(out, key=lambda v: v.section))  # canonical order (I1-R5)


def _security(raw: object) -> Security:
    p = "site_profile.security"
    t = _table(raw, p, ("encryption", "wps", "wpa3", "ieee80211r", "hidden", "dfs_allowed",
                        "max_width_mhz", "country"))
    sec = Security(
        encryption=_str(t["encryption"], f"{p}.encryption", choices=("psk2+ccmp",)),
        wps=_bool(t["wps"], f"{p}.wps"), wpa3=_bool(t["wpa3"], f"{p}.wpa3"),
        ieee80211r=_bool(t["ieee80211r"], f"{p}.ieee80211r"),
        hidden=_bool(t["hidden"], f"{p}.hidden"),
        dfs_allowed=_bool(t["dfs_allowed"], f"{p}.dfs_allowed"),
        max_width_mhz=_int(t["max_width_mhz"], f"{p}.max_width_mhz", 20, 80),
        country=_str(t["country"], f"{p}.country", re.compile(r"^[A-Z]{2}$")))
    for name in ("wps", "wpa3", "ieee80211r", "hidden", "dfs_allowed"):
        if getattr(sec, name):
            raise ConfigError(f"{p}.{name}", "not supported (must be false)")
    if sec.max_width_mhz not in (20, 40, 80):
        raise ConfigError(f"{p}.max_width_mhz", "unsupported width")
    return sec


def _ssh(raw: object, ifaces: FrozenMap) -> Ssh:
    p = "site_profile.ssh"
    t = _table(raw, p, ("port", "interface", "password_auth", "root_password_auth"))
    ssh = Ssh(port=_int(t["port"], f"{p}.port", 1, 65535),
              interface=_str(t["interface"], f"{p}.interface", NAME_RE),
              password_auth=_bool(t["password_auth"], f"{p}.password_auth"),
              root_password_auth=_bool(t["root_password_auth"], f"{p}.root_password_auth"))
    if ssh.interface not in ifaces:
        raise ConfigError(f"{p}.interface", "not a VLAN interface")
    if ssh.password_auth or ssh.root_password_auth:
        raise ConfigError(p, "password authentication must be disabled")
    return ssh


def _firewall(raw: object) -> Firewall:
    p = "site_profile.firewall"
    t = _table(raw, p, ("input", "output", "forward", "management_tcp_ports",
                        "management_icmpv4_echo"))
    return Firewall(
        input=_str(t["input"], f"{p}.input", choices=FIREWALL_TARGETS),
        output=_str(t["output"], f"{p}.output", choices=FIREWALL_TARGETS),
        forward=_str(t["forward"], f"{p}.forward", choices=FIREWALL_TARGETS),
        management_tcp_ports=_list(t["management_tcp_ports"], f"{p}.management_tcp_ports",
                                   lambda v, q: _int(v, q, 1, 65535)),
        management_icmpv4_echo=_bool(t["management_icmpv4_echo"], f"{p}.management_icmpv4_echo"))


def _services(raw: object) -> Services:
    p = "site_profile.services"
    t = _table(raw, p, ("disabled", "enabled"))
    dis = _list(t["disabled"], f"{p}.disabled", lambda v, q: _str(v, q, SERVICE_RE))
    en = _list(t["enabled"], f"{p}.enabled", lambda v, q: _str(v, q, SERVICE_RE))
    if set(dis) & set(en):
        raise ConfigError(p, "a service cannot be both enabled and disabled")
    return Services(disabled=dis, enabled=en)


def _sysctl(raw: object) -> Sysctl:
    p = "site_profile.sysctl"
    t = _table(raw, p, ("path", "values"))
    values_raw = t["values"]
    if not isinstance(values_raw, dict) or not values_raw:
        raise ConfigError(f"{p}.values", "must be a non-empty table")
    values = FrozenMap(
        (_str(k, _join(f"{p}.values", k), SYSCTL_RE), _int(v, _join(f"{p}.values", k), 0, 1))
        for k, v in values_raw.items())
    return Sysctl(path=_str(t["path"], f"{p}.path", re.compile(r"^/etc/sysctl\.d/[a-z0-9-]+\.conf$")),
                  values=values)


def _ownership(raw: object, services: Services, sysctl: Sysctl) -> Ownership:
    p = "site_profile.ownership"
    t = _table(raw, p, ("uci_packages", "files", "services"))
    pkgs = _list(t["uci_packages"], f"{p}.uci_packages", lambda v, q: _str(v, q, NAME_RE))
    if tuple(pkgs) != SUPPORTED_UCI_PACKAGES:
        raise ConfigError(f"{p}.uci_packages", "must list exactly the supported packages in order")
    files = _list(t["files"], f"{p}.files", lambda v, q: _str(v, q, ETC_PATH_RE))
    if set(files) != {sysctl.path, SYSUPGRADE_FILE, MARKER_FILE}:
        raise ConfigError(f"{p}.files", "must list exactly the managed files")
    svc = _list(t["services"], f"{p}.services", lambda v, q: _str(v, q, SERVICE_RE))
    if set(svc) != set(services.disabled) | set(services.enabled):
        raise ConfigError(f"{p}.services", "must list exactly the managed services")
    return Ownership(uci_packages=pkgs, files=files, services=svc)


def _packages(raw: object) -> Packages:
    p = "site_profile.packages"
    t = _table(raw, p, ("required_runtime", "validation"))
    item = lambda v, q: _str(v, q, PACKAGE_NAME_RE)  # noqa: E731
    return Packages(
        required_runtime=_list(t["required_runtime"], f"{p}.required_runtime", item, allow_empty=True),
        validation=_list(t["validation"], f"{p}.validation", item, allow_empty=True))


def _ports(raw: object, platform: Platform) -> FrozenMap:
    p = "device.ports"
    if not isinstance(raw, dict):
        raise ConfigError(p, "must be a table")
    for key in raw:
        if key not in platform.physical_ports:
            raise ConfigError(_join(p, key), "unknown physical port")
    for port in platform.physical_ports:
        if port not in raw:
            raise ConfigError(_join(p, port), "missing physical port")
    ports = FrozenMap((port, _str(raw[port], _join(p, port), choices=PORT_ROLES))
                      for port in platform.physical_ports)
    if TRUNK not in ports.values():
        raise ConfigError(p, "at least one trunk port is required")
    return ports


def _radios(raw: object, platform: Platform, vaps: tuple[Vap, ...], security: Security) -> tuple[Radio, ...]:
    p = "device.radios"
    if not isinstance(raw, dict) or not raw:
        raise ConfigError(p, "must be a non-empty table")
    roles = {v.radio_role for v in vaps}
    for role in raw:
        if role not in roles:
            raise ConfigError(_join(p, role), "radio role not used by any VAP")
    for role in sorted(roles):
        if role not in raw:
            raise ConfigError(_join(p, role), "missing radio role")
    out = []
    for role, body in raw.items():
        path = _join(p, role)
        t = _table(body, path, ("radio", "channel", "htmode", "enabled"))
        radio = _str(t["radio"], f"{path}.radio", re.compile(r"^radio[0-9]$"))
        if radio not in platform.radios:
            raise ConfigError(f"{path}.radio", "radio not present on the platform")
        band = platform.radios[radio]
        channel = _int(t["channel"], f"{path}.channel", 1, 196)
        htmode = _str(t["htmode"], f"{path}.htmode", re.compile(r"^[A-Z]{2,3}[0-9]{2,3}$"))
        if band == "2g":
            if channel not in CHANNELS_2G:
                raise ConfigError(f"{path}.channel", "unsupported 2.4 GHz channel")
            if htmode not in HTMODES_2G:
                raise ConfigError(f"{path}.htmode", "unsupported 2.4 GHz width")
        else:
            if channel not in NON_DFS_5G:
                raise ConfigError(f"{path}.channel", "DFS or unsupported 5 GHz channel")
            if htmode not in HTMODES_5G:
                raise ConfigError(f"{path}.htmode", "unsupported 5 GHz width")
        width = int(re.sub(r"^[A-Z]+", "", htmode))
        if width > security.max_width_mhz:
            raise ConfigError(f"{path}.htmode", "width exceeds the approved maximum")
        out.append(Radio(role=role, radio=radio, band=band, channel=channel, htmode=htmode,
                         enabled=_bool(t["enabled"], f"{path}.enabled")))
    used = [r.radio for r in out]
    if len(set(used)) != len(used):
        raise ConfigError(p, "a radio is assigned to more than one role")
    for r in out:
        if not r.enabled:
            raise ConfigError(_join(p, r.role) + ".enabled",
                              "final state requires enabled radios (radios-off is a lifecycle overlay)")
    return tuple(sorted(out, key=lambda r: r.radio))  # canonical order (I1-R5)


def _provisioning(raw: object, platform: Platform, ports: FrozenMap, management: Management) -> Provisioning:
    p = "device.provisioning"
    t = _table(raw, p, ("recovery_port", "recovery_address", "recovery_prefix"))
    port = _str(t["recovery_port"], f"{p}.recovery_port", NAME_RE)
    if port not in platform.physical_ports:
        raise ConfigError(f"{p}.recovery_port", "unknown physical port")
    if ports[port] != DISABLED:
        raise ConfigError(f"{p}.recovery_port", "must be a port whose final role is disabled")
    addr = _ipv4(t["recovery_address"], f"{p}.recovery_address")
    prefix = _int(t["recovery_prefix"], f"{p}.recovery_prefix", 8, 30)
    net = ipaddress.IPv4Network(f"{addr}/{prefix}", strict=False)
    if addr in (net.network_address, net.broadcast_address):
        raise ConfigError(f"{p}.recovery_address", "must be a host address")
    if net.overlaps(management.network):
        raise ConfigError(f"{p}.recovery_address", "must not overlap the management network")
    return Provisioning(recovery_port=port, recovery_address=addr, recovery_prefix=prefix)


# --------------------------------------------------------------------------- architecture

# Approved site architecture (owner decisions; see docs/openwrt-ap-provisioning.md).
APPROVED_SITES = freeze({
    "wroclaw_01": {
        "platform": {"openwrt_version": "25.12.6", "openwrt_revision": "r33311-981c978eff",
                     "target": "qualcommax/ipq807x", "board": "xiaomi,ax3600",
                     "physical_ports": ["wan", "lan1", "lan2", "lan3"],
                     "radios": {"radio0": "2g", "radio1": "5g", "radio2": "2g"}},
        "system": {"zonename": "Europe/Warsaw", "timezone": "CET-1CEST,M3.5.0,M10.5.0/3",
                   "ntp_client": True, "ntp_server": False,
                   # O3 approved by the owner (2026-12-07).
                   "ntp_servers_decision": "approved",
                   "ntp_servers": ["0.pl.pool.ntp.org", "1.pl.pool.ntp.org"]},
        "management": {"vlan": 99, "network": "10.69.99.0/24", "gateway": "10.69.99.1",
                       "dns": ["10.69.99.1"],
                       "addresses": {"hex": "10.69.99.1", "hap": "10.69.99.2",
                                     "xiaomi_01": "10.69.99.3", "xiaomi_02": "10.69.99.4"}},
        "bridge": {"name": "br-trunk", "vlans": [10, 20, 30, 40, 99]},
        "vlan_interfaces": {"work": 10, "home": 20, "iot": 30, "guest": 40, "management": 99},
        "wifi": {  # AD-27, AD-30: name -> (ssid, interface, secret_ref, isolate, bridge_isolate)
            "work": ["Zeon-Work", "work", "zeon-work", False, False],
            "home": ["Zeon-Home", "home", "zeon-home", False, False],
            "iot": ["Zeon-IoT", "iot", "zeon-iot", False, False],
            "guest": ["Zeon-Guest", "guest", "zeon-guest", True, True],
            "management": ["Zeon-Management", "management", "zeon-management", False, False]},
        "vaps": {  # AD-25: section -> (radio_role, wifi)
            "ap_iot": ["iot24", "iot"], "ap_work": ["main5", "work"],
            "ap_home": ["main5", "home"], "ap_guest5": ["main5", "guest"],
            "ap_management": ["main5", "management"], "ap_guest24": ["guest24", "guest"]},
        "credentials": {  # R16: ref -> (length, random_required)
            "zeon-work": [16, False], "zeon-home": [16, False], "zeon-iot": [8, False],
            "zeon-guest": [8, False], "zeon-management": [32, True]},
        "security": {"encryption": "psk2+ccmp", "max_width_mhz": 80, "country": "PL"},
        "ssh": {"port": 22, "interface": "management"},
        "firewall": {"input": "REJECT", "output": "ACCEPT", "forward": "REJECT",
                     "management_tcp_ports": [22], "management_icmpv4_echo": True},
        "services": {"disabled": ["dnsmasq", "odhcpd", "uhttpd"],
                     "enabled": ["dropbear", "firewall", "sysntpd"]},
        "sysctl": {"path": "/etc/sysctl.d/99-l2-ap.conf",
                   "values": {"net.ipv4.ip_forward": 0, "net.ipv6.conf.all.forwarding": 0,
                              "net.ipv6.conf.default.forwarding": 0}},
        "packages": {"required_runtime": [], "validation": ["ip-bridge"]},
        "sysupgrade_include": ["/etc/sysctl.d/99-l2-ap.conf", "/etc/sysupgrade.conf"],
        "devices": {
            "xiaomi_01": {
                "hostname": "xiaomi01",
                "ports": {"wan": "trunk", "lan1": "trunk", "lan2": "disabled", "lan3": "disabled"},
                "radios": {  # AD-25 + D4: role -> (radio, channel, htmode)
                    "iot24": ["radio0", 1, "HT20"], "main5": ["radio1", 36, "HE80"],
                    "guest24": ["radio2", 11, "HE20"]},
                "provisioning": {"recovery_port": "lan2", "recovery_address": "192.168.1.1",
                                 "recovery_prefix": 24},
            },
        },
    },
})


def check_architecture(model: DesiredModel) -> None:
    """Reject configurations that are valid but differ from the approved architecture."""
    site = APPROVED_SITES.get(model.site)
    if site is None:
        raise ConfigError("architecture.site", "no approved architecture for this site")
    dev = site["devices"].get(model.device)
    if dev is None:
        raise ConfigError("architecture.device", "no approved architecture for this device")

    def need(path: str, ok: bool, reason: str) -> None:
        if not ok:
            raise ConfigError(f"architecture.{path}", reason)

    ap = site["platform"]
    pl = model.platform
    need("platform", (pl.openwrt_version, pl.openwrt_revision, pl.target, pl.board)
         == (ap["openwrt_version"], ap["openwrt_revision"], ap["target"], ap["board"]),
         "unapproved firmware or board")
    need("platform.physical_ports", pl.physical_ports == ap["physical_ports"], "unapproved port set")
    need("platform.radios", dict(pl.radios) == dict(ap["radios"]), "unapproved radio set")

    sy = site["system"]
    need("system", (model.system.zonename, model.system.timezone) == (sy["zonename"], sy["timezone"]),
         "unapproved timezone")
    need("system.ntp", (model.system.ntp.client, model.system.ntp.server)
         == (sy["ntp_client"], sy["ntp_server"]), "NTP client on and NTP server off required")
    # I1-R8: a TOML edit cannot resolve an owner decision; the decision state and any server
    # list are part of the reviewed architecture.
    need("system.ntp.servers_decision",
         (model.system.ntp.servers_decision, model.system.ntp.servers)
         == (sy["ntp_servers_decision"], sy["ntp_servers"]),
         "NTP decision state differs from the approved architecture (O3)")

    am = site["management"]
    m = model.management
    need("management.vlan", m.vlan == am["vlan"], "management VLAN must be 99")
    need("management.network", str(m.network) == am["network"], "unapproved management subnet")
    need("management.gateway", str(m.gateway) == am["gateway"], "unapproved gateway")
    need("management.dns", tuple(str(a) for a in m.dns) == am["dns"], "unapproved DNS")
    need("management.addresses", {k: str(v) for k, v in m.addresses.items()} == dict(am["addresses"]),
         "unapproved management address plan")

    need("bridge", (model.bridge.name, model.bridge.vlans) == (site["bridge"]["name"], site["bridge"]["vlans"]),
         "bridge VLANs must be exactly 10, 20, 30, 40, 99 on br-trunk")
    need("vlan_interfaces", dict(model.vlan_interfaces) == dict(site["vlan_interfaces"]),
         "unapproved VLAN interface mapping")

    aw = site["wifi"]
    need("wifi", set(model.wifi) == set(aw), "unapproved set of wifi networks")
    for name, w in model.wifi.items():
        need(f"wifi.{name}", (w.ssid, w.interface, w.secret_ref, w.isolate, w.bridge_isolate)
             == tuple(aw[name]), "unapproved SSID, VLAN mapping or isolation (AD-27, AD-30)")

    av = site["vaps"]
    need("vaps", {v.section for v in model.vaps} == set(av), "unapproved VAP set (AD-25)")
    for v in model.vaps:
        need(f"vaps.{v.section}", (v.radio_role, v.wifi) == tuple(av[v.section]),
             "unapproved radio-role assignment (AD-25)")

    ac = site["credentials"]
    need("credentials", set(model.credentials) == set(ac), "unapproved credential references")
    for ref, pol in model.credentials.items():
        need(f"credentials.{ref}", (pol.length, pol.random_required) == tuple(ac[ref])
             and pol.charset == "printable-ascii", "unapproved credential policy (R16)")

    s = model.security
    asec = site["security"]
    need("security", (s.encryption, s.max_width_mhz, s.country)
         == (asec["encryption"], asec["max_width_mhz"], asec["country"]),
         "unapproved security baseline (WPA2 CCMP, max 80 MHz, PL)")

    need("ssh", (model.ssh.port, model.ssh.interface) == (site["ssh"]["port"], site["ssh"]["interface"]),
         "SSH must be port 22 on management only (AD-29)")
    f = model.firewall
    af = site["firewall"]
    need("firewall", (f.input, f.output, f.forward, f.management_tcp_ports, f.management_icmpv4_echo)
         == (af["input"], af["output"], af["forward"], af["management_tcp_ports"],
             af["management_icmpv4_echo"]), "unapproved firewall policy (AD-29)")
    need("services", (model.services.disabled, model.services.enabled)
         == (site["services"]["disabled"], site["services"]["enabled"]), "unapproved service policy (AD-28)")
    need("sysctl", (model.sysctl.path, dict(model.sysctl.values))
         == (site["sysctl"]["path"], dict(site["sysctl"]["values"])), "forwarding must be disabled (AD-28)")
    need("packages", (model.packages.required_runtime, model.packages.validation)
         == (site["packages"]["required_runtime"], site["packages"]["validation"]), "unapproved package list")
    need("sysupgrade.include", model.sysupgrade_include == site["sysupgrade_include"],
         "unapproved sysupgrade include list (AD-31)")

    need("hostname", model.hostname == dev["hostname"], "unapproved hostname")
    need("ports", dict(model.ports) == dict(dev["ports"]),
         "wan and lan1 must be trunks, lan2 and lan3 disabled (AD-16, D2)")
    radios = {r.role: (r.radio, r.channel, r.htmode) for r in model.radios}
    need("radios", radios == {k: tuple(v) for k, v in dev["radios"].items()},
         "unapproved radio baseline (AD-25, D4)")
    pv = model.provisioning
    adp = dev["provisioning"]
    need("provisioning", (pv.recovery_port, str(pv.recovery_address), pv.recovery_prefix)
         == (adp["recovery_port"], adp["recovery_address"], adp["recovery_prefix"]),
         "recovery path must be lan2 with 192.168.1.1/24")


# --------------------------------------------------------------------------- hashing

def canonical(value):
    """JSON-compatible canonical form of the model (deterministic)."""
    if is_dataclass(value):
        return {f.name: canonical(getattr(value, f.name)) for f in fields(value)}
    if isinstance(value, Mapping):
        return {str(k): canonical(v) for k, v in sorted(value.items(), key=lambda kv: str(kv[0]))}
    if isinstance(value, tuple):
        return [canonical(v) for v in value]
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, (ipaddress.IPv4Address, ipaddress.IPv4Network)):
        return str(value)
    return value


def desired_sha256(model: DesiredModel) -> str:
    data = json.dumps({"schema": SCHEMA_VERSION, "model": canonical(model)},
                      sort_keys=True, separators=(",", ":")).encode("ascii")
    return hashlib.sha256(data).hexdigest()


# --------------------------------------------------------------------------- credentials (R16)

@dataclass(frozen=True)
class CredentialCheck:
    """Result of an offline credential check. Never contains the value or a digest."""

    ref: str
    present: bool
    policy_compliant: bool
    randomness: str  # "not required" | "not provable from a value"
    exact_equality: Verification = Verification.NOT_VERIFIED
    cross_ap_parity: Verification = Verification.NOT_VERIFIED


def check_credential(policy: CredentialPolicy, value: str | None) -> CredentialCheck:
    """Check presence and length/charset policy only. Equality and parity are not checked."""
    present = isinstance(value, str) and value != ""
    compliant = (present and len(value) == policy.length
                 and all(0x20 <= ord(ch) <= 0x7E for ch in value))
    return CredentialCheck(
        ref=policy.ref, present=present, policy_compliant=compliant,
        randomness="not provable from a value" if policy.random_required else "not required")
