"""Tool-local host trust store (I2, I2-R3, I2-C4).

Layout in ``~/.local/state/home-infra/<site>/<device>/`` (0700):
- ``trust.json`` (0600): the authoritative record (alias, algorithm, base64 key blob,
  source and import time);
- ``known_hosts`` (0600): derived from the record, exactly one line
  ``<alias> <algorithm> <blob>``. Only OpenSSH reads it.

Consistency model (fail closed)
-------------------------------
A store is CONSISTENT only if:
- both files exist with mode 0600;
- both parse strictly and correspond (same alias, algorithm and blob);
- no residue of an import exists (``*.new`` files or ``trust-import.lock``).

Anything else is ABSENT (neither file nor residue) or INCONSISTENT. The tool never connects
with an inconsistent store, and read-only commands never repair, clean up or create
anything.

Import (mutating, explicitly authorized)
----------------------------------------
1. Take the cooperative lock: create ``trust-import.lock`` exclusively. If it exists, the
   import refuses; another import's lock is never removed.
2. Refuse unless the store is ABSENT. If it is CONSISTENT with the same key, report
   ALREADY_TRUSTED and write nothing. A different key is never replaced.
3. Write ``known_hosts.new`` and ``trust.json.new`` exclusively, fsync them, rename
   ``known_hosts.new`` and then ``trust.json.new`` into place, and fsync the directory.
4. Remove the lock only if it is still the inode this import created.

An interruption leaves residue that makes the store INCONSISTENT. Recovery is manual and
documented: the owner inspects the directory, removes the residue and the partial files,
and imports again.

Limitation: OpenSSH reads ``known_hosts`` itself. The store is validated before every
connection and re-validated afterwards. Revalidation is not proof that the identical key
was used during the connection. A same-user process could swap the file between the checks
and OpenSSH's read; that process already controls the user's account.
"""

from __future__ import annotations

import base64
import binascii
import fnmatch
import hashlib
import hmac
import json
import os
import stat
import time
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from . import paths
from .sshargs import ALGORITHMS, alias_for

TRUST_FILE = "trust.json"
KNOWN_HOSTS = "known_hosts"
LOCK = "trust-import.lock"
RESIDUE = ("known_hosts.new", "trust.json.new", LOCK)
SOURCE_CAP = 64 * 1024
RECORD_CAP = 4096


class TrustError(Exception):
    """Fixed, value-free category."""

    def __init__(self, category: str) -> None:
        super().__init__(category)
        self.category = category


# --------------------------------------------------------------------------- SSH key blobs

def _ssh_string(blob: bytes, pos: int) -> tuple[bytes, int]:
    if pos + 4 > len(blob):
        raise TrustError("malformed key blob")
    n = int.from_bytes(blob[pos:pos + 4], "big")
    if n > len(blob) - pos - 4:
        raise TrustError("malformed key blob")
    return blob[pos + 4:pos + 4 + n], pos + 4 + n


def decode_key(algorithm: str, b64: str) -> bytes:
    """Strictly decode and validate a public key blob. Only ssh-ed25519 is supported:
    string "ssh-ed25519", string of exactly 32 bytes, nothing after."""
    if algorithm not in ALGORITHMS:
        raise TrustError("unsupported key algorithm")
    try:
        blob = base64.b64decode(b64.encode("ascii"), validate=True)
    except (binascii.Error, UnicodeEncodeError, ValueError):
        raise TrustError("malformed key encoding") from None
    if base64.b64encode(blob).decode("ascii") != b64:
        raise TrustError("non-canonical key encoding")
    name, pos = _ssh_string(blob, 0)
    if name != algorithm.encode("ascii"):
        raise TrustError("key blob type differs from the declared algorithm")
    key, pos = _ssh_string(blob, pos)
    if len(key) != 32 or pos != len(blob):
        raise TrustError("malformed ed25519 key blob")
    return blob


def fingerprint(blob: bytes) -> str:
    return "SHA256:" + base64.b64encode(hashlib.sha256(blob).digest()).decode("ascii").rstrip("=")


# --------------------------------------------------------------------------- records

@dataclass(frozen=True)
class TrustRecord:
    alias: str
    algorithm: str
    key_b64: str
    source: str
    imported_at: str

    def __repr__(self) -> str:  # no key material in repr
        return f"TrustRecord(alias={self.alias}, algorithm={self.algorithm})"

    @property
    def blob(self) -> bytes:
        return decode_key(self.algorithm, self.key_b64)

    def known_hosts_line(self) -> bytes:
        return f"{self.alias} {self.algorithm} {self.key_b64}\n".encode("ascii")

    def to_json(self) -> bytes:
        return (json.dumps({"version": 1, "alias": self.alias, "algorithm": self.algorithm,
                            "key": self.key_b64, "source": self.source,
                            "imported_at": self.imported_at}, sort_keys=True) + "\n").encode("ascii")


