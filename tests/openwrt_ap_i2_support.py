"""Shared SYNTHETIC test support for the I2 tests (not a test module).

Everything here is synthetic: host keys, public keys, device outputs, routing tables and
interface lists are hand-written test data. Nothing was read from a real device, a real
key file or a real known_hosts file. The FakeRunner never starts a process.
"""

from __future__ import annotations

import atexit
import base64
import contextlib
import io
import json
import os
import shutil
import socket
import sys
from unittest import mock
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.openwrt_ap import __main__ as cli  # noqa: E402
from scripts.openwrt_ap import remote_commands as rc  # noqa: E402
from scripts.openwrt_ap import trust  # noqa: E402
from scripts.openwrt_ap.runner import Outcome, Result  # noqa: E402

FIXTURES = REPO_ROOT / "tests" / "fixtures" / "openwrt_ap"

# ------------------------------------------------------------------ synthetic SSH agent socket
# I2.8 finding P2: KEY_ONLY sessions require a valid SSH_AUTH_SOCK. Tests use a bound Unix
# socket in a private short-path directory. It is NOT an agent: nothing listens or answers,
# and no key is ever loaded. The real agent of the person running the tests is never used.
_AGENT: dict = {}


def agent_environ() -> dict:
    if "path" not in _AGENT:
        d = os.path.realpath(tempfile.mkdtemp(prefix="hia", dir="/tmp"))
        os.chmod(d, 0o700)
        path = os.path.join(d, "agent.sock")
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.bind(path)

        def cleanup():
            sock.close()
            shutil.rmtree(d, ignore_errors=True)
        atexit.register(cleanup)
        _AGENT.update(path=path, sock=sock)
    return {"SSH_AUTH_SOCK": _AGENT["path"]}


NO_AGENT: dict = {}
FAKE_SSH = FIXTURES / "fake_ssh.py"
# I2.8 P4: the reference S0 shape (reconstructed from owner-reported exports; synthetic
# replacements for withheld identifiers; not approved).
S0_EXPORT = FIXTURES / "s0_reference_uci_export.txt"
BASE = ["--site", "wroclaw_01", "--device", "xiaomi_01"]
S0_SYSUPGRADE_CONF = ("## This file contains files and directories that should\n"
                      "## be preserved during an upgrade.\n\n"
                      "# /etc/example.conf\n# /etc/openvpn/\n")
FAKE_SECRET = "Zz9SyntheticSecretValue77"   # synthetic marker for leak tests


def ed25519_blob(seed: int = 1) -> bytes:
    key = bytes((seed + i) % 256 for i in range(32))
    return (len(b"ssh-ed25519").to_bytes(4, "big") + b"ssh-ed25519"
            + (32).to_bytes(4, "big") + key)


def ed25519_b64(seed: int = 1) -> str:
    return base64.b64encode(ed25519_blob(seed)).decode("ascii")


@contextlib.contextmanager
def temp_home():
    """A temporary home directory (resolved; owned by the current user; mode 0700)."""
    d = tempfile.mkdtemp(prefix="home-infra-i2-")
    try:
        os.chmod(d, 0o700)
        yield Path(os.path.realpath(d))
    finally:
        shutil.rmtree(d, ignore_errors=True)


def install_trust(home: Path, seed: int = 1) -> None:
    trust.import_key("wroclaw_01", "xiaomi_01", trust.Candidate("ssh-ed25519", ed25519_b64(seed)),
                     home=home, now="2026-12-07T00:00:00Z")


def install_identity(home: Path, seed: int = 2) -> Path:
    """Synthetic identity files: the private one is an opaque placeholder (never opened by
    the tool); the public one is a synthetic ed25519 line."""
    ssh = home / ".ssh"
    ssh.mkdir(mode=0o700, exist_ok=True)
    priv = ssh / "home_infra_wroclaw_01"
    priv.write_text("SYNTHETIC PLACEHOLDER - NOT A KEY\n", encoding="ascii")
    os.chmod(priv, 0o600)
    pub = ssh / "home_infra_wroclaw_01.pub"
    pub.write_text(f"ssh-ed25519 {ed25519_b64(seed)} synthetic-comment\n", encoding="ascii")
    os.chmod(pub, 0o644)
    return priv


