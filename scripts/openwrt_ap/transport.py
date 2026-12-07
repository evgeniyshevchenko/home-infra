"""SSH sessions over the runner, with fail-closed classification (I2, I2-R4, I2-C1).

Local execution outcome vs. remote status:
- ``runner.Result.remote_status()`` is consulted only when the local execution completed
  normally (outcome OK, child reaped). Every other outcome is classified from the local
  outcome alone and never interpreted as a remote exit status.
- Exit status 255 is OpenSSH's own failure status (connection, host key or authentication),
  never a remote command status. The remote commands used here never exit with 255.

Mutating commands (``remote_commands.MUTATING_COMMANDS``):
- Before the child is spawned, the module-level ``GUARD`` records that a remote mutation
  may have started. From then on, every non-success that does not prove the command never
  ran is INDETERMINATE (exit 11), including a KeyboardInterrupt (I2-C1).
- Failures that prove the remote command never ran are reported as such: spawn failure,
  host key rejection and authentication rejection.
- No persistent retry journal exists. A retry is a new invocation that performs the
  operation's fresh precondition checks again and needs explicit authorization again.

Trust revalidation: the trust store is validated before each connection and re-read after
it. A change means the identity used cannot be established (exit 6).
"""

from __future__ import annotations

import os
import re
import stat
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from . import remote_commands as rc
from . import sshargs, trust
from .runner import Outcome, Result

STDOUT_CAP = 1024 * 1024
STDERR_CAP = 16 * 1024
DEFAULT_TIMEOUT_S = 30.0
SSH_FAILURE = 255


class Kind(Enum):
    REFUSED = 3
    TRANSPORT = 5
    IDENTITY = 6
    AUTH = 8
    REMOTE = 9
    UNSAFE = 10
    INDETERMINATE = 11
    INTERRUPTED = 130


class TransportError(Exception):
    """Fixed, value-free category. ``kind.value`` is the CLI exit code."""

    def __init__(self, kind: Kind, category: str) -> None:
        super().__init__(category)
        self.kind = kind
        self.category = category


class MutationGuard:
    """Records whether a remote mutation may have started in this invocation (I2-C1)."""

    def __init__(self) -> None:
        self.started = False
        self.operation = ""

    def reset(self) -> None:
        self.started = False
        self.operation = ""

    def begin(self, operation: str) -> None:
        self.started = True
        self.operation = operation


GUARD = MutationGuard()


@dataclass(frozen=True)
class Endpoint:
    name: str        # "recovery" | "management"
    address: str

    def __post_init__(self) -> None:
        if self.name not in ("recovery", "management"):
            raise ValueError("unknown endpoint")


def endpoints(model) -> dict[str, Endpoint]:
    """Approved endpoints from the reviewed desired model (never from the command line)."""
    return {"recovery": Endpoint("recovery", str(model.provisioning.recovery_address)),
            "management": Endpoint("management", str(model.management_address))}


_HOSTKEY_PATTERNS = (b"Host key verification failed", b"REMOTE HOST IDENTIFICATION HAS CHANGED",
                     b"No ED25519 host key is known", b"host key is known for",
                     b"Host key for", b"no matching host key type")
_AUTH_PATTERN = re.compile(rb"Permission denied \(([a-z0-9,@.-]*)\)")
_TRANSPORT_PATTERNS = (b"Connection refused", b"Connection timed out", b"No route to host",
                       b"Network is unreachable", b"Operation timed out",
                       b"Connection closed", b"Connection reset", b"kex_exchange_identification")


def classify_ssh_failure(stderr: bytes) -> tuple[Kind, str]:
    """Classify an exit status of 255 from bounded stderr. Only fixed categories are
    returned; stderr itself is never printed."""
    if any(p in stderr for p in _HOSTKEY_PATTERNS):
        return Kind.IDENTITY, "host key verification failed (identity not established)"
    if _AUTH_PATTERN.search(stderr):
        return Kind.AUTH, "authentication rejected"
    if any(p in stderr for p in _TRANSPORT_PATTERNS):
        return Kind.TRANSPORT, "connection failed"
    return Kind.TRANSPORT, "ssh failed (unclassified)"


# Approved method identifiers (SSH authentication method names, RFC 4252, 4256, 4462). Only
# these are ever printed; any other token is withheld and refused (final review F2).
APPROVED_AUTH_METHODS = ("publickey", "password", "keyboard-interactive", "hostbased",
                         "gssapi-with-mic", "gssapi-keyex")


def offered_methods(stderr: bytes) -> tuple[str, ...] | None:
    """Offered methods from the denial line: None if unreadable. Raises UNSAFE (exit 10) if
    any token is not an approved method identifier; the token itself is never reported."""
    m = _AUTH_PATTERN.search(stderr)
    if m is None:
        return None
    methods = tuple(x for x in m.group(1).decode("ascii").split(",") if x)
    if not methods or len(methods) != len(set(methods)):
        return None
    if any(x not in APPROVED_AUTH_METHODS for x in methods):
        raise TransportError(Kind.UNSAFE, "server offered an unrecognized authentication method "
                                          "(name withheld); refused")
    return methods


