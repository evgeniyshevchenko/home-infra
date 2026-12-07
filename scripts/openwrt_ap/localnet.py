"""Local network preconditions for a device endpoint (I2-R2 step 1, I2-C5).

macOS facts are collected through the runner with fixed argv (local commands only; nothing
is changed, nothing is contacted):
- ``/sbin/route -n get <endpoint>``: the selected interface and whether the route is
  through a gateway;
- ``/usr/sbin/netstat -rn -f inet`` and ``-f inet6``: routing tables;
- ``/sbin/route -n get -inet6 default``: whether an effective unscoped IPv6 default route
  exists (exit 1 with "not in table" means none; I2.8 finding P1);
- ``/sbin/ifconfig -a``: interface IPv4 and IPv6 addresses and link status (other fields,
  for example hardware addresses, are not parsed or kept).

Output never includes raw command output, only verdicts, interface names and the
controller's own address on the selected link.

The two endpoints have separate preconditions:

Recovery (192.168.1.1, factory LAN; I2.8):
- isolation: no IPv4 or IPv6 default route; no route overlapping the home address space
  ``10.0.0.0/8``; no other interface with a non-link-local IPv4 address;
- the route to 192.168.1.1 is on-link (no gateway) through exactly one interface;
- that interface carries exactly one address in 192.168.1.0/24, which is not .1 (the
  device) and not in .100-.249 (the factory DHCP pool); 192.168.1.10/24 is proposed;
- no other interface has an address in 192.168.1.0/24;
- IPv6 default exception (I2.8 practical finding P1): macOS keeps interface-scoped
  ``default fe80::%utunN UGcIg utunN`` routes on its system tunnel interfaces even with IPv6
  disabled. Such a route is accepted, and reported, only if all of the following hold;
  otherwise L-NO-DEFAULT6 fails:
  - its flags contain ``I`` (interface-scoped);
  - its interface is a tunnel (``utunN``), never a physical interface;
  - its gateway is link-local with a scope equal to the route's interface;
  - that interface is listed by ifconfig with only link-local IPv6 addresses (at least
    one) and no IPv4 address;
  - ``route -n get -inet6 default`` finds no effective unscoped default route.
- owner-confirmed topology (see ``cli_args.CABLING_STATEMENT``).
  The tool cannot verify cabling. The confirmation is recorded and reported separately
  from the observed facts.

Management (management address from the desired model; NOT authorized for live use in I2):
- the route to the management address is on-link through exactly one interface carrying
  exactly one address in the management network, which is not a device address;
- no interface address or route in the recovery network 192.168.1.0/24.
"""

from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass, field

from .cli_args import CABLING_STATEMENT
from .runner import Outcome

