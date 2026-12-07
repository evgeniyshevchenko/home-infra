"""Strict parsers for the read-only probe outputs (I2.3, I2-R7 layer 1).

Every parser:
- accepts only the expected shape and raises ``ObservationError`` with a fixed, value-free
  category otherwise;
- keeps only the fields the tool needs. Hardware addresses, keys, command lines and other
  unneeded values are dropped at parse time;
- never includes input text in exceptions or ``repr``.

JSON is parsed with duplicate-key rejection, no NaN or Infinity, and depth and size limits.
"""

from __future__ import annotations

import json
import re

from . import uci

MAX_JSON = 1024 * 1024
MAX_DEPTH = 32
EXPORT_PACKAGES = ("network", "dhcp", "firewall", "system", "dropbear", "wireless")
EXPORT_KEYS = {p: f"export_{p}" for p in EXPORT_PACKAGES}


class ObservationError(Exception):
    def __init__(self, category: str) -> None:
        super().__init__(category)
        self.category = category

    def __repr__(self) -> str:
        return f"ObservationError({self.category!r})"


def text(data: bytes, what: str) -> str:
    try:
        s = data.decode("ascii")
    except UnicodeDecodeError:
        raise ObservationError(f"{what}: output is not ASCII") from None
    if any(not (0x20 <= ord(c) <= 0x7E or c in "\n\t") for c in s):
        raise ObservationError(f"{what}: output contains control characters")
    return s


# --------------------------------------------------------------------------- JSON

def _no_dupes(pairs):
    obj = {}
    for k, v in pairs:
        if k in obj:
            raise ObservationError("json: duplicate key")
        obj[k] = v
    return obj


def _no_constant(_name):
    raise ObservationError("json: non-finite number")


def _depth(value, level=0):
    if level > MAX_DEPTH:
        raise ObservationError("json: nesting too deep")
    if isinstance(value, dict):
        for v in value.values():
            _depth(v, level + 1)
    elif isinstance(value, list):
        for v in value:
            _depth(v, level + 1)


def strict_json(data: bytes, what: str):
    if len(data) > MAX_JSON:
        raise ObservationError(f"{what}: output too large")
    s = text(data, what)
    try:
        value = json.loads(s, object_pairs_hook=_no_dupes, parse_constant=_no_constant)
    except ObservationError:
        raise
    except (ValueError, RecursionError):
        raise ObservationError(f"{what}: invalid JSON") from None
    _depth(value)
    return value


def _get(obj, path, kind, what):
    cur = obj
    for p in path:
        if not isinstance(cur, dict) or p not in cur:
            raise ObservationError(f"{what}: missing field")
        cur = cur[p]
    if not isinstance(cur, kind) or isinstance(cur, bool) and kind is not bool:
        raise ObservationError(f"{what}: unexpected field type")
    return cur


# --------------------------------------------------------------------------- probes

def board(data: bytes) -> dict:
    obj = strict_json(data, "board")
    w = "board"
    return {"model": _get(obj, ("model",), str, w),
            "board_name": _get(obj, ("board_name",), str, w),
            "distribution": _get(obj, ("release", "distribution"), str, w),
            "version": _get(obj, ("release", "version"), str, w),
            "revision": _get(obj, ("release", "revision"), str, w),
            "target": _get(obj, ("release", "target"), str, w)}


_RELEASE_LINE = re.compile(r"^(DISTRIB_[A-Z_]+)='([^'\n]*)'$")


def release(data: bytes) -> dict:
    out = {}
    for line in text(data, "release").splitlines():
        if not line.strip():
            continue
        m = _RELEASE_LINE.match(line)
        if not m:
            raise ObservationError("release: malformed line")
        if m.group(1) in out:
            raise ObservationError("release: duplicate key")
        out[m.group(1)] = m.group(2)
    for k in ("DISTRIB_ID", "DISTRIB_RELEASE", "DISTRIB_REVISION", "DISTRIB_TARGET"):
        if k not in out:
            raise ObservationError("release: missing field")
    return {k: out[k] for k in ("DISTRIB_ID", "DISTRIB_RELEASE", "DISTRIB_REVISION",
                                "DISTRIB_TARGET")}


