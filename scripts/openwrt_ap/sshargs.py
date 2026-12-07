"""Pure construction of system OpenSSH argument vectors (I2). No process is started here.

Every invocation:
- uses the absolute client ``/usr/bin/ssh``, never a PATH lookup;
- uses ``-F /dev/null``, so no user or system ssh_config, ``Include``, ``Match``, aliases,
  ``SendEnv`` or proxies apply;
- verifies the host key strictly against the tool's dedicated ``known_hosts`` file using a
  fixed ``HostKeyAlias``. ``CheckHostIP`` is off, so the trusted identity survives the
  address change from the recovery to the management address;
- disables multiplexing, proxying, forwarding (``ForwardAgent=no`` in every profile),
  adding keys to an agent and local commands;
- agent access (I2.8 practical finding P2): only ``KEY_ONLY`` may use the owner's existing
  SSH agent (``IdentityAgent=SSH_AUTH_SOCK``, with ``SSH_AUTH_SOCK`` passed only in that
  profile's environment), and still only for the configured identity (``IdentitiesOnly``).
  ``PASSWORD_ENROLL`` and ``METHOD_PROBE`` stay agent-free (``IdentityAgent=none``). The tool
  never starts an agent, loads keys or asks for passphrases;
- uses an explicit port, user and IPv4 literal, with ``--`` before the destination;
- passes only a fixed remote command from ``transport.REMOTE_COMMANDS``.

Profiles:
- ``KEY_ONLY``: public key only, BatchMode; the configured identity, possibly provided by
  the existing agent when the private key is passphrase-protected.
- ``PASSWORD_ENROLL``: password only, on OpenSSH's own terminal prompt. Keyboard-interactive
  is disabled because Dropbear offers ``password`` and nothing more is needed.
- ``METHOD_PROBE``: no credential offered at all. The server's "Permission denied (...)"
  reply lists the methods it offers.
"""

from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass
from enum import Enum

SSH_BINARY = "/usr/bin/ssh"
SSH_PORT = 22
SSH_USER = "root"
CONNECT_TIMEOUT_S = 10
ALIAS_RE = re.compile(r"^[a-z0-9_]+(-failsafe)?\.[a-z]+_[0-9]{2}\.home-infra$")
ALGORITHMS = ("ssh-ed25519",)
# OpenSSH reads the agent socket from this environment variable (printed verbatim by -G).
AGENT_ENV = "SSH_AUTH_SOCK"


class Profile(Enum):
    KEY_ONLY = "key-only"
    PASSWORD_ENROLL = "password-enroll"
    METHOD_PROBE = "method-probe"


@dataclass(frozen=True)
class Target:
    address: str            # IPv4 literal of an approved endpoint
    alias: str              # HostKeyAlias
    algorithm: str          # pinned host key algorithm
    known_hosts: str        # absolute path of the tool known_hosts file

    def __post_init__(self) -> None:
        ipaddress.IPv4Address(self.address)  # raises on anything else
        if not ALIAS_RE.fullmatch(self.alias):
            raise ValueError("invalid host key alias")
        if self.algorithm not in ALGORITHMS:
            raise ValueError("unsupported host key algorithm")
        if not self.known_hosts.startswith("/") or "\n" in self.known_hosts:
            raise ValueError("known_hosts path must be absolute")


def alias_for(site: str, device: str, failsafe: bool = False) -> str:
    """D-I2-1: the HostKeyAlias is derived in code, e.g. xiaomi_01.wroclaw_01.home-infra."""
    alias = f"{device}{'-failsafe' if failsafe else ''}.{site}.home-infra"
    if not ALIAS_RE.fullmatch(alias):
        raise ValueError("invalid host key alias")
    return alias