class Typist:
    """Stands in for the owner at the terminal: records the summary and phrase and "types"
    the phrase exactly (or a wrong one)."""

    def __init__(self, correct: bool = True) -> None:
        self.correct = correct
        self.prompts: list[tuple[list[str], str]] = []

    def __call__(self, summary, phrase) -> bool:
        self.prompts.append((list(summary), phrase))
        return self.correct


class NoTerminal(io.StringIO):
    """Stand-in stdin: never a TTY, always empty. The CLI never reaches the developer's real
    terminal, so ``confirm=None`` deterministically exercises the "no interactive terminal"
    refusal instead of waiting for input (test isolation)."""

    def isatty(self) -> bool:
        return False


def run_cli(argv, *, runner=None, home=None, repo_root=None, confirm=None, environ=None):
    """``environ`` None: a synthetic agent socket only (never the caller's environment).
    stdin is always replaced by ``NoTerminal``."""
    out, err = io.StringIO(), io.StringIO()
    environ = agent_environ() if environ is None else environ
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), \
            mock.patch("sys.stdin", NoTerminal()):
        code = cli.main(argv, repo_root=repo_root, runner=runner, home=home, confirm=confirm,
                        environ=environ)
    return code, out.getvalue(), err.getvalue()


def ok(stdout: bytes | str = b"", status: int = 0, stderr: bytes = b"") -> Result:
    if isinstance(stdout, str):
        stdout = stdout.encode("ascii")
    return Result(Outcome.OK, status, stdout, stderr, started=True, reaped=True)


# --------------------------------------------------------------------------- device outputs

def split_exports(text: str) -> dict[str, str]:
    out: dict[str, list[str]] = {}
    cur = None
    for line in text.splitlines():
        if line.startswith("package "):
            cur = line.split()[1]
            out[cur] = []
        if cur is not None:
            out[cur].append(line)
    return {k: "\n".join(v) + "\n" for k, v in out.items()}


BOARD = {"kernel": "6.12.0", "hostname": "OpenWrt", "system": "ARMv8 Processor rev 4",
         "model": "Xiaomi AX3600", "board_name": "xiaomi,ax3600", "rootfs_type": "squashfs",
         "release": {"distribution": "OpenWrt", "version": "25.12.6",
                     "revision": "r33311-981c978eff", "target": "qualcommax/ipq807x",
                     "description": "OpenWrt 25.12.6 r33311-981c978eff"}}