_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def boot(data: bytes) -> tuple[str, float]:
    lines = text(data, "boot").splitlines()
    if len(lines) != 2 or not _UUID.fullmatch(lines[0]):
        raise ObservationError("boot: unexpected format")
    parts = lines[1].split()
    if len(parts) != 2 or not re.fullmatch(r"\d+\.\d{2}", parts[0]):
        raise ObservationError("boot: unexpected uptime format")
    return lines[0], float(parts[0])


_CFG_NAME = re.compile(r"^[a-z0-9_-]{1,32}$")


def config_list(data: bytes) -> tuple[str, ...]:
    names = text(data, "config list").split()
    if len(set(names)) != len(names) or not all(_CFG_NAME.fullmatch(n) for n in names):
        raise ObservationError("config list: unexpected entry")
    return tuple(sorted(names))


def uci_changes(data: bytes) -> int:
    """Count of pending change lines. The lines themselves are never kept."""
    return sum(1 for ln in text(data, "uci changes").splitlines() if ln.strip())


def export(data: bytes, package: str) -> tuple[uci.ParsedSection, ...]:
    try:
        sections = uci.parse_export(text(data, f"export {package}"))
    except uci.UciError:
        raise ObservationError(f"export {package}: not a valid UCI export") from None
    if any(s.package != package for s in sections):
        raise ObservationError(f"export {package}: unexpected package")
    return tuple(sections)


def marker(data: bytes) -> tuple[uci.ParsedSection, ...] | None:
    if not data.strip():
        return None
    return export(data, "ap_provision")


def interfaces(data: bytes) -> tuple[dict, ...]:
    obj = strict_json(data, "interfaces")
    items = _get(obj, ("interface",), list, "interfaces")
    out = []
    for it in items:
        if not isinstance(it, dict):
            raise ObservationError("interfaces: unexpected entry")
        name = _get(it, ("interface",), str, "interfaces")
        up = _get(it, ("up",), bool, "interfaces")
        proto = it.get("proto", "")
        if not isinstance(proto, str):
            raise ObservationError("interfaces: unexpected field type")
        v4 = []
        for a in it.get("ipv4-address", []) or []:
            if not isinstance(a, dict):
                raise ObservationError("interfaces: unexpected address entry")
            v4.append(f"{_get(a, ('address',), str, 'interfaces')}/"
                      f"{_get(a, ('mask',), int, 'interfaces')}")
        out.append({"interface": name, "up": up, "proto": proto, "ipv4": tuple(v4)})
    return tuple(out)


def carrier(data: bytes) -> dict:
    out = {}
    for line in text(data, "carrier").splitlines():
        parts = line.split()
        if len(parts) != 2 or parts[0] not in ("wan", "lan1", "lan2", "lan3") or \
                parts[1] not in ("0", "1", "x"):
            raise ObservationError("carrier: unexpected line")
        out[parts[0]] = {"0": False, "1": True, "x": None}[parts[1]]
    if set(out) != {"wan", "lan1", "lan2", "lan3"}:
        raise ObservationError("carrier: missing port")
    return out