def _common(target: Target) -> list[str]:
    return [
        "-F", "/dev/null", "-T", "-e", "none",
        "-o", f"ConnectTimeout={CONNECT_TIMEOUT_S}", "-o", "ConnectionAttempts=1",
        "-o", "ServerAliveInterval=5", "-o", "ServerAliveCountMax=2",
        "-o", "StrictHostKeyChecking=yes", "-o", f"UserKnownHostsFile={target.known_hosts}",
        "-o", "GlobalKnownHostsFile=/dev/null", "-o", f"HostKeyAlias={target.alias}",
        "-o", f"HostKeyAlgorithms={target.algorithm}", "-o", "CheckHostIP=no",
        "-o", "UpdateHostKeys=no", "-o", "VerifyHostKeyDNS=no", "-o", "KnownHostsCommand=none",
        "-o", "AddKeysToAgent=no",
        "-o", "HostbasedAuthentication=no", "-o", "GSSAPIAuthentication=no",
        "-o", "ControlMaster=no", "-o", "ControlPath=none", "-o", "ControlPersist=no",
        "-o", "ProxyCommand=none", "-o", "ProxyJump=none", "-o", "ForwardAgent=no",
        "-o", "ForwardX11=no", "-o", "ClearAllForwardings=yes", "-o", "Tunnel=no",
        "-o", "PermitLocalCommand=no", "-o", "RequestTTY=no", "-o", "CanonicalizeHostname=no",
        "-o", "LogLevel=ERROR",
    ]


def _profile(profile: Profile, identity: str | None) -> list[str]:
    if profile is Profile.KEY_ONLY:
        if not identity or not identity.startswith("/") or "\n" in identity:
            raise ValueError("key-only profile requires an absolute identity path")
        return ["-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes", "-o", f"IdentityFile={identity}",
                "-o", f"IdentityAgent={AGENT_ENV}",
                "-o", "PubkeyAuthentication=yes", "-o", "PasswordAuthentication=no",
                "-o", "KbdInteractiveAuthentication=no",
                "-o", "PreferredAuthentications=publickey", "-o", "NumberOfPasswordPrompts=0"]
    if identity is not None:
        raise ValueError("only the key-only profile uses an identity")
    if profile is Profile.PASSWORD_ENROLL:
        return ["-o", "BatchMode=no", "-o", "IdentitiesOnly=yes", "-o", "IdentityAgent=none",
                "-o", "PubkeyAuthentication=no",
                "-o", "PasswordAuthentication=yes", "-o", "KbdInteractiveAuthentication=no",
                "-o", "PreferredAuthentications=password", "-o", "NumberOfPasswordPrompts=1"]
    if profile is Profile.METHOD_PROBE:
        return ["-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes", "-o", "IdentityAgent=none",
                "-o", "PubkeyAuthentication=no",
                "-o", "PasswordAuthentication=no", "-o", "KbdInteractiveAuthentication=no",
                "-o", "NumberOfPasswordPrompts=0"]
    raise ValueError("unknown profile")


def build_argv(profile: Profile, target: Target, command: str | None,
               identity: str | None = None) -> tuple[str, ...]:
    """argv for one session. ``command`` must be a constant from transport.REMOTE_COMMANDS
    (identity-checked there); None runs no remote command (method probe)."""
    argv = [SSH_BINARY] + _common(target) + _profile(profile, identity)
    argv += ["-p", str(SSH_PORT), "-l", SSH_USER, "--", target.address]
    if command is not None:
        if not isinstance(command, str) or not command or "\x00" in command:
            raise ValueError("invalid remote command")
        argv.append(command)
    return tuple(argv)


def effective_config_argv(profile: Profile, target: Target, identity: str | None = None) -> tuple[str, ...]:
    """Same options with ``-G``: OpenSSH prints the effective configuration and exits
    without connecting."""
    argv = list(build_argv(profile, target, None, identity))
    argv.insert(1, "-G")
    return tuple(argv)