@dataclass(frozen=True)
class Reply:
    status: int           # remote command exit status (never 255)
    stdout: bytes

    def __repr__(self) -> str:
        return f"Reply(status={self.status}, stdout_len={len(self.stdout)})"


# I2.8 finding P2: fixed diagnostics; the socket path, key material and ssh stderr are never
# included.
AGENT_REFUSED = ("SSH agent required for key-only access is not available (SSH_AUTH_SOCK "
                 "missing or not a valid user-owned socket); the tool never starts an agent "
                 "or loads keys: see docs/openwrt-ap-provisioning.md section 15 (manual ssh-add)")
AUTH_HINT_KEY_ONLY = ("authentication rejected: the configured administrative key was not "
                      "accepted or is not available from the SSH agent; if the key is "
                      "passphrase-protected, load it manually with ssh-add (docs section 15)")
_SUN_PATH_MAX = 103      # macOS sockaddr_un.sun_path is 104 bytes including the NUL


def agent_socket(environ) -> str:
    """Validated ``SSH_AUTH_SOCK`` for the KEY_ONLY profile: absolute, short enough for a
    Unix socket, a socket (not a symlink) owned by the current user, in a directory owned by
    the user or root that is not writable by group or other. Anything else refuses with a
    fixed, path-free diagnostic (exit 3).

    A valid socket does not prove that an agent listens there or that the configured key
    is loaded; that is decided only by the SSH authentication (AUTH_HINT_KEY_ONLY). The
    check is point-in-time: a same-user process could replace the socket before ssh starts
    (documented residual limitation)."""
    value = environ.get(sshargs.AGENT_ENV)
    try:
        if not isinstance(value, str) or not value.startswith("/") or any(
                c in value for c in "\n\x00") or len(value.encode()) > _SUN_PATH_MAX:
            raise ValueError
        st_ = os.lstat(value)
        if not stat.S_ISSOCK(st_.st_mode) or st_.st_uid != os.geteuid():
            raise ValueError
        parent = os.lstat(os.path.dirname(value))
        if not stat.S_ISDIR(parent.st_mode) or parent.st_uid not in (os.geteuid(), 0) or \
                parent.st_mode & 0o022:
            raise ValueError
    except (ValueError, OSError):
        raise TransportError(Kind.REFUSED, AGENT_REFUSED) from None
    return value