def routes(data: bytes) -> dict:
    s = text(data, "routes")
    if s.count("---\n") != 1:
        raise ObservationError("routes: unexpected format")
    v4, v6 = s.split("---\n")
    lines4 = v4.splitlines()
    if not lines4 or not lines4[0].startswith("Iface"):
        raise ObservationError("routes: unexpected IPv4 table")
    default4 = 0
    count4 = 0
    for ln in lines4[1:]:
        f = ln.split()
        if len(f) < 8 or not re.fullmatch(r"[0-9A-F]{8}", f[1]):
            raise ObservationError("routes: unexpected IPv4 route")
        count4 += 1
        if f[1] == "00000000" and f[7] == "00000000":
            default4 += 1
    default6 = 0
    count6 = 0
    for ln in v6.splitlines():
        f = ln.split()
        if len(f) != 10 or not re.fullmatch(r"[0-9a-f]{32}", f[0]):
            raise ObservationError("routes: unexpected IPv6 route")
        if f[9] == "lo":
            continue
        count6 += 1
        if f[0] == "0" * 32 and f[1] == "00":
            default6 += 1
    return {"ipv4_routes": count4, "ipv4_default": default4, "ipv6_routes": count6,
            "ipv6_default": default6}


def wireless(data: bytes) -> dict:
    obj = strict_json(data, "wireless")
    if not isinstance(obj, dict):
        raise ObservationError("wireless: unexpected format")
    out = {}
    for radio, st in obj.items():
        if not re.fullmatch(r"radio[0-9]", radio) or not isinstance(st, dict):
            raise ObservationError("wireless: unexpected radio")
        ifaces = st.get("interfaces", [])
        if not isinstance(ifaces, list):
            raise ObservationError("wireless: unexpected interfaces")
        out[radio] = {"up": _get(st, ("up",), bool, "wireless"),
                      "disabled": _get(st, ("disabled",), bool, "wireless"),
                      "interfaces": len(ifaces)}   # count only; no SSIDs or keys kept
    return out


_SERVICES = ("dnsmasq", "odhcpd", "uhttpd", "dropbear", "firewall", "sysntpd")


def services_enabled(data: bytes) -> dict:
    out = {}
    for line in text(data, "services").splitlines():
        parts = line.split()
        if len(parts) != 2 or parts[0] not in _SERVICES or parts[1] not in ("0", "1", "-"):
            raise ObservationError("services: unexpected line")
        out[parts[0]] = {"0": False, "1": True, "-": None}[parts[1]]
    if set(out) != set(_SERVICES):
        raise ObservationError("services: missing entry")
    return out


def service_list(data: bytes) -> dict:
    """Running service names -> number of running instances. Command lines, environment
    and other instance details are dropped."""
    obj = strict_json(data, "service list")
    if not isinstance(obj, dict):
        raise ObservationError("service list: unexpected format")
    out = {}
    for name, svc in obj.items():
        if not isinstance(svc, dict):
            raise ObservationError("service list: unexpected entry")
        inst = svc.get("instances", {})
        if not isinstance(inst, dict):
            raise ObservationError("service list: unexpected instances")
        out[name] = sum(1 for i in inst.values() if isinstance(i, dict) and i.get("running") is True)
    return out


def listeners(data: bytes) -> tuple[tuple[str, int], ...]:
    """(family, port) of listening TCP sockets; addresses are not kept."""
    s = text(data, "listeners")
    if s.count("---\n") != 1:
        raise ObservationError("listeners: unexpected format")
    out = set()
    for fam, part in zip(("tcp", "tcp6"), s.split("---\n")):
        lines = part.splitlines()
        if not lines or not lines[0].strip().startswith("sl"):
            raise ObservationError("listeners: unexpected table")
        for ln in lines[1:]:
            f = ln.split()
            if len(f) < 4 or ":" not in f[1]:
                raise ObservationError("listeners: unexpected socket line")
            if f[3] == "0A":
                try:
                    out.add((fam, int(f[1].rsplit(":", 1)[1], 16)))
                except ValueError:
                    raise ObservationError("listeners: unexpected port") from None
    return tuple(sorted(out))