# Values the effective configuration must have (lower-case keys as printed by ssh -G).
_EXPECTED_COMMON = {
    "stricthostkeychecking": {"true", "yes"}, "globalknownhostsfile": {"/dev/null"},
    "checkhostip": {"no", "false"}, "updatehostkeys": {"no", "false"},
    "verifyhostkeydns": {"no", "false"}, "addkeystoagent": {"no", "false"},
    "controlmaster": {"no", "false"}, "controlpersist": {"no", "false"},
    "forwardagent": {"no", "false"}, "forwardx11": {"no", "false"},
    "clearallforwardings": {"yes", "true"}, "permitlocalcommand": {"no", "false"},
    "hostbasedauthentication": {"no", "false"}, "gssapiauthentication": {"no", "false"},
    "requesttty": {"no", "false"}, "tunnel": {"no", "false"}, "port": {str(SSH_PORT)},
    "user": {SSH_USER}, "escapechar": {"none"},
}
_EXPECTED_PROFILE = {
    Profile.KEY_ONLY: {"batchmode": {"yes", "true"}, "identitiesonly": {"yes", "true"},
                       "identityagent": {AGENT_ENV},
                       "pubkeyauthentication": {"yes", "true"},
                       "passwordauthentication": {"no", "false"},
                       "kbdinteractiveauthentication": {"no", "false"},
                       "preferredauthentications": {"publickey"}},
    Profile.PASSWORD_ENROLL: {"batchmode": {"no", "false"}, "pubkeyauthentication": {"no", "false"},
                              "identitiesonly": {"yes", "true"}, "identityagent": {"none"},
                              "passwordauthentication": {"yes", "true"},
                              "kbdinteractiveauthentication": {"no", "false"},
                              "preferredauthentications": {"password"}},
    Profile.METHOD_PROBE: {"batchmode": {"yes", "true"}, "pubkeyauthentication": {"no", "false"},
                           "identitiesonly": {"yes", "true"}, "identityagent": {"none"},
                           "passwordauthentication": {"no", "false"},
                           "kbdinteractiveauthentication": {"no", "false"}},
}
# Keys that must not appear at all (proxies, multiplexing paths, local commands, env).
_FORBIDDEN_KEYS = ("proxycommand", "proxyjump", "controlpath", "localcommand", "sendenv",
                   "setenv", "remotecommand", "include", "knownhostscommand")


def check_effective_config(text: str, profile: Profile, target: Target,
                           identity: str | None = None) -> tuple[str, ...]:
    """Return the list of violated settings (names only); empty means compliant."""
    seen: dict[str, list[str]] = {}
    for line in text.splitlines():
        parts = line.strip().split(None, 1)
        if len(parts) == 2:
            seen.setdefault(parts[0].lower(), []).append(parts[1])
    problems = []
    expected = dict(_EXPECTED_COMMON)
    expected.update(_EXPECTED_PROFILE[profile])
    expected["hostkeyalias"] = {target.alias}
    expected["hostkeyalgorithms"] = {target.algorithm}
    expected["userknownhostsfile"] = {target.known_hosts}
    expected["hostname"] = {target.address}
    if profile is Profile.KEY_ONLY:
        expected["identityfile"] = {identity}
    for key, allowed in sorted(expected.items()):
        values = seen.get(key)
        if not values or len(values) != 1 or values[0] not in allowed:
            problems.append(key)
    for key in _FORBIDDEN_KEYS:
        if key in seen and seen[key] != ["none"]:
            problems.append(key)
    return tuple(problems)


def ssh_env(home: str, agent_socket: str | None = None) -> dict[str, str]:
    """Scrubbed child environment: no askpass, display or inherited settings. The agent
    socket is added only when given (the transport passes it for ``KEY_ONLY`` only, after
    validating it); nothing else is inherited from the caller's environment."""
    if not home.startswith("/") or "\n" in home:
        raise ValueError("home must be absolute")
    env = {"PATH": "/usr/bin:/bin", "HOME": home, "LC_ALL": "C", "LANG": "C"}
    if agent_socket is not None:
        if not agent_socket.startswith("/") or "\n" in agent_socket or "\x00" in agent_socket:
            raise ValueError("agent socket path must be absolute")
        env[AGENT_ENV] = agent_socket
    return env
