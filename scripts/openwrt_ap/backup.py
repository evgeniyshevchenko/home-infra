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

Reported states, kept separate (I2.8 P5):
- transfer integrity: PASS when the size and SHA-256 of the received bytes equal what the
  device computed;
- archive readability: the received bytes are validated locally in memory (complete gzip
  stream with CRC, tar headers, member data bounds and end-of-archive zero blocks). Nothing
  is extracted and no member name or content is ever printed;
- listing coverage: required paths in the ``sysupgrade -l`` listing;
- archive membership: every listed and every required path is a regular-file member
  (additional members are allowed and only counted);
- restore: NOT TESTED (never claimed).

``/etc/sysupgrade.conf`` (I2.8 P5): on the factory S0 the file holds only comments, so
``sysupgrade -l`` omits it and the archive does not contain it. That omission is accepted only
when ALL of these hold: no stage marker; an exact structural match with the documented
expected S0 (layer 1) and the reference S0 shape (layer 2) on compared properties (no approved
baseline needed); the observed file is ``comments-only``; and a read-only re-read right after
the archive was created has the identical digest. Otherwise it stays required (fail closed).
With a stage marker present (S1+), it and every ``sysupgrade.include`` path of the model are
required. The device file is never modified.

A set whose coverage or validation fails is still written and kept (exit 10); a historical
record is never rewritten.

Remote cleanup happens only after the complete record has been written and fsynced. The
fixed removal script re-verifies the remote file's type, owner, size and digest before
``rm``. A complete, verified local set stays COMPLETE when remote cleanup fails or is
indeterminate. That is reported separately as "complete with failed/indeterminate remote
cleanup".
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import posixpath
import re
import tarfile
import time
import zlib
from dataclasses import dataclass, field
from pathlib import Path

from . import paths
from . import probes
from .remote_commands import BACKUP_ARCHIVE as REMOTE_ARCHIVE
from .observed import Observation, clean_state_reasons
from .transport import Kind, TransportError

ARCHIVE_CAP = 16 * 1024 * 1024
DECOMPRESSED_CAP = 64 * 1024 * 1024
MEMBER_CAP = 4096
NAME_CAP = 1024
RECORD_CAP = 64 * 1024
SYSUPGRADE_CONF = "/etc/sysupgrade.conf"
_BLOCK = 512
_HEX = re.compile(r"^[0-9a-f]{64}$")
_STEM = re.compile(r"^([a-z0-9_]+-config-[a-z0-9-]{1,32}-\d{8}T\d{6}Z)\.(tar\.gz|tar\.gz\.sha256|packages\.txt|"
                   r"packages\.txt\.sha256|complete\.json)(\.partial)?$")


_HOST_KEY = re.compile(r"^/etc/dropbear/dropbear_[a-z0-9]+_host_key$")


# --------------------------------------------------------------------------- archive validation

@dataclass(frozen=True)
class ArchiveCheck:
    """Local, in-memory archive validation. ``files`` (normalized regular-file member names)
    is used for membership only and is never printed."""

    readable: bool
    category: str                       # fixed text: "PASS" or a failure category
    member_count: int = 0
    files: frozenset = field(default=frozenset(), repr=False)


def _fail(category: str) -> ArchiveCheck:
    return ArchiveCheck(False, category)


def _decompress(data: bytes) -> bytes | ArchiveCheck:
    d = zlib.decompressobj(16 + zlib.MAX_WBITS)     # gzip wrapper: CRC32 and ISIZE checked
    out, total, buf = [], 0, data
    try:
        while buf:
            chunk = d.decompress(buf, 1024 * 1024)
            total += len(chunk)
            if total > DECOMPRESSED_CAP:
                return _fail("decompressed size above the cap")
            out.append(chunk)
            if d.eof:
                break
            buf = d.unconsumed_tail
        while not d.eof:                             # drain buffered output
            chunk = d.decompress(b"", 1024 * 1024)
            if not chunk:
                break
            total += len(chunk)
            if total > DECOMPRESSED_CAP:
                return _fail("decompressed size above the cap")
            out.append(chunk)
    except zlib.error:
        return _fail("gzip stream corrupt")
    if not d.eof:
        return _fail("gzip stream truncated")
    if d.unused_data:
        return _fail("data after the gzip stream (trailing data or a second member)")
    return b"".join(out)


def _safe_name(name: str) -> str | None:
    """Conventional relative name, normalized (leading ``./`` removed); None if unsafe."""
    if not name or len(name.encode("utf-8", "replace")) > NAME_CAP or "\\" in name or \
            any(not (0x20 < ord(c) < 0x7F) for c in name):
        return None
    while name.startswith("./"):
        name = name[2:]
    if not name or name.startswith("/") or posixpath.normpath(name) != name or \
            any(part in ("", ".", "..") for part in name.split("/")):
        return None
    return name