# ``apk --no-network list --installed`` (apk-tools 3.x), one record per line:
#   <name>-<version> <arch> {<origin>} (<license>) [installed]
# I2.8 practical finding P3: versions need not carry a ``-rN`` revision (e.g. ``10``,
# ``1718~981c978eff``) and names may contain hyphens and digits (``ath11k-firmware-ipq8074``).
_PKG_LINE = re.compile(r"^(\S+) ([A-Za-z0-9_.+-]+) \{([^{}\s]*)\} \(([^()]*)\) \[installed\]$")
_PKG_NAME = re.compile(r"^[a-z0-9][a-z0-9._+-]*$")
# APK version grammar: digits{.digits}[letter]{_suffix[digits]}[~hash][-rN].
_PKG_VERSION = re.compile(r"^[0-9]+(\.[0-9]+)*[a-z]?"
                          r"(_(alpha|beta|pre|rc|cvs|svn|git|hg|p)[0-9]*)*"
                          r"(~[0-9a-f]+)?(-r[0-9]+)?$")
MAX_PACKAGES = 4096
MAX_PACKAGE_LINE = 1024


def split_name_version(token: str) -> tuple[str, str]:
    """Split ``<name>-<version>`` as apk-tools does (``apk_pkg_parse_name``): scanning from
    the end, the version starts after the last ``-`` that is followed by a digit; at most
    one other ``-`` (the ``-rN`` revision) may be passed on the way. The result is then
    validated strictly against the APK version grammar; anything else is refused."""
    dashes = 0
    for i in range(len(token) - 2, 0, -1):
        if token[i] != "-":
            continue
        if token[i + 1].isdigit():
            name, version = token[:i], token[i + 1:]
            if _PKG_NAME.fullmatch(name) and _PKG_VERSION.fullmatch(version):
                return name, version
            break
        dashes += 1
        if dashes >= 2:
            break
    raise ObservationError("packages: unexpected line")


def packages(data: bytes) -> tuple[tuple[str, str], ...]:
    """Sorted (name, version) pairs. Every non-empty line must be a complete installed
    record; malformed records, duplicates and excessive output are refused (fail closed,
    value-free diagnostics)."""
    out = []
    for line in text(data, "packages").splitlines():
        if not line.strip():
            continue
        if len(line) > MAX_PACKAGE_LINE:
            raise ObservationError("packages: line too long")
        m = _PKG_LINE.fullmatch(line)
        if not m:
            raise ObservationError("packages: unexpected line")
        out.append(split_name_version(m.group(1)))
        if len(out) > MAX_PACKAGES:
            raise ObservationError("packages: too many packages")
    if len({n for n, _ in out}) != len(out):
        raise ObservationError("packages: duplicate package")
    return tuple(sorted(out))


def apk_meta(data: bytes) -> dict:
    s = text(data, "apk meta")
    parts = s.split("---\n")
    if len(parts) != 3:
        raise ObservationError("apk meta: unexpected format")
    version = parts[0].strip()
    if not re.fullmatch(r"apk-tools [0-9][0-9A-Za-z._-]*(, compiled for [a-z0-9_-]+\.)?", version):
        raise ObservationError("apk meta: unexpected version line")
    keys = tuple(sorted(k for k in parts[1].split()))
    if not all(re.fullmatch(r"[A-Za-z0-9._-]{1,128}", k) for k in keys):
        raise ObservationError("apk meta: unexpected key name")
    feeds = tuple(ln.strip() for ln in parts[2].splitlines() if ln.strip())
    return {"version": version, "keys": keys, "feeds": feeds}


def sysctl(data: bytes) -> dict:
    s = text(data, "sysctl")
    if s.count("---\n") != 1:
        raise ObservationError("sysctl: unexpected format")
    vals, listing = s.split("---\n")
    v = vals.split()
    if len(v) != 3 or not all(x in ("0", "1") for x in v):
        raise ObservationError("sysctl: unexpected values")
    files = tuple(sorted(listing.split()))
    if not all(re.fullmatch(r"[A-Za-z0-9._-]{1,64}", f) for f in files):
        raise ObservationError("sysctl: unexpected file name")
    return {"ipv4_forward": v[0] == "1", "ipv6_forward_all": v[1] == "1",
            "ipv6_forward_default": v[2] == "1", "sysctl_d": files}