def device_outputs() -> dict[str, bytes]:
    """Synthetic S0 device: every read-only probe key -> stdout bytes."""
    exports = split_exports(S0_EXPORT.read_text(encoding="ascii"))
    d = {
        "noop": "",
        # METHOD_PROBE (no credentials): Dropbear at S0 offers publickey and password
        "probe": ok(b"", 255, b"root@192.168.1.1: Permission denied (publickey,password).\r\n"),
        "board": json.dumps(BOARD),
        "release": ("DISTRIB_ID='OpenWrt'\nDISTRIB_RELEASE='25.12.6'\n"
                    "DISTRIB_REVISION='r33311-981c978eff'\nDISTRIB_TARGET='qualcommax/ipq807x'\n"
                    "DISTRIB_ARCH='aarch64_cortex-a53'\nDISTRIB_DESCRIPTION='OpenWrt 25.12.6'\n"),
        "boot": "0f1e2d3c-4b5a-6978-8796-a5b4c3d2e1f0\n1234.56 2345.67\n",
        "config_list": "dhcp\ndropbear\nfirewall\nluci\nnetwork\nrpcd\nsystem\nucitrack\nuhttpd\nwireless\n",
        "uci_changes": "",
        "export_marker": "",
        "iface_dump": json.dumps({"interface": [
            {"interface": "lan", "up": True, "proto": "static",
             "ipv4-address": [{"address": "192.168.1.1", "mask": 24}]},
            {"interface": "loopback", "up": True, "proto": "static",
             "ipv4-address": [{"address": "127.0.0.1", "mask": 8}]},
            {"interface": "wan", "up": False, "proto": "dhcp"},
            {"interface": "wan6", "up": False, "proto": "dhcpv6"}]}),
        "carrier": "wan 0\nlan1 0\nlan2 1\nlan3 0\n",
        "routes": ("Iface\tDestination\tGateway \tFlags\tRefCnt\tUse\tMetric\tMask\t\tMTU\tWindow\tIRTT\n"
                   "br-lan\t0001A8C0\t00000000\t0001\t0\t0\t0\t00FFFFFF\t0\t0\t0\n---\n"
                   "fe800000000000000000000000000000 40 00000000000000000000000000000000 00 "
                   "00000000000000000000000000000000 00000100 00000001 00000000 00000001 br-lan\n"),
        # I2.8 P4 runtime shape: radios up and not disabled, zero interfaces (no active VAP)
        "wireless_status": json.dumps({r: {"up": True, "pending": False, "autostart": True,
                                           "disabled": False, "config": {}, "interfaces": []}
                                       for r in ("radio0", "radio1", "radio2")}),
        "services_enabled": "dnsmasq 1\nodhcpd 1\nuhttpd 1\ndropbear 1\nfirewall 1\nsysntpd 1\n",
        "service_list": json.dumps({"dropbear": {"instances": {"instance1": {
            "running": True, "pid": 1001, "command": ["/usr/sbin/dropbear", "-F"]}}},
            "dnsmasq": {"instances": {"cfg01411c": {"running": True, "pid": 1002}}}}),
        "listeners": ("  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode\n"
                      "   0: 0101A8C0:0016 00000000:0000 0A 00000000:00000000 00:00000000 00000000     0        0 1 1 0 100 0 0 10 0\n"
                      "---\n"
                      "  sl  local_address                         remote_address                        st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode\n"),
        "packages": ("dropbear-2025.88-r1 aarch64_cortex-a53 {dropbear} (MIT) [installed]\n"
                     "firewall4-2025.01.01~abcdef12-r1 aarch64_cortex-a53 {firewall4} (ISC) [installed]\n"
                     "busybox-1.37.0-r5 aarch64_cortex-a53 {busybox} (GPL-2.0) [installed]\n"),
        "apk_meta": ("apk-tools 3.0.2, compiled for aarch64_cortex-a53.\n---\nopenwrt-release.pem\n---\n"
                     "https://downloads.openwrt.org/releases/25.12.6/targets/qualcommax/ipq807x/packages/packages.adb\n"),
        "sysctl": "1\n0\n0\n---\n10-default.conf\n11-br-netfilter.conf\n",
        "firewall_runtime": json.dumps({"nftables": [
            {"metainfo": {"version": "1.1.1", "json_schema_version": 1}},
            {"table": {"family": "inet", "name": "fw4", "handle": 1}},
            {"chain": {"family": "inet", "table": "fw4", "name": "input", "handle": 1}},
            {"rule": {"family": "inet", "table": "fw4", "chain": "input", "handle": 2, "expr": []}}]}),
        "system_info": json.dumps({"localtime": 1796000000, "uptime": 1234, "load": [0, 0, 0],
                                   "memory": {"total": 1, "free": 1}}),
        "txn": "absent\n",
        "clock": "1796000000\n",
        # I2.8 P5: the real factory S0 content (comments only; 128 bytes)
        "sysupgrade_conf": S0_SYSUPGRADE_CONF,
        "authorized_keys_count": "absent\n",
        "residue": "".join(f"{p} 0\n" for p in (f"{rc.DROPBEAR_DIR}/authorized_keys.home-infra.tmp",
                                                 rc.ENROLL_LOCK, rc.BACKUP_ARCHIVE, rc.BACKUP_LOCK)),
    }
    for pkg, text in exports.items():
        d[f"export_{pkg}"] = text
    return {k: (v.encode("ascii") if isinstance(v, str) else v) for k, v in d.items()}


# --------------------------------------------------------------------------- synthetic archives

# I2.8 P5: the paths a factory-S0 sysupgrade listing must cover (synthetic subset of the real
# 37-path listing; sysupgrade.conf is omitted on S0 because it holds only comments).
S0_LISTING = ("/etc/config/dhcp", "/etc/config/dropbear", "/etc/config/firewall",
              "/etc/config/network", "/etc/config/system", "/etc/config/wireless",
              "/etc/dropbear/dropbear_ed25519_host_key", "/etc/group", "/etc/passwd")