class State(Enum):
    ABSENT = "absent"
    CONSISTENT = "consistent"
    INCONSISTENT = "inconsistent"


@dataclass(frozen=True)
class TrustStatus:
    state: State
    reason: str = ""
    record: TrustRecord | None = None
    known_hosts_path: str = ""

    def __repr__(self) -> str:
        return f"TrustStatus(state={self.state.value}, reason={self.reason})"


def _parse_record(data: bytes, alias: str) -> TrustRecord:
    try:
        obj = json.loads(data.decode("ascii"))
    except (UnicodeDecodeError, ValueError):
        raise TrustError("trust record is not valid JSON") from None
    if not isinstance(obj, dict) or set(obj) != {"version", "alias", "algorithm", "key",
                                                  "source", "imported_at"}:
        raise TrustError("trust record has unexpected fields")
    if obj["version"] != 1 or obj["alias"] != alias or obj["source"] != "owner-known_hosts":
        raise TrustError("trust record identity differs")
    if not all(isinstance(obj[k], str) for k in ("algorithm", "key", "imported_at")):
        raise TrustError("trust record has unexpected field types")
    rec = TrustRecord(alias, obj["algorithm"], obj["key"], obj["source"], obj["imported_at"])
    rec.blob  # validates algorithm and blob
    return rec


def inspect(site: str, device: str, home: Path | None = None) -> TrustStatus:
    """Read-only. Never creates, repairs or removes anything."""
    alias = alias_for(site, device)
    try:
        dfd = paths.open_state_dir(site, device, create=False, home=home)
    except paths.PathSafetyError as exc:
        return TrustStatus(State.INCONSISTENT, f"unsafe state directory ({exc.category})")
    if dfd is None:
        return TrustStatus(State.ABSENT, "no trust record")
    try:
        residue = [n for n in RESIDUE if paths.exists_at(dfd, n)]
        try:
            rec_bytes = paths.read_private_at(dfd, TRUST_FILE, RECORD_CAP)
            kh_bytes = paths.read_private_at(dfd, KNOWN_HOSTS, RECORD_CAP)
        except paths.PathSafetyError as exc:
            return TrustStatus(State.INCONSISTENT, f"unsafe trust file ({exc.category})")
        if residue:
            return TrustStatus(State.INCONSISTENT, "interrupted or concurrent import residue present")
        if rec_bytes is None and kh_bytes is None:
            return TrustStatus(State.ABSENT, "no trust record")
        if rec_bytes is None or kh_bytes is None:
            return TrustStatus(State.INCONSISTENT, "trust record incomplete")
        try:
            rec = _parse_record(rec_bytes, alias)
        except TrustError as exc:
            return TrustStatus(State.INCONSISTENT, exc.category)
        if kh_bytes != rec.known_hosts_line():
            return TrustStatus(State.INCONSISTENT, "known_hosts does not correspond to the trust record")
        kh_path = str(Path(os.path.realpath(paths.home_dir() if home is None else home))
                      .joinpath(*paths.STATE_REL, site, device, KNOWN_HOSTS))
        return TrustStatus(State.CONSISTENT, "", rec, kh_path)
    finally:
        os.close(dfd)


def require(site: str, device: str, home: Path | None = None) -> TrustStatus:
    status = inspect(site, device, home)
    if status.state is not State.CONSISTENT:
        raise TrustError(f"trust store {status.state.value}: {status.reason}")
    return status


# --------------------------------------------------------------------------- owner known_hosts

@dataclass(frozen=True)
class Candidate:
    algorithm: str
    key_b64: str

    def __repr__(self) -> str:
        return f"Candidate(algorithm={self.algorithm})"


def _host_matches(field: str, host: str) -> tuple[bool, bool]:
    """(exact match, ambiguous wildcard/negation match)."""
    if field.startswith("|1|"):
        parts = field.split("|")
        if len(parts) != 4:
            raise TrustError("malformed hashed host entry")
        try:
            salt = base64.b64decode(parts[2], validate=True)
            digest = base64.b64decode(parts[3], validate=True)
        except (binascii.Error, ValueError):
            raise TrustError("malformed hashed host entry") from None
        return hmac.compare_digest(hmac.new(salt, host.encode("ascii"), hashlib.sha1).digest(),
                                   digest), False
    exact = ambiguous = False
    for pattern in field.split(","):
        pat = pattern[1:] if pattern.startswith("!") else pattern
        if pat in (host, f"[{host}]:22"):
            if pattern.startswith("!"):
                ambiguous = True
            else:
                exact = True
        elif any(c in pat for c in "*?") and fnmatch.fnmatchcase(host, pat):
            ambiguous = True
    return exact, ambiguous