def firewall_runtime(data: bytes) -> dict:
    """Summary only: tables, chains and rule counts. Rule contents are not kept."""
    obj = strict_json(data, "firewall runtime")
    items = _get(obj, ("nftables",), list, "firewall runtime")
    tables, chains, rules = set(), 0, 0
    for it in items:
        if not isinstance(it, dict) or len(it) != 1:
            raise ObservationError("firewall runtime: unexpected entry")
        (k, v), = it.items()
        if not isinstance(v, dict):
            raise ObservationError("firewall runtime: unexpected entry")
        if k == "table":
            tables.add((_get(v, ("family",), str, "firewall runtime"),
                        _get(v, ("name",), str, "firewall runtime")))
        elif k == "chain":
            chains += 1
        elif k == "rule":
            rules += 1
    return {"tables": tuple(sorted(tables)), "chains": chains, "rules": rules}


def system_info(data: bytes) -> dict:
    obj = strict_json(data, "system info")
    return {"uptime": _get(obj, ("uptime",), int, "system info"),
            "localtime": _get(obj, ("localtime",), int, "system info")}


def txn(data: bytes) -> int | None:
    s = text(data, "txn").strip()
    if s == "absent":
        return None
    if not re.fullmatch(r"\d{1,6}", s):
        raise ObservationError("txn: unexpected output")
    return int(s)


def clock(data: bytes) -> int:
    s = text(data, "clock").strip()
    if not re.fullmatch(r"\d{9,11}", s):
        raise ObservationError("clock: unexpected output")
    return int(s)


def sysupgrade_conf(data: bytes) -> tuple[str, ...]:
    out = []
    for ln in text(data, "sysupgrade.conf").splitlines():
        s = ln.strip()
        if not s or s.startswith("#"):
            continue
        out.append(s)
    return tuple(out)


def sysupgrade_conf_class(data: bytes) -> str:
    """Classify ``/etc/sysupgrade.conf`` with sysupgrade's own rule (I2.8 P5): a line is
    ignored if it is blank (whitespace only) or starts with ``#`` in column 0.

    - ``comments-only``: every line is ignored, so ``sysupgrade -l`` lists nothing from it;
    - ``entries``: at least one active entry;
    - ``ambiguous``: a line with leading whitespace followed by content (for example an
      indented ``#``), which sysupgrade would treat as a path. Fail closed.
    Only a successful ``cat`` reaches this function (the probe fails otherwise), so an
    absent or unreadable file is never classified as empty."""
    entries = False
    for ln in text(data, "sysupgrade.conf").splitlines():
        if not ln.strip() or ln.startswith("#"):
            continue
        if ln[0] in " \t":
            return "ambiguous"
        entries = True
    return "entries" if entries else "comments-only"


def authorized_keys_count(data: bytes) -> int | None:
    s = text(data, "authorized_keys").strip()
    if s == "absent":
        return None
    if not re.fullmatch(r"\d{1,5}", s):
        raise ObservationError("authorized_keys: unexpected output")
    return int(s)


def residue(data: bytes) -> dict:
    from . import remote_commands as rc
    expected = (f"{rc.DROPBEAR_DIR}/authorized_keys.home-infra.tmp", rc.ENROLL_LOCK,
                rc.BACKUP_ARCHIVE, rc.BACKUP_LOCK)
    out = {}
    for line in text(data, "residue").splitlines():
        parts = line.split()
        if len(parts) != 2 or parts[0] not in expected or parts[1] not in ("0", "1"):
            raise ObservationError("residue: unexpected line")
        out[parts[0]] = parts[1] == "1"
    if set(out) != set(expected):
        raise ObservationError("residue: missing entry")
    return out
