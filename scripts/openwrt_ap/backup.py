"""Configuration backup of the device to the controller (I2.6, I2-R9, I2-C7).

Location: ``~/Downloads/<device>/config-backups/`` (0700; only this directory is
tool-owned). Sibling files, for example stock firmware backups, are never listed, opened or
modified.

A backup set ``<stem>`` consists of:
- ``<stem>.tar.gz`` and ``<stem>.tar.gz.sha256``: the ``sysupgrade -b`` archive;
- ``<stem>.packages.txt`` and ``<stem>.packages.txt.sha256``: the installed package list
  from the same observation;
- ``<stem>.complete.json``: written last; the set is complete only if this file exists and
  verifies.

Each file is first written exclusively as ``<name>.partial`` (0600, fsync) and then linked
to its final name, so a final name never holds partial content and nothing is ever
overwritten.

Reported states, kept separate:
- transfer integrity: PASS when the size and SHA-256 of the received bytes equal what the
  device computed;
- archive readability: NOT VERIFIED (the archive is never opened or extracted);
- coverage: from the ``sysupgrade -l`` listing only; archive membership is NOT VERIFIED;
- restore: NOT TESTED.

Remote cleanup happens only after the complete record has been written and fsynced. The
fixed removal script re-verifies the remote file's type, owner, size and digest before
``rm``. A complete, verified local set stays COMPLETE when remote cleanup fails or is
indeterminate. That is reported separately as "complete with failed/indeterminate remote
cleanup".
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path

from . import paths
from .remote_commands import BACKUP_ARCHIVE as REMOTE_ARCHIVE
from .observed import Observation, clean_state_reasons
from .transport import Kind, TransportError

ARCHIVE_CAP = 16 * 1024 * 1024
RECORD_CAP = 64 * 1024
_HEX = re.compile(r"^[0-9a-f]{64}$")
_STEM = re.compile(r"^([a-z0-9_]+-config-[a-z0-9-]{1,32}-\d{8}T\d{6}Z)\.(tar\.gz|tar\.gz\.sha256|packages\.txt|"
                   r"packages\.txt\.sha256|complete\.json)(\.partial)?$")


# Paths the sysupgrade listing must cover (I2 plan §9). /etc/sysctl.d/99-l2-ap.conf joins the
# set once the S1 file exists; at S0 it is not expected.
REQUIRED_COVERAGE = (("/etc/config/*", lambda p: p.startswith("/etc/config/")),
                     ("/etc/dropbear/*", lambda p: p.startswith("/etc/dropbear/")),
                     ("/etc/sysupgrade.conf", lambda p: p == "/etc/sysupgrade.conf"))


def coverage_missing(listing: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(label for label, test in REQUIRED_COVERAGE if not any(test(p) for p in listing))


class BackupError(Exception):
    def __init__(self, kind: Kind, category: str) -> None:
        super().__init__(category)
        self.kind = kind
        self.category = category


@dataclass(frozen=True)
class BackupResult:
    stem: str
    status: str          # "complete" | "complete with failed remote cleanup" | "... indeterminate ..."
    cleanup: str         # "removed" | "absent" | "mismatch" | "failed" | "indeterminate"
    size: int
    listing_count: int
    missing: tuple[str, ...] = ()   # required coverage entries absent from the listing

    @property
    def exit_code(self) -> int:
        code = {"removed": 0, "absent": 9, "mismatch": 10, "failed": 9,
                "indeterminate": 11}[self.cleanup]
        return 10 if code == 0 and self.missing else code

    def lines(self) -> list[str]:
        return [f"backup set: {self.stem}",
                f"  status: {self.status.upper()}",
                f"  archive size: {self.size} bytes",
                "  transfer integrity: PASS (size and SHA-256 equal the device's values)",
                "  archive readability: NOT VERIFIED (never opened or extracted)",
                f"  coverage: sysupgrade -l listing only ({self.listing_count} paths); "
                "archive membership NOT VERIFIED; required entries "
                + ("all listed" if not self.missing else "MISSING: " + ", ".join(self.missing)),
                "  restore: NOT TESTED",
                f"  remote temporary archive: {self.cleanup}"]


def stem_for(device: str, label: str, now: float | None = None) -> str:
    if not re.fullmatch(r"[a-z0-9-]{1,32}", label):
        raise BackupError(Kind.REFUSED, "invalid label")
    return f"{device}-config-{label}-" + time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(now))


def parse_create(stdout: bytes) -> tuple[int, str, tuple[str, ...]]:
    """(size, sha256, listed paths) from the create script, or a fixed failure. The listed
    paths are used for the coverage check only; they are never printed."""
    try:
        lines = stdout.decode("ascii").splitlines()
    except UnicodeDecodeError:
        raise BackupError(Kind.INDETERMINATE, "backup creation output unreadable") from None
    if lines in (["BACKUP_BUSY"], ["BACKUP_RESIDUE"]):
        raise BackupError(Kind.REFUSED, "remote backup lock or residue present; nothing created")
    if not lines or lines[-1] != "BACKUP_CREATED":
        if lines and lines[-1] == "BACKUP_FAILED":
            raise BackupError(Kind.REMOTE, "backup creation failed on the device; a remote "
                              "temporary archive may remain (check residue)")
        raise BackupError(Kind.INDETERMINATE, "backup creation outcome unknown")
    listing = [ln for ln in lines if ln.startswith("LIST ")]
    if len(lines) != len(listing) + 3 or not lines[-3].startswith("SIZE ") or \
            not lines[-2].startswith("SHA256 "):
        raise BackupError(Kind.INDETERMINATE, "backup creation output malformed")
    size_s, sha = lines[-3][5:], lines[-2][7:]
    if not re.fullmatch(r"\d{1,9}", size_s) or not _HEX.fullmatch(sha):
        raise BackupError(Kind.INDETERMINATE, "backup creation output malformed")
    return int(size_s), sha, tuple(ln[5:] for ln in listing)


def _write_published(dfd: int, name: str, data: bytes) -> None:
    paths.write_new_at(dfd, name + ".partial", data)
    paths.publish_at(dfd, name + ".partial", name)


def parse_stat(stdout: bytes):
    """"absent", "unsafe", (size, sha256) or None (unreadable)."""
    try:
        lines = stdout.decode("ascii").split()
    except UnicodeDecodeError:
        return None
    if lines == ["ABSENT"]:
        return "absent"
    if lines == ["UNSAFE"]:
        return "unsafe"
    if len(lines) == 4 and lines[0] == "SIZE" and lines[2] == "SHA256" and \
            re.fullmatch(r"\d{1,9}", lines[1]) and _HEX.fullmatch(lines[3]):
        return int(lines[1]), lines[3]
    return None


def remove_remote(session, sha: str, size: int) -> str:
    """Verified removal of the fixed remote archive: removed | absent | mismatch | failed |
    indeterminate."""
    try:
        r = session.run("backup_remove", stdin=f"{sha}\n{size}\n".encode("ascii"), timeout_s=60.0)
        token = r.stdout.decode("ascii", "replace").strip() if r.status == 0 else ""
        return {"REMOVED": "removed", "REMOVE_ABSENT": "absent", "REMOVE_MISMATCH": "mismatch",
                "REMOVE_FAILED": "failed"}.get(token, "indeterminate")
    except TransportError as exc:
        return "indeterminate" if exc.kind in (Kind.INDETERMINATE, Kind.INTERRUPTED) else "failed"


def create(session, obs: Observation, *, device: str, label: str = "manual",
           home: Path | None = None, now: float | None = None) -> BackupResult:
    reasons = clean_state_reasons(obs)
    if reasons:
        raise BackupError(Kind.REFUSED, "clean state required: " + "; ".join(reasons))
    stem = stem_for(device, label, now)
    names = [f"{stem}.tar.gz", f"{stem}.tar.gz.sha256", f"{stem}.packages.txt",
             f"{stem}.packages.txt.sha256", f"{stem}.complete.json"]
    dfd = paths.open_backup_dir(device, create=True, home=home)
    try:
        for n in names:
            if paths.exists_at(dfd, n) or paths.exists_at(dfd, n + ".partial"):
                raise BackupError(Kind.REFUSED, "a backup set with this name exists; nothing overwritten")
        try:
            reply = session.run("backup_create", timeout_s=180.0, stdout_cap=256 * 1024)
        except TransportError as exc:
            raise BackupError(exc.kind, exc.category) from None
        if reply.status != 0:
            raise BackupError(Kind.INDETERMINATE, "backup creation outcome unknown")
        size, sha, listed = parse_create(reply.stdout)
        listing = len(listed)
        missing = coverage_missing(listed)
        if size > ARCHIVE_CAP:
            raise BackupError(Kind.UNSAFE, "remote archive larger than the cap; left in place")
        try:
            data = session.run("backup_stream", timeout_s=180.0, stdout_cap=ARCHIVE_CAP).stdout
        except TransportError as exc:
            raise BackupError(exc.kind, "transfer failed; remote archive left in place; no local "
                              "set written") from None
        if len(data) != size or hashlib.sha256(data).hexdigest() != sha:
            raise BackupError(Kind.REMOTE, "transfer integrity FAILED; remote archive left in "
                              "place; no local set written")
        pkgs = obs.state.packages_raw
        pkg_sha = hashlib.sha256(pkgs).hexdigest()
        _write_published(dfd, names[0], data)
        _write_published(dfd, names[1], f"{sha}  {names[0]}\n".encode("ascii"))
        _write_published(dfd, names[2], pkgs)
        _write_published(dfd, names[3], f"{pkg_sha}  {names[2]}\n".encode("ascii"))
        record = {"version": 1, "device": device, "stem": stem,
                  "files": {names[0]: {"size": size, "sha256": sha},
                            names[2]: {"size": len(pkgs), "sha256": pkg_sha}},
                  "transfer_integrity": "PASS", "archive_readability": "NOT VERIFIED",
                  "coverage": f"sysupgrade -l listing only ({listing} paths); archive "
                              "membership NOT VERIFIED",
                  "coverage_required_missing": list(missing),
                  "restore": "NOT TESTED",
                  "remote_cleanup": "attempted after this record was written; reported by the command"}
        _write_published(dfd, names[4], (json.dumps(record, sort_keys=True, indent=1) + "\n")
                         .encode("ascii"))
    finally:
        os.close(dfd)
    # The local set is complete and fsynced. Remote cleanup failure never downgrades it.
    cleanup = remove_remote(session, sha, size)
    status = "complete" if cleanup == "removed" else (
        "complete with indeterminate remote cleanup" if cleanup == "indeterminate"
        else "complete with failed remote cleanup")
    return BackupResult(stem, status, cleanup, size, listing, missing)


def list_sets(device: str, home: Path | None = None) -> list[tuple[str, str]]:
    """Read-only: (stem, state) for every set in the backup directory. States: complete
    (verified), incomplete, complete record but integrity mismatch."""
    dfd = paths.open_backup_dir(device, create=False, home=home)
    if dfd is None:
        return []
    try:
        stems: dict[str, set] = {}
        unknown = 0
        for n in paths.list_names(dfd):
            mt = _STEM.match(n)
            if not mt:
                unknown += 1
                continue
            stems.setdefault(mt.group(1), set()).add(n)
        out = []
        for stem in sorted(stems):
            files = stems[stem]
            if any(f.endswith(".partial") for f in files) or f"{stem}.complete.json" not in files:
                out.append((stem, "incomplete"))
                continue
            out.append((stem, _verify_set(dfd, stem)))
        if unknown:
            out.append((f"<{unknown} other entries>", "not part of a backup set (ignored)"))
        return out
    finally:
        os.close(dfd)


def _verify_set(dfd: int, stem: str) -> str:
    try:
        rec = json.loads(paths.read_private_at(dfd, f"{stem}.complete.json", RECORD_CAP) or b"")
        for name, meta in rec["files"].items():
            data = paths.read_private_at(dfd, name, ARCHIVE_CAP)
            if data is None or len(data) != meta["size"] or \
                    hashlib.sha256(data).hexdigest() != meta["sha256"]:
                return "complete record but integrity MISMATCH"
            side = paths.read_private_at(dfd, name + ".sha256", 4096)
            if side != f"{meta['sha256']}  {name}\n".encode("ascii"):
                return "complete record but checksum file MISMATCH"
        return "complete (local integrity verified; readability NOT VERIFIED; restore NOT TESTED)"
    except (ValueError, KeyError, TypeError, AttributeError, paths.PathSafetyError):
        return "complete record unreadable"