def candidates(data: bytes, host: str) -> tuple[tuple[Candidate, ...], int]:
    """Parse an owner known_hosts file; return supported candidates for ``host`` and the
    number of other-algorithm entries for it. Lines of other hosts are never reported."""
    try:
        text = data.decode("ascii")
    except UnicodeDecodeError:
        raise TrustError("known_hosts source is not ASCII") from None
    found: list[Candidate] = []
    others = 0
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        if s.startswith("@"):
            exact, ambiguous = _host_matches(s.split()[1] if len(s.split()) > 1 else "", host)
            if exact or ambiguous:
                raise TrustError("marker entry (@cert-authority/@revoked) for the host")
            continue
        fields = s.split()
        if len(fields) < 3:
            raise TrustError("malformed known_hosts line")
        exact, ambiguous = _host_matches(fields[0], host)
        if ambiguous:
            raise TrustError("wildcard or negated pattern matches the host")
        if not exact:
            continue
        if fields[1] not in ALGORITHMS:
            others += 1
            continue
        decode_key(fields[1], fields[2])
        cand = Candidate(fields[1], fields[2])
        if cand not in found:
            found.append(cand)
    return tuple(found), others


def read_owner_file(path: str) -> bytes:
    p = Path(path)
    if not p.is_absolute():
        raise TrustError("source path must be absolute")
    try:
        fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError:
        raise TrustError("source file missing, a symbolic link or unreadable") from None
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.geteuid() or st.st_mode & 0o022:
            raise TrustError("source file type, owner or mode unsafe")
        if st.st_size > SOURCE_CAP:
            raise TrustError("source file too large")
        data = os.read(fd, SOURCE_CAP + 1)
        if len(data) > SOURCE_CAP:
            raise TrustError("source file too large")
        return data
    finally:
        os.close(fd)


# --------------------------------------------------------------------------- import

class ImportResult(Enum):
    IMPORTED = "imported"
    ALREADY_TRUSTED = "already-trusted"


def import_key(site: str, device: str, cand: Candidate, *, home: Path | None = None,
               now: str | None = None) -> ImportResult:
    """Write the trust record. The caller has already obtained explicit owner confirmation."""
    alias = alias_for(site, device)
    record = TrustRecord(alias, cand.algorithm, cand.key_b64, "owner-known_hosts",
                         now or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    dfd = paths.open_state_dir(site, device, create=True, home=home)
    try:
        try:
            lfd = paths.create_exclusive_at(dfd, LOCK)
        except paths.PathSafetyError:
            raise TrustError("another trust import is in progress or was interrupted") from None
        lock_id = os.fstat(lfd)
        os.write(lfd, f"{os.getpid()}\n".encode("ascii"))
        os.fsync(lfd)
        os.close(lfd)
        try:
            status = inspect_locked(dfd, alias)
            if status.state is State.CONSISTENT:
                if (status.record.algorithm, status.record.key_b64) == (cand.algorithm, cand.key_b64):
                    return ImportResult.ALREADY_TRUSTED
                raise TrustError("a different key is already trusted; it is never replaced")
            if status.state is State.INCONSISTENT:
                raise TrustError(f"trust store inconsistent: {status.reason}")
            paths.write_new_at(dfd, "known_hosts.new", record.known_hosts_line())
            paths.write_new_at(dfd, "trust.json.new", record.to_json())
            paths.rename_at(dfd, "known_hosts.new", KNOWN_HOSTS)
            paths.rename_at(dfd, "trust.json.new", TRUST_FILE)
            return ImportResult.IMPORTED
        finally:
            try:
                st = os.stat(LOCK, dir_fd=dfd, follow_symlinks=False)
                if (st.st_dev, st.st_ino) == (lock_id.st_dev, lock_id.st_ino):
                    os.unlink(LOCK, dir_fd=dfd)
                    os.fsync(dfd)
            except FileNotFoundError:
                pass
    finally:
        os.close(dfd)


def inspect_locked(dfd: int, alias: str) -> TrustStatus:
    """Like ``inspect`` but under our own import lock (the lock itself is not residue)."""
    if any(paths.exists_at(dfd, n) for n in RESIDUE if n != LOCK):
        return TrustStatus(State.INCONSISTENT, "interrupted import residue present")
    rec_bytes = paths.read_private_at(dfd, TRUST_FILE, RECORD_CAP)
    kh_bytes = paths.read_private_at(dfd, KNOWN_HOSTS, RECORD_CAP)
    if rec_bytes is None and kh_bytes is None:
        return TrustStatus(State.ABSENT)
    if rec_bytes is None or kh_bytes is None:
        return TrustStatus(State.INCONSISTENT, "trust record incomplete")
    try:
        rec = _parse_record(rec_bytes, alias)
    except TrustError as exc:
        return TrustStatus(State.INCONSISTENT, exc.category)
    if kh_bytes != rec.known_hosts_line():
        return TrustStatus(State.INCONSISTENT, "known_hosts does not correspond to the trust record")
    return TrustStatus(State.CONSISTENT, "", rec)
