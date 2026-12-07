"""Bracketed read-only observation (I2.3, I2-R6).

Sequence:
1. Start bracket: boot_id, the ``uci changes`` output, ``/etc/ap-txn``, every managed
   ``uci export`` and the marker export.
2. Every other read-only probe.
3. End bracket: the same items again.

The bracket compares SHA-256 digests of the raw outputs. They are held only in memory for
this run and are never persisted or printed. Any difference makes the observation
INCONSISTENT (exit 9 for commands that need a consistent snapshot). This detects a reboot,
a committed configuration change or a change in pending changes between the brackets.

The result is a "stable observed snapshot, not atomic": a change that is made and reverted
entirely between the two brackets cannot be detected.

The deadline is 300 s overall (monotonic clock). Only commands from ``READ_ONLY_COMMANDS``
are used, and that is enforced here.
"""

from __future__ import annotations

import hashlib
import time

from . import probes
from . import remote_commands as rc
from .observed import Observation, ObservedState

DEADLINE_S = 300.0
BRACKET = ("boot", "uci_changes", "txn") + tuple(probes.EXPORT_KEYS.values()) + ("export_marker",)
BRACKET_LABEL = {"boot": "boot_id", "uci_changes": "pending changes", "txn": "transaction directory",
                 "export_marker": "stage marker",
                 **{v: f"uci export {k}" for k, v in probes.EXPORT_KEYS.items()}}
OTHER = ("board", "release", "config_list", "iface_dump", "carrier", "routes", "wireless_status",
         "services_enabled", "service_list", "listeners", "packages", "apk_meta", "sysctl",
         "firewall_runtime", "system_info", "clock", "sysupgrade_conf",
         "authorized_keys_count", "residue")


def _boot_id(raw: bytes) -> bytes:
    """Only the boot_id line takes part in the bracket (uptime changes by design)."""
    return raw.split(b"\n", 1)[0]


def observe(run, *, deadline_s: float = DEADLINE_S, clock=time.monotonic) -> Observation:
    """``run(key) -> bytes`` executes one read-only remote command and returns its stdout
    (raising on any failure)."""
    start = clock()

    def call(key: str) -> bytes:
        if key not in rc.READ_ONLY_COMMANDS:
            raise ValueError("observation uses read-only commands only")
        if clock() - start > deadline_s:
            raise probes.ObservationError("observation deadline exceeded")
        return run(key)

    first: dict[str, bytes] = {}
    raw: dict[str, bytes] = {}
    for key in BRACKET:
        data = call(key)
        raw[key] = data
        first[key] = hashlib.sha256(_boot_id(data) if key == "boot" else data).digest()
    for key in OTHER:
        raw[key] = call(key)
    changed = []
    for key in BRACKET:
        data = call(key)
        if hashlib.sha256(_boot_id(data) if key == "boot" else data).digest() != first[key]:
            changed.append(BRACKET_LABEL[key])
    first.clear()  # digests are not kept beyond the run

    boot_id, uptime = probes.boot(raw["boot"])
    state = ObservedState(
        board=probes.board(raw["board"]), release=probes.release(raw["release"]),
        boot_id=boot_id, uptime=uptime, config_names=probes.config_list(raw["config_list"]),
        pending_changes=probes.uci_changes(raw["uci_changes"]),
        exports={p: probes.export(raw[k], p) for p, k in probes.EXPORT_KEYS.items()},
        marker=probes.marker(raw["export_marker"]),
        interfaces=probes.interfaces(raw["iface_dump"]), carrier=probes.carrier(raw["carrier"]),
        routes=probes.routes(raw["routes"]), wireless=probes.wireless(raw["wireless_status"]),
        services_enabled=probes.services_enabled(raw["services_enabled"]),
        service_list=probes.service_list(raw["service_list"]),
        listeners=probes.listeners(raw["listeners"]), packages=probes.packages(raw["packages"]),
        apk=probes.apk_meta(raw["apk_meta"]), sysctl=probes.sysctl(raw["sysctl"]),
        firewall=probes.firewall_runtime(raw["firewall_runtime"]),
        system_info=probes.system_info(raw["system_info"]), txn=probes.txn(raw["txn"]),
        clock=probes.clock(raw["clock"]), sysupgrade=probes.sysupgrade_conf(raw["sysupgrade_conf"]),
        authorized_keys=probes.authorized_keys_count(raw["authorized_keys_count"]),
        residue=probes.residue(raw["residue"]), packages_raw=raw["packages"],
        sysupgrade_class=probes.sysupgrade_conf_class(raw["sysupgrade_conf"]),
        sysupgrade_sha256=hashlib.sha256(raw["sysupgrade_conf"]).hexdigest())
    if clock() - start > deadline_s:
        raise probes.ObservationError("observation deadline exceeded")
    return Observation(state=state, stable=not changed, changed=tuple(changed),
                       elapsed_s=clock() - start)


def session_runner(session):
    """Adapter: Session -> ``run(key) -> bytes``. A non-zero remote status is a remote error."""
    from .transport import Kind, TransportError

    def run(key: str) -> bytes:
        reply = session.run(key)
        if reply.status != 0:
            raise TransportError(Kind.REMOTE, "a read-only probe failed on the device")
        return reply.stdout
    return run