class Session:
    """One device, one endpoint, one trust record, one runner."""

    def __init__(self, *, site: str, device: str, endpoint: Endpoint, runner, home: Path,
                 identity: str | None = None, environ=None) -> None:
        self.site = site
        self.device = device
        self.endpoint = endpoint
        self.runner = runner
        self.home = Path(home)
        self.identity = identity
        self._trust = trust.require(site, device, self.home)
        self.target = sshargs.Target(address=endpoint.address,
                                     alias=self._trust.record.alias,
                                     algorithm=self._trust.record.algorithm,
                                     known_hosts=self._trust.known_hosts_path)
        self._environ = environ          # None: the process environment, read on use
        self._checked: set[sshargs.Profile] = set()

    # ------------------------------------------------------------------ helpers
    def _revalidate(self) -> None:
        status = trust.inspect(self.site, self.device, self.home)
        if (status.state is not trust.State.CONSISTENT
                or status.record.key_b64 != self._trust.record.key_b64
                or status.record.algorithm != self._trust.record.algorithm):
            raise TransportError(Kind.IDENTITY, "trust store changed during the session")

    def _env(self, profile: sshargs.Profile) -> dict[str, str]:
        """Child environment per profile (I2.8 finding P2): only KEY_ONLY gets the validated
        agent socket; PASSWORD_ENROLL and METHOD_PROBE stay agent-free."""
        if profile is sshargs.Profile.KEY_ONLY:
            environ = os.environ if self._environ is None else self._environ
            return sshargs.ssh_env(str(self.home), agent_socket(environ))
        return sshargs.ssh_env(str(self.home))

    def _identity_for(self, profile: sshargs.Profile) -> str | None:
        return self.identity if profile is sshargs.Profile.KEY_ONLY else None

    def check_config(self, profile: sshargs.Profile) -> None:
        """``ssh -G`` self-check of the effective configuration (no connection)."""
        if profile in self._checked:
            return
        argv = sshargs.effective_config_argv(profile, self.target, self._identity_for(profile))
        res: Result = self.runner.run(argv, env=self._env(profile), timeout_s=10.0,
                                      stdout_cap=64 * 1024, stderr_cap=STDERR_CAP)
        if res.outcome is Outcome.INTERRUPTED:
            raise KeyboardInterrupt
        if res.remote_status() != 0:
            raise TransportError(Kind.REFUSED, "ssh effective configuration could not be read")
        try:
            text = res.stdout.decode("ascii")
        except UnicodeDecodeError:
            raise TransportError(Kind.REFUSED, "ssh effective configuration unreadable") from None
        problems = sshargs.check_effective_config(text, profile, self.target,
                                                  self._identity_for(profile))
        if problems:
            raise TransportError(Kind.UNSAFE, "ssh effective configuration violates the policy: "
                                 + ", ".join(problems))
        self._checked.add(profile)

    # ------------------------------------------------------------------ run
    def run(self, key: str, *, profile: sshargs.Profile = sshargs.Profile.KEY_ONLY,
            stdin: bytes | None = None, timeout_s: float = DEFAULT_TIMEOUT_S,
            stdout_cap: int = STDOUT_CAP) -> Reply:
        if key not in rc.REMOTE_COMMANDS:
            raise ValueError("unknown remote command")
        mutating = key in rc.MUTATING_COMMANDS
        if profile is sshargs.Profile.METHOD_PROBE:
            raise ValueError("use probe_methods for the method probe")
        self.check_config(profile)
        trust.require(self.site, self.device, self.home)
        argv = sshargs.build_argv(profile, self.target, rc.REMOTE_COMMANDS[key],
                                  self._identity_for(profile))
        if mutating:
            GUARD.begin(key)
        res: Result = self.runner.run(argv, env=self._env(profile), timeout_s=timeout_s,
                                      stdout_cap=stdout_cap, stderr_cap=STDERR_CAP, stdin=stdin,
                                      interactive=profile is sshargs.Profile.PASSWORD_ENROLL)
        if mutating or GUARD.started:
            # F3: a remote mutation may already have run in this invocation. A trust-store
            # change detected now must not read as an ordinary identity failure (exit 6):
            # both the identity of the contacted host and the mutation outcome are uncertain.
            try:
                self._revalidate()
            except Exception:
                raise TransportError(Kind.INDETERMINATE,
                                     "trust store changed or unreadable after a remote mutation "
                                     "may have run; host identity and mutation outcome are "
                                     "both uncertain") from None
        else:
            self._revalidate()      # read-only: normal identity-failure semantics (exit 6)
        return self._classify(res, mutating, profile)

    @staticmethod
    def _classify(res: Result, mutating: bool,
                  profile: sshargs.Profile = sshargs.Profile.KEY_ONLY) -> Reply:
        if res.outcome is Outcome.SPAWN_FAILED:
            raise TransportError(Kind.TRANSPORT, "ssh client could not be started")
        status = res.remote_status()
        if status is None:
            # Local execution did not complete normally; never interpret exit_code.
            if mutating:
                raise TransportError(Kind.INDETERMINATE,
                                     f"remote mutation outcome unknown (local {res.outcome.value})")
            if res.outcome is Outcome.INTERRUPTED:
                raise KeyboardInterrupt
            if res.outcome is Outcome.OVERFLOW:
                raise TransportError(Kind.REMOTE, "remote output exceeded the limit")
            if res.outcome is Outcome.TIMEOUT:
                raise TransportError(Kind.TRANSPORT, "session timed out")
            raise TransportError(Kind.TRANSPORT, f"session failed (local {res.outcome.value})")
        if status == SSH_FAILURE:
            kind, category = classify_ssh_failure(res.stderr)
            if mutating and kind not in (Kind.IDENTITY, Kind.AUTH):
                # The connection may have failed after the remote command started.
                raise TransportError(Kind.INDETERMINATE,
                                     "remote mutation outcome unknown (connection failed)")
            if kind is Kind.AUTH and profile is sshargs.Profile.KEY_ONLY:
                category = AUTH_HINT_KEY_ONLY
            raise TransportError(kind, category)
        return Reply(status, res.stdout)

    def probe_methods(self) -> tuple[str, ...]:
        """METHOD_PROBE: no credential is offered. Returns the offered methods. A success
        without credentials is an unsafe server configuration (exit 10)."""
        profile = sshargs.Profile.METHOD_PROBE
        self.check_config(profile)
        argv = sshargs.build_argv(profile, self.target, rc.REMOTE_COMMANDS["noop"])
        res: Result = self.runner.run(argv, env=self._env(profile), timeout_s=DEFAULT_TIMEOUT_S,
                                      stdout_cap=4096, stderr_cap=STDERR_CAP)
        self._revalidate()
        status = res.remote_status()
        if status is None:
            if res.outcome is Outcome.INTERRUPTED:
                raise KeyboardInterrupt
            raise TransportError(Kind.TRANSPORT, f"session failed (local {res.outcome.value})")
        if status != SSH_FAILURE:
            raise TransportError(Kind.UNSAFE, "unsafe: server accepted no-credential authentication")
        kind, category = classify_ssh_failure(res.stderr)
        if kind is Kind.AUTH:
            methods = offered_methods(res.stderr)
            if methods is None:
                raise TransportError(Kind.REMOTE, "authentication methods unreadable")
            return methods
        raise TransportError(kind, category)