def tar_bytes(files, *, dirs=(), symlinks=(), raw_names=False) -> bytes:
    """Uncompressed SYNTHETIC tar. ``files`` maps member name -> content (a list of pairs is
    accepted for duplicate names)."""
    import io as _io
    import tarfile as _tarfile
    buf = _io.BytesIO()
    with _tarfile.open(fileobj=buf, mode="w", format=_tarfile.USTAR_FORMAT) as tf:
        for d in dirs:
            ti = _tarfile.TarInfo(d)
            ti.type = _tarfile.DIRTYPE
            ti.mode = 0o755
            tf.addfile(ti)
        for name, data in (files.items() if isinstance(files, dict) else files):
            ti = _tarfile.TarInfo(name)
            ti.size = len(data)
            ti.mode = 0o600
            tf.addfile(ti, _io.BytesIO(data))
        for name, target in symlinks:
            ti = _tarfile.TarInfo(name)
            ti.type = _tarfile.SYMTYPE
            ti.linkname = target
            tf.addfile(ti)
    return buf.getvalue()


def archive_bytes(listing=S0_LISTING, extra=(), content=b"synthetic\n") -> bytes:
    """SYNTHETIC sysupgrade-style tar.gz holding every listed path (relative) plus extras."""
    import gzip as _gzip
    files = {p.lstrip("/"): content for p in listing}
    files.update({p: content for p in extra})
    return _gzip.compress(tar_bytes(files), mtime=0)


def created_reply(data: bytes, listing=S0_LISTING) -> bytes:
    import hashlib as _hashlib
    return ("".join(f"LIST {p}\n" for p in listing)
            + f"SIZE {len(data)}\nSHA256 {_hashlib.sha256(data).hexdigest()}\n"
              "BACKUP_CREATED\n").encode()


# --------------------------------------------------------------------------- local facts

ROUTE_GET_RECOVERY = (b"   route to: 192.168.1.1\ndestination: 192.168.1.0\n       mask: 255.255.255.0\n"
                      b"  interface: en0\n      flags: <UP,DONE,CLONING>\n")
NETSTAT4_ISOLATED = (b"Routing tables\n\nInternet:\nDestination        Gateway            Flags"
                     b"               Netif Expire\n127                127.0.0.1          UCS"
                     b"                   lo0\n127.0.0.1          127.0.0.1          UH"
                     b"                    lo0\n192.168.1          link#9             UCS"
                     b"                   en0      !\n192.168.1.10/32    link#9             UCS"
                     b"                   en0      !\n224.0.0/4          link#9             UmCS"
                     b"                  en0      !\n")
NETSTAT6_ISOLATED = (b"Routing tables\n\nInternet6:\nDestination                             Gateway"
                     b"                                 Flags               Netif Expire\n"
                     b"::1                                     ::1                                     UHL"
                     b"                   lo0\n")
# I2.8 topology (F1): the MacBook has no Ethernet adapter; its Wi-Fi interface en0 (joined to
# hap Zeon-Lab) carries the static recovery address. bridge0 (Thunderbolt) is idle.
IFCONFIG_ISOLATED = (b"lo0: flags=8049<UP,LOOPBACK,RUNNING,MULTICAST> mtu 16384\n"
                     b"\tinet 127.0.0.1 netmask 0xff000000\n"
                     b"en0: flags=8863<UP,BROADCAST,SMART,RUNNING,SIMPLEX,MULTICAST> mtu 1500\n"
                     b"\tinet 192.168.1.10 netmask 0xffffff00 broadcast 192.168.1.255\n"
                     b"\tmedia: autoselect\n\tstatus: active\n"
                     b"bridge0: flags=8822<BROADCAST,SMART,SIMPLEX,MULTICAST> mtu 1500\n"
                     b"\tstatus: inactive\n")


# `route -n get -inet6 default` on macOS without an effective IPv6 default route: exit 1,
# "not in table" on stderr (owner-reported, I2.8 finding P1).
ROUTE6_NOT_IN_TABLE = Result(Outcome.OK, 1, b"", b"route: writing to routing socket: not in table\n",
                             True, True)
ROUTE6_PRESENT = (b"   route to: default\ndestination: default\n       mask: default\n"
                  b"    gateway: fe80::1%en0\n  interface: en0\n      flags: <UP,GATEWAY,DONE>\n")

# I2.8 finding P1, observed macOS format (synthetic link-local suffixes): eight
# interface-scoped tunnel defaults with IPv6 disabled on Wi-Fi.
NETSTAT6_P1 = NETSTAT6_ISOLATED + b"".join(
    f"default                                 fe80::%utun{i}                           "
    f"UGcIg               utun{i}\n".encode() for i in range(8))
