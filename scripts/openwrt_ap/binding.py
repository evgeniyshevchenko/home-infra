"""Local binding of the approved S0 baseline to one device identity (I2-R8).

``~/.local/state/home-infra/<site>/<device>/baselines/S0.binding.json`` (0600) records:
- the digest of the approved baseline (``compare.baseline_digest(stages.APPROVED_S0)``);
- the SHA-256 of the trusted host key blob. It is a local file only, never printed by
  default and never in Git or review artifacts;
- identity facts (board name, release, revision, target) and the creation time.

- Only ``baseline bind`` creates it. That command mutates local state and needs explicit
  authorization (``--confirm``, terminal, summary and typed phrase).
- Read-only commands check it, and never create, repair or replace it.
- Missing: initial ``preflight``, ``observe`` and ``baseline propose`` work and report it as
  missing (I2-C2). ``validate``, ``plan`` and ``backup create`` refuse without it.

The binding is structural: it says that this device, identified by its host key, was
observed to match the approved structural baseline. It is not an exact copy of the device.
Excluded classes: hardware-specific options, credential values, runtime state, hardware
addresses, and unmanaged packages (compared by name only).
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from . import paths

BINDING_DIR = "baselines"
BINDING_FILE = "S0.binding.json"
CAP = 4096


class BindingError(Exception):
    def __init__(self, category: str) -> None:
        super().__init__(category)
        self.category = category


class BindingState(Enum):
    MISSING = "missing"
    VALID = "valid"
    MISMATCH = "mismatch"
    INCONSISTENT = "inconsistent"


@dataclass(frozen=True)
class BindingStatus:
    state: BindingState
    reason: str = ""

    def __repr__(self) -> str:
        return f"BindingStatus(state={self.state.value}, reason={self.reason})"


def host_key_digest(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()


def identity_facts(state) -> dict:
    b = state.board
    return {"board_name": b["board_name"], "version": b["version"], "revision": b["revision"],
            "target": b["target"]}


def _open(site: str, device: str, home: Path | None, create: bool) -> int | None:
    return paths.open_chain(home, paths.STATE_REL + (site, device, BINDING_DIR),
                            create=create, own_from=2)


def check(site: str, device: str, *, baseline_digest: str, host_key_blob: bytes,
          facts: dict | None, home: Path | None = None) -> BindingStatus:
    """Read-only check of the binding against the current approved digest and host key."""
    try:
        dfd = _open(site, device, home, create=False)
    except paths.PathSafetyError as exc:
        return BindingStatus(BindingState.INCONSISTENT, f"unsafe binding directory ({exc.category})")
    if dfd is None:
        return BindingStatus(BindingState.MISSING, "no local baseline binding")
    try:
        if paths.exists_at(dfd, BINDING_FILE + ".new"):
            return BindingStatus(BindingState.INCONSISTENT, "interrupted binding residue present")
        try:
            data = paths.read_private_at(dfd, BINDING_FILE, CAP)
        except paths.PathSafetyError as exc:
            return BindingStatus(BindingState.INCONSISTENT, f"unsafe binding file ({exc.category})")
        if data is None:
            return BindingStatus(BindingState.MISSING, "no local baseline binding")
        try:
            obj = json.loads(data.decode("ascii"))
        except (UnicodeDecodeError, ValueError):
            return BindingStatus(BindingState.INCONSISTENT, "binding file is not valid JSON")
        if not isinstance(obj, dict) or set(obj) != {"version", "baseline_digest",
                                                     "host_key_sha256", "identity", "created_at"}:
            return BindingStatus(BindingState.INCONSISTENT, "binding file has unexpected fields")
        if obj["baseline_digest"] != baseline_digest:
            return BindingStatus(BindingState.MISMATCH, "approved baseline changed since binding")
        if obj["host_key_sha256"] != host_key_digest(host_key_blob):
            return BindingStatus(BindingState.MISMATCH, "trusted host key differs from the bound one")
        if facts is not None and obj["identity"] != facts:
            return BindingStatus(BindingState.MISMATCH, "device identity facts differ from the binding")
        return BindingStatus(BindingState.VALID)
    finally:
        os.close(dfd)


def create(site: str, device: str, *, baseline_digest: str, host_key_blob: bytes, facts: dict,
           home: Path | None = None, now: str | None = None) -> None:
    """Mutating (explicitly authorized). Exclusive: an existing binding is never replaced."""
    record = json.dumps({"version": 1, "baseline_digest": baseline_digest,
                         "host_key_sha256": host_key_digest(host_key_blob), "identity": facts,
                         "created_at": now or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())},
                        sort_keys=True).encode("ascii") + b"\n"
    dfd = _open(site, device, home, create=True)
    try:
        if paths.exists_at(dfd, BINDING_FILE) or paths.exists_at(dfd, BINDING_FILE + ".new"):
            raise BindingError("a binding or binding residue already exists; never replaced")
        paths.write_new_at(dfd, BINDING_FILE + ".new", record)
        paths.publish_at(dfd, BINDING_FILE + ".new", BINDING_FILE)
    finally:
        os.close(dfd)