RECOVERY_NET = ipaddress.IPv4Network("192.168.1.0/24")
RECOVERY_DEVICE = ipaddress.IPv4Address("192.168.1.1")
FACTORY_POOL = (ipaddress.IPv4Address("192.168.1.100"), ipaddress.IPv4Address("192.168.1.249"))
PROPOSED_CONTROLLER = "192.168.1.10/24"
HOME_SPACE = ipaddress.IPv4Network("10.0.0.0/8")
LINK_LOCAL = ipaddress.IPv4Network("169.254.0.0/16")
LOOPBACK = ipaddress.IPv4Network("127.0.0.0/8")
LINK_LOCAL6 = ipaddress.IPv6Network("fe80::/10")
TUNNEL_RE = re.compile(r"^utun[0-9]{1,3}$")
IFACE_RE = re.compile(r"^[a-z][a-z0-9]{0,14}$")
ENV = {"PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "LC_ALL": "C", "LANG": "C"}


class LocalnetError(Exception):
    def __init__(self, category: str) -> None:
        super().__init__(category)
        self.category = category


@dataclass(frozen=True)
class Route:
    destination: ipaddress.IPv4Network | None   # None = default
    gateway: bool
    interface: str


@dataclass(frozen=True)
class Default6:
    gateway: ipaddress.IPv6Address
    scope: str | None          # interface name after "%", if any
    flags: str
    interface: str


@dataclass(frozen=True)
class Facts:
    route_interface: str
    route_via_gateway: bool
    routes4: tuple[Route, ...]
    defaults6: tuple[Default6, ...]                 # non-lo0 IPv6 default routes (netstat)
    effective_default6: bool                        # route -n get -inet6 default found one
    addresses: dict = field(default_factory=dict)   # iface -> tuple[IPv4Interface]
    active: dict = field(default_factory=dict)      # iface -> bool | None
    addresses6: dict = field(default_factory=dict)  # iface -> tuple[IPv6Address]

    def __repr__(self) -> str:
        return f"Facts(route_interface={self.route_interface})"


@dataclass(frozen=True)
class Verdict:
    endpoint: str
    passed: bool
    checks: tuple[tuple[str, bool, str], ...]   # (id, ok, fixed text)
    controller_address: str | None
    cabling: str
    notes: tuple[str, ...] = ()                 # explicitly reported accepted exceptions

    def lines(self) -> list[str]:
        out = [f"localnet endpoint: {self.endpoint}"]
        for cid, ok, text in self.checks:
            out.append(f"  [{'PASS' if ok else 'FAIL'}] {cid}: {text}")
        out += [f"  NOTE {n}" for n in self.notes]
        if self.controller_address:
            out.append(f"  controller address on the selected link: {self.controller_address}")
        out.append(f"  cabling: {self.cabling}")
        out.append(f"localnet verdict: {'PASS' if self.passed else 'FAIL'} "
                   "(observed local facts; cabling is owner-confirmed, not tool-verified)")
        return out


# --------------------------------------------------------------------------- parsing

def _ascii(data: bytes) -> str:
    try:
        return data.decode("ascii")
    except UnicodeDecodeError:
        raise LocalnetError("local network facts are not ASCII") from None


def parse_route_get(data: bytes) -> tuple[str, bool]:
    iface = None
    flags = None
    for line in _ascii(data).splitlines():
        k, sep, v = line.strip().partition(":")
        if not sep:
            continue
        if k == "interface":
            iface = v.strip()
        elif k == "flags":
            flags = v.strip()
    if iface is None or not IFACE_RE.fullmatch(iface) or flags is None:
        raise LocalnetError("no usable route to the endpoint")
    return iface, "GATEWAY" in flags


def _network(dest: str) -> ipaddress.IPv4Network:
    """netstat abbreviates networks: "192.168.1" = /24, "10.69" = /16, "127" = /8."""
    if "/" in dest:
        addr, plen = dest.split("/", 1)
        octets = addr.split(".")
        addr = ".".join(octets + ["0"] * (4 - len(octets)))
        return ipaddress.IPv4Network(f"{addr}/{int(plen)}", strict=False)
    octets = dest.split(".")
    if not 1 <= len(octets) <= 4:
        raise ValueError
    return ipaddress.IPv4Network(".".join(octets + ["0"] * (4 - len(octets)))
                                 + f"/{8 * len(octets)}", strict=False)


def parse_netstat(data: bytes, family: str) -> tuple[tuple[Route, ...], bool]:
    """Return (IPv4 routes, default route present)."""
    routes: list[Route] = []
    default = False
    header = False
    for line in _ascii(data).splitlines():
        fields = line.split()
        if not fields:
            continue
        if fields[0] == "Destination":
            header = True
            continue
        if not header or len(fields) < 4:
            continue
        dest, gw, flags, iface = fields[0], fields[1], fields[2], fields[3]
        if not IFACE_RE.fullmatch(iface):
            raise LocalnetError("routing table unreadable")
        if dest == "default":
            if iface != "lo0":
                default = True
            if family == "inet":
                routes.append(Route(None, "G" in flags, iface))
            continue
        if family == "inet":
            try:
                net = _network(dest)
            except ValueError:
                raise LocalnetError("routing table unreadable") from None
            routes.append(Route(net, "G" in flags, iface))
    if not header:
        raise LocalnetError("routing table unreadable")
    return tuple(routes), default


_GW6 = re.compile(r"^([0-9a-fA-F:.]+)(?:%([a-z][a-z0-9]{0,14}))?$")


def parse_defaults6(data: bytes) -> tuple[Default6, ...]:
    """Non-lo0 IPv6 default routes from ``netstat -rn -f inet6``. A default line whose
    gateway is not an IPv6 literal (with an optional %scope) is unreadable (fail closed)."""
    out: list[Default6] = []
    header = False
    for line in _ascii(data).splitlines():
        fields = line.split()
        if not fields:
            continue
        if fields[0] == "Destination":
            header = True
            continue
        if not header or fields[0] != "default":
            continue
        if len(fields) < 4 or not IFACE_RE.fullmatch(fields[3]):
            raise LocalnetError("routing table unreadable")
        gw, flags, iface = fields[1], fields[2], fields[3]
        if iface == "lo0":
            continue
        m = _GW6.fullmatch(gw)
        if m is None:
            raise LocalnetError("routing table unreadable")
        try:
            addr = ipaddress.IPv6Address(m.group(1))
        except ValueError:
            raise LocalnetError("routing table unreadable") from None
        out.append(Default6(addr, m.group(2), flags, iface))
    if not header:
        raise LocalnetError("routing table unreadable")
    return tuple(out)


def parse_route_get_default6(res) -> bool:
    """True if ``route -n get -inet6 default`` found an effective unscoped default route.
    Absent only for exit 0/1 with "not in table" and no interface line; anything else is
    ambiguous and refused (fail closed)."""
    status = res.remote_status()
    if status not in (0, 1):
        raise LocalnetError("IPv6 default route lookup failed")
    text = _ascii(res.stdout) + "\n" + _ascii(res.stderr)
    has_iface = any(ln.strip().startswith("interface:") for ln in text.splitlines())
    not_found = "not in table" in text
    if not_found and not has_iface:
        return False
    if has_iface and not not_found and status == 0:
        return True
    raise LocalnetError("IPv6 default route lookup unreadable")


_IF_HEAD = re.compile(r"^([a-z][a-z0-9]{0,14}): flags=")
_INET = re.compile(r"^\s+inet (\d+\.\d+\.\d+\.\d+) netmask (0x[0-9a-f]{8})")
_STATUS = re.compile(r"^\s+status: (active|inactive)")
_INET6_LINE = re.compile(r"^\s+inet6 ")
_INET6 = re.compile(r"^\s+inet6 ([0-9a-fA-F:.]+)(?:%([a-z][a-z0-9]{0,14}))? prefixlen (\d{1,3})\b")


def parse_ifconfig(data: bytes) -> tuple[dict, dict]:
    addrs, active, _ = parse_ifconfig6(data)
    return addrs, active


def parse_ifconfig6(data: bytes) -> tuple[dict, dict, dict]:
    """(IPv4 addresses, link status, IPv6 addresses) per interface; a malformed ``inet6``
    line is unreadable (fail closed)."""
    addrs: dict[str, list] = {}
    active: dict[str, bool | None] = {}
    addrs6: dict[str, list] = {}
    cur = None
    for line in _ascii(data).splitlines():
        h = _IF_HEAD.match(line)
        if h:
            cur = h.group(1)
            addrs.setdefault(cur, [])
            active.setdefault(cur, None)
            addrs6.setdefault(cur, [])
            continue
        if cur is None:
            continue
        if _INET6_LINE.match(line):
            m6 = _INET6.match(line)
            if m6 is None:
                raise LocalnetError("interface list unreadable")
            try:
                addrs6[cur].append(ipaddress.IPv6Address(m6.group(1)))
            except ValueError:
                raise LocalnetError("interface list unreadable") from None
            continue
        m = _INET.match(line)
        if m:
            mask = int(m.group(2), 16)
            plen = bin(mask).count("1")
            addrs[cur].append(ipaddress.IPv4Interface(f"{m.group(1)}/{plen}"))
            continue
        s = _STATUS.match(line)
        if s:
            active[cur] = s.group(1) == "active"
    if not addrs:
        raise LocalnetError("interface list unreadable")
    return ({k: tuple(v) for k, v in addrs.items()}, active,
            {k: tuple(v) for k, v in addrs6.items()})


# --------------------------------------------------------------------------- collection

def collect(runner, target: str) -> Facts:
    ipaddress.IPv4Address(target)

    def run(argv):
        res = runner.run(argv, env=ENV, timeout_s=10.0, stdout_cap=256 * 1024,
                         stderr_cap=8192)
        if res.outcome is Outcome.INTERRUPTED:
            raise KeyboardInterrupt
        if res.remote_status() != 0:
            raise LocalnetError("local network facts could not be collected")
        return res.stdout

    iface, via_gw = parse_route_get(run(("/sbin/route", "-n", "get", target)))
    routes4, _default4 = parse_netstat(run(("/usr/sbin/netstat", "-rn", "-f", "inet")), "inet")
    defaults6 = parse_defaults6(run(("/usr/sbin/netstat", "-rn", "-f", "inet6")))
    res6 = runner.run(("/sbin/route", "-n", "get", "-inet6", "default"), env=ENV,
                      timeout_s=10.0, stdout_cap=64 * 1024, stderr_cap=8192)
    if res6.outcome is Outcome.INTERRUPTED:
        raise KeyboardInterrupt
    effective6 = parse_route_get_default6(res6)
    addrs, active, addrs6 = parse_ifconfig6(run(("/sbin/ifconfig", "-a")))
    return Facts(iface, via_gw, routes4, defaults6, effective6, addrs, active, addrs6)


# --------------------------------------------------------------------------- evaluation

def _real(a: ipaddress.IPv4Interface) -> bool:
    return a.ip not in LOOPBACK and a.ip not in LINK_LOCAL


def _scoped_tunnel_default(d: Default6, f: Facts) -> bool:
    """I2.8 finding P1: an interface-scoped, link-local-only macOS tunnel default route."""
    if "I" not in d.flags or not TUNNEL_RE.fullmatch(d.interface):
        return False
    if d.gateway not in LINK_LOCAL6 or d.scope != d.interface:
        return False
    if d.interface not in f.addresses6 or f.addresses.get(d.interface):
        return False
    v6 = f.addresses6[d.interface]
    return bool(v6) and all(a in LINK_LOCAL6 for a in v6)


def evaluate_default6(f: Facts) -> tuple[bool, tuple[str, ...]]:
    """(L-NO-DEFAULT6 passed, notes). Unscoped, physical-interface or non-link-local
    defaults and any effective unscoped default route fail."""
    if f.effective_default6:
        return False, ()
    if not all(_scoped_tunnel_default(d, f) for d in f.defaults6):
        return False, ()
    if not f.defaults6:
        return True, ()
    names = ", ".join(sorted({d.interface for d in f.defaults6},
                             key=lambda n: int(n[4:])))
    return True, ("L-NO-DEFAULT6 exception: interface-scoped link-local IPv6 default routes on "
                  f"tunnel interfaces {names} accepted (link-local addresses only; no effective "
                  "unscoped IPv6 default route; I2.8 finding P1)",)


def evaluate_recovery(f: Facts, cabling_confirmed: bool) -> Verdict:
    checks: list[tuple[str, bool, str]] = []
    own = [a for a in f.addresses.get(f.route_interface, ()) if a.ip in RECOVERY_NET]
    checks.append(("L-ROUTE-ONLINK", not f.route_via_gateway,
                   "route to 192.168.1.1 is on-link (no gateway)"))
    checks.append(("L-LINK-ACTIVE", f.active.get(f.route_interface) is not False,
                   "selected interface is not reported inactive"))
    checks.append(("L-ONE-ADDRESS", len(own) == 1 and own[0].network == RECOVERY_NET,
                   "selected interface has exactly one address in 192.168.1.0/24 (/24)"))
    addr_ok = (len(own) == 1 and own[0].ip != RECOVERY_DEVICE
               and not FACTORY_POOL[0] <= own[0].ip <= FACTORY_POOL[1])
    checks.append(("L-ADDRESS-RANGE", addr_ok,
                   "controller address is not .1 and not in the factory DHCP pool .100-.249"))
    others = [i for i, al in f.addresses.items() if i != f.route_interface
              and any(a.ip in RECOVERY_NET for a in al)]
    checks.append(("L-NO-SECOND-LINK", not others,
                   "no other interface has an address in 192.168.1.0/24"))
    checks.append(("L-NO-DEFAULT4", not any(r.destination is None for r in f.routes4
                                            if r.interface != "lo0"),
                   "no IPv4 default route"))
    ok6, notes = evaluate_default6(f)
    checks.append(("L-NO-DEFAULT6", ok6, "no usable IPv6 default route"))
    checks.append(("L-NO-HOME-ROUTES", not any(r.destination is not None
                                               and r.destination.overlaps(HOME_SPACE)
                                               for r in f.routes4),
                   "no route overlapping 10.0.0.0/8 (home networks)"))
    extra = [i for i, al in f.addresses.items() if i != f.route_interface
             and any(_real(a) for a in al)]
    checks.append(("L-ISOLATED", not extra,
                   "no other interface has a non-loopback, non-link-local IPv4 address"))
    checks.append(("L-CABLING", cabling_confirmed,
                   "owner confirmation of the cabling given (" + CABLING_STATEMENT + ")"))
    passed = all(ok for _, ok, _ in checks)
    return Verdict("recovery", passed, tuple(checks),
                   str(own[0]) if len(own) == 1 else None,
                   "owner-confirmed (not tool-verified)" if cabling_confirmed
                   else "NOT CONFIRMED by the owner", notes)


def evaluate_management(f: Facts, mgmt_net: ipaddress.IPv4Network,
                        device_addresses: tuple[ipaddress.IPv4Address, ...]) -> Verdict:
    checks: list[tuple[str, bool, str]] = []
    own = [a for a in f.addresses.get(f.route_interface, ()) if a.ip in mgmt_net]
    checks.append(("M-ROUTE-ONLINK", not f.route_via_gateway,
                   "route to the management address is on-link (no gateway)"))
    checks.append(("M-ONE-ADDRESS", len(own) == 1 and own[0].network == mgmt_net,
                   "selected interface has exactly one address in the management network"))
    checks.append(("M-NOT-DEVICE", len(own) == 1 and own[0].ip not in device_addresses,
                   "controller address is not a device address"))
    checks.append(("M-NO-RECOVERY-ADDR", not any(a.ip in RECOVERY_NET for al in f.addresses.values()
                                                 for a in al),
                   "no interface has an address in 192.168.1.0/24"))
    checks.append(("M-NO-RECOVERY-ROUTE", not any(r.destination is not None
                                                  and r.destination.overlaps(RECOVERY_NET)
                                                  for r in f.routes4),
                   "no route overlapping 192.168.1.0/24"))
    passed = all(ok for _, ok, _ in checks)
    return Verdict("management", passed, tuple(checks), str(own[0]) if len(own) == 1 else None,
                   "not applicable (management endpoint is NOT authorized for live use in I2)")