IFCONFIG_P1 = IFCONFIG_ISOLATED + b"".join(
    (f"utun{i}: flags=8051<UP,POINTOPOINT,RUNNING,MULTICAST> mtu 1380\n"
     f"\tinet6 fe80::{i + 1:x}:ab:cd:ef%utun{i} prefixlen 64 scopeid 0x{i + 16:x} \n"
     f"\tnd6 options=201<PERFORMNUD,DAD>\n").encode() for i in range(8))


def local_facts(route=ROUTE_GET_RECOVERY, net4=NETSTAT4_ISOLATED, net6=NETSTAT6_ISOLATED,
                ifc=IFCONFIG_ISOLATED, route6=ROUTE6_NOT_IN_TABLE) -> dict:
    return {"/sbin/route": route, "/usr/sbin/netstat inet": net4,
            "/usr/sbin/netstat inet6": net6, "/sbin/ifconfig": ifc,
            "/sbin/route inet6": route6}


# --------------------------------------------------------------------------- fake runner

_COMMAND_KEYS = {v: k for k, v in rc.REMOTE_COMMANDS.items()}


def simulated_ssh_g(argv) -> bytes:
    """Imitates ``ssh -G`` output for the options in argv (lower-case keys)."""
    lines = []
    args = list(argv[1:])
    i = 0
    seen = {}
    while i < len(args):
        a = args[i]
        if a == "-o":
            k, v = args[i + 1].split("=", 1)
            seen[k.lower()] = v.lower() if v.lower() in ("yes", "no") else v
            i += 2
        elif a in ("-p", "-l", "-F", "-e"):
            seen[{"-p": "port", "-l": "user", "-F": "_f", "-e": "escapechar"}[a]] = args[i + 1]
            i += 2
        elif a == "--":
            seen["hostname"] = args[i + 1]
            break
        else:
            i += 1
    for k, v in seen.items():
        if k.startswith("_") or (k in ("proxycommand", "proxyjump", "controlpath",
                                       "knownhostscommand") and v == "none"):
            continue
        lines.append(f"{k} {v}")
    return ("\n".join(lines) + "\n").encode("ascii")


class FakeRunner:
    """Answers runner calls from synthetic data. ``responses`` maps a remote command key to
    bytes, a Result or a callable(n, stdin) -> bytes | Result (n = call count for the key)."""

    def __init__(self, responses=None, local=None, ssh_g=None) -> None:
        self.responses = dict(device_outputs())
        self.responses.update(responses or {})
        self.local = local if local is not None else local_facts()
        self.ssh_g = ssh_g or simulated_ssh_g
        self.calls: list[tuple] = []
        self.counts: dict[str, int] = {}

    def keys(self) -> list[str]:
        return [c[0] for c in self.calls]

    def run(self, argv, *, env, timeout_s, stdout_cap, stderr_cap, stdin=None,
            interactive=False, **_kw) -> Result:
        argv = tuple(argv)
        if argv[0] == "/usr/bin/ssh" and "-G" in argv:
            self.calls.append(("ssh-G", argv, env, interactive))
            return ok(self.ssh_g(argv))
        if argv[0] == "/usr/bin/ssh":
            key = _COMMAND_KEYS.get(argv[-1])
            if key is None:
                raise AssertionError("unexpected remote command")
            if "PubkeyAuthentication=no" in argv and "PasswordAuthentication=no" in argv:
                key = "probe"   # METHOD_PROBE session: answered separately from key-only runs
            self.calls.append((key, argv, stdin, interactive, dict(env)))
            n = self.counts[key] = self.counts.get(key, 0) + 1
            r = self.responses.get(key)
            if callable(r):
                r = r(n, stdin)
            if r is None:
                raise AssertionError(f"no synthetic response for {key}")
            return r if isinstance(r, Result) else ok(r)
        name = argv[0] + ((" " + argv[-1]) if argv[0] == "/usr/sbin/netstat" else "")
        if argv[0] == "/sbin/route" and "-inet6" in argv:
            name = "/sbin/route inet6"
        self.calls.append((name, argv, stdin, interactive))
        if name not in self.local:
            raise AssertionError("unexpected local command")
        v = self.local[name]
        return v if isinstance(v, Result) else ok(v)