def validate_archive(data: bytes) -> ArchiveCheck:
    """Bounded validation of a ``sysupgrade -b`` tar.gz without extraction (I2.8 P5)."""
    raw = _decompress(data)
    if isinstance(raw, ArchiveCheck):
        return raw
    if len(raw) < 2 * _BLOCK or len(raw) % _BLOCK:
        return _fail("tar stream truncated or not block-aligned")
    try:
        tf = tarfile.open(fileobj=io.BytesIO(raw), mode="r:", errorlevel=2)
    except (tarfile.TarError, EOFError, ValueError):
        return _fail("tar headers unreadable")
    names: set[str] = set()
    files: set[str] = set()
    count, end = 0, 0
    try:
        while True:
            m = tf.next()                            # headers only; never extract
            if m is None:
                break
            count += 1
            if count > MEMBER_CAP:
                return _fail("too many archive members")
            name = _safe_name(m.name)
            if name is None:
                return _fail("unsafe member path")
            if not (m.isreg() or m.isdir() or m.issym()):
                return _fail("unsafe member type")
            if name in names:
                return _fail("duplicate member name (ambiguous)")
            names.add(name)
            if m.isreg():
                files.add(name)
            end = m.offset_data + (-(-m.size // _BLOCK) * _BLOCK if m.isreg() else 0)
            if end > len(raw):
                return _fail("member data truncated")
    except (tarfile.TarError, EOFError, ValueError, UnicodeError):
        return _fail("tar headers unreadable")
    finally:
        tf.close()
    # tarfile ends quietly at a truncated or invalid header; require the end-of-archive
    # marker explicitly: at least two zero blocks, and only zero bytes after the last member.
    tail = raw[end:]
    if len(tail) < 2 * _BLOCK or tail.count(0) != len(tail):
        return _fail("end-of-archive marker missing (truncated archive)")
    return ArchiveCheck(True, "PASS", count, frozenset(files))


# --------------------------------------------------------------------------- coverage

def s0_conf_exception(obs: Observation, model, reread_sha256: str | None) -> tuple[bool, str]:
    """Whether the omission of /etc/sysupgrade.conf is acceptable (factory S0 only)."""
    if model is None:
        return False, "no model"
    s = obs.state
    if s.marker is not None:
        return False, "stage marker present"
    if s.sysupgrade_class != "comments-only":
        return False, {"entries": "active entries present",
                       "ambiguous": "ambiguous content"}.get(s.sysupgrade_class,
                                                             "content not verified")
    if not s.sysupgrade_sha256 or reread_sha256 != s.sysupgrade_sha256:
        return False, "content changed or not re-read during the backup"
    from . import compare as cmp
    from . import stages as st
    if not cmp.compare_expected(s, model).matches:
        return False, "no exact match with the documented expected S0"
    spec = st.reference_s0_baseline(dict(model.platform.radios))
    if not cmp.compare_approved(s, spec, model).matches:
        return False, "no exact structural match with the reference S0 shape"
    return True, ""


def required_paths(obs: Observation, listed: tuple[str, ...], conf_exception: bool,
                   include: tuple[str, ...] = ()) -> tuple[str, ...]:
    """Required labels; each must be listed and be a regular-file archive member. A label
    with ``*`` (host key) is satisfied by any matching path."""
    req = [f"/etc/config/{p}" for p in probes.EXPORT_PACKAGES]
    req.append("/etc/dropbear/dropbear_*_host_key")
    if obs.state.authorized_keys is not None:
        req.append("/etc/dropbear/authorized_keys")
    if obs.state.marker is not None:
        req += list(include)
        req.append(SYSUPGRADE_CONF)
    elif SYSUPGRADE_CONF in listed or not conf_exception:
        req.append(SYSUPGRADE_CONF)
    return tuple(dict.fromkeys(req))


def _matches(label: str, path: str) -> bool:
    return bool(_HOST_KEY.fullmatch(path)) if "*" in label else path == label


def coverage_missing(listing: tuple[str, ...], required: tuple[str, ...] = ()) -> tuple[str, ...]:
    return tuple(r for r in required if not any(_matches(r, p) for p in listing))


def membership(check: ArchiveCheck, listed: tuple[str, ...],
               required: tuple[str, ...]) -> tuple[str, int, int]:
    """(fixed text, missing listed count, additional member count)."""
    if not check.readable:
        return "NOT VERIFIED (archive unreadable)", 0, 0
    as_member = lambda p: p.lstrip("/")  # noqa: E731
    missing_listed = sum(1 for p in listed if as_member(p) not in check.files)
    missing_req = [r for r in required
                   if not any(_matches(r, "/" + f) for f in check.files)]
    extra = check.member_count - sum(1 for p in set(listed) if as_member(p) in check.files)
    if missing_listed or missing_req:
        return ("FAILED (" + f"{missing_listed} listed paths not regular-file members"
                + (f"; required missing: {', '.join(missing_req)}" if missing_req else "")
                + ")"), missing_listed, extra
    return (f"PASS (all listed and required paths are regular-file members; {extra} "
            "additional members)"), 0, extra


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
    missing: tuple[str, ...] = ()   # required entries absent from the listing
    readability: str = "NOT VERIFIED"
    membership: str = "NOT VERIFIED"
    conf_note: str = ""

    @property
    def validation_failed(self) -> bool:
        return bool(self.missing) or not self.readability.startswith("PASS") or \
            not self.membership.startswith("PASS")

    @property
    def exit_code(self) -> int:
        code = {"removed": 0, "absent": 9, "mismatch": 10, "failed": 9,
                "indeterminate": 11}[self.cleanup]
        return 10 if code == 0 and self.validation_failed else code

    def lines(self) -> list[str]:
        return [f"backup set: {self.stem}",
                f"  status: {self.status.upper()}",
                f"  archive size: {self.size} bytes",
                "  transfer integrity: PASS (size and SHA-256 equal the device's values)",
                f"  archive readability: {self.readability}",
                f"  listing coverage: sysupgrade -l listing ({self.listing_count} paths); "
                "required entries "
                + ("all listed" if not self.missing else "MISSING: " + ", ".join(self.missing)),
                f"  archive membership: {self.membership}",
                f"  /etc/sysupgrade.conf: {self.conf_note}",
                "  restore: NOT TESTED",
                f"  remote temporary archive: {self.cleanup}"]


def _readability_text(check: ArchiveCheck) -> str:
    if check.readable:
        return (f"PASS (gzip stream complete and CRC-verified; tar headers and end-of-archive "
                f"verified; {check.member_count} members; nothing extracted)")
    return f"FAILED ({check.category})"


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


def _reread_conf(session) -> str | None:
    """Digest of a read-only re-read of /etc/sysupgrade.conf, or None (fail closed)."""
    try:
        r = session.run("sysupgrade_conf", stdout_cap=64 * 1024)
    except TransportError:
        return None
    return hashlib.sha256(r.stdout).hexdigest() if r.status == 0 else None


def create(session, obs: Observation, *, device: str, label: str = "manual",
           home: Path | None = None, now: float | None = None, model=None) -> BackupResult:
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
        exception, why = False, ""
        if SYSUPGRADE_CONF in listed:
            conf_note = "listed (required in the archive)"
        else:
            reread = _reread_conf(session) if obs.state.marker is None else None
            exception, why = s0_conf_exception(obs, model, reread)
            conf_note = ("not listed; S0 exception: verified comments-only, unchanged during "
                         "the backup, exact expected S0 structural match" if exception else
                         f"not listed; S0 exception not applicable ({why}): REQUIRED")
        include = tuple(model.sysupgrade_include) if model is not None else ()
        required = required_paths(obs, listed, exception, include)
        missing = coverage_missing(listed, required)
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
        check = validate_archive(data)
        member_text, _, _ = membership(check, listed, required)
        readability = _readability_text(check)
        pkgs = obs.state.packages_raw
        pkg_sha = hashlib.sha256(pkgs).hexdigest()
        _write_published(dfd, names[0], data)
        _write_published(dfd, names[1], f"{sha}  {names[0]}\n".encode("ascii"))
        _write_published(dfd, names[2], pkgs)
        _write_published(dfd, names[3], f"{pkg_sha}  {names[2]}\n".encode("ascii"))
        record = {"version": 2, "device": device, "stem": stem,
                  "files": {names[0]: {"size": size, "sha256": sha},
                            names[2]: {"size": len(pkgs), "sha256": pkg_sha}},
                  "transfer_integrity": "PASS", "archive_readability": readability,
                  "listing_coverage": f"sysupgrade -l listing ({listing} paths)",
                  "coverage_required_missing": list(missing),
                  "archive_membership": member_text,
                  "sysupgrade_conf": conf_note,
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
    return BackupResult(stem, status, cleanup, size, listing, missing, readability,
                        member_text, conf_note)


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
    readable = _fail("no archive in the record")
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
            if name.endswith(".tar.gz"):
                readable = validate_archive(data)
        # Read-only re-verification; the record (version 1 or 2) is never rewritten.
        return ("complete (local integrity verified; archive readability "
                + ("PASS (re-verified)" if readable.readable else f"FAILED ({readable.category})")
                + "; membership NOT RE-VERIFIED; restore NOT TESTED)")
    except (ValueError, KeyError, TypeError, AttributeError, paths.PathSafetyError):
        return "complete record unreadable"
