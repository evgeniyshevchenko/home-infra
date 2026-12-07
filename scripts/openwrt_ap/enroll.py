"""Administrative public-key enrollment (I2-R5, I2-C3).

- The public key comes from ``<admin_identity>.pub`` (controller file). It is read only by
  an explicitly authorized ``enroll-key`` run. The private key is never opened.
- Exactly one line is accepted: ``ssh-ed25519 <base64> [comment]``. The blob is parsed
  strictly (string "ssh-ed25519", a 32-byte key, nothing after). The source comment is
  ignored and the source file is never modified.
- The enrollment line ``ssh-ed25519 <blob> home-infra-<site>`` is built in memory and sent
  on stdin to the fixed remote script ``remote_commands.enroll_script``.
- Outcome tokens from the script are mapped strictly. Anything unexpected after the commit
  point is INDETERMINATE: the original file is then never claimed to be unchanged.
"""

from __future__ import annotations

import os
import stat
from enum import Enum
from pathlib import Path

from . import trust

PUB_CAP = 4096


class EnrollError(Exception):
    def __init__(self, category: str) -> None:
        super().__init__(category)
        self.category = category


class EnrollOutcome(Enum):
    ADDED = ("added", 0, "key appended; authorized_keys replaced atomically and synced")
    ALREADY_PRESENT = ("already-present", 0, "key already present on an option-free line; "
                       "no change")
    RESIDUE = ("residue", 10, "a temporary enrollment file exists on the device; no change; "
               "inspect manually (never removed automatically)")
    BUSY = ("busy", 3, "another enrollment holds the device lock (or an interrupted one left "
            "it); no change")
    UNSUPPORTED = ("unsupported", 10, "authorized_keys holds lines with options or "
                   "unparsable content; no change")
    UNSAFE = ("unsafe", 10, "authorized_keys or its directory is a symlink, foreign-owned, "
              "not a regular file or group/other writable; no change")
    FAILED = ("failed", 9, "failed before the commit point; original authorized_keys "
              "untouched; temporary file removed")
    ENROLLED_UNVERIFIED = ("enrolled-unverified", 8, "replacement committed, but durability "
                           "(sync) or key-only access could not be confirmed")
    INDETERMINATE = ("indeterminate", 11, "outcome unknown; the commit point may have been "
                     "reached; the original file is NOT claimed unchanged")

    def __init__(self, label: str, exit_code: int, text: str) -> None:
        self.label = label
        self.exit_code = exit_code
        self.text = text


_PRE_COMMIT = {"ENROLL_PRESENT": EnrollOutcome.ALREADY_PRESENT,
               "ENROLL_RESIDUE": EnrollOutcome.RESIDUE, "ENROLL_BUSY": EnrollOutcome.BUSY,
               "ENROLL_UNSUPPORTED": EnrollOutcome.UNSUPPORTED,
               "ENROLL_UNSAFE": EnrollOutcome.UNSAFE, "ENROLL_FAILED": EnrollOutcome.FAILED}


def read_public_key(path: Path) -> bytes:
    """Read the owner's public key file: regular, owned by the user, not a symlink, small."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError:
        raise EnrollError("public key file missing, a symbolic link or unreadable") from None
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.geteuid() or st.st_mode & 0o022:
            raise EnrollError("public key file type, owner or mode unsafe")
        data = os.read(fd, PUB_CAP + 1)
        if len(data) > PUB_CAP:
            raise EnrollError("public key file too large")
        return data
    finally:
        os.close(fd)


def enrollment_line(pub: bytes, site_comment: str) -> tuple[str, bytes]:
    """Return (key base64, line bytes). Exactly one non-empty line is accepted."""
    try:
        text = pub.decode("ascii")
    except UnicodeDecodeError:
        raise EnrollError("public key is not ASCII") from None
    lines = [ln for ln in text.split("\n") if ln.strip()]
    if len(lines) != 1 or "\r" in text:
        raise EnrollError("public key file must contain exactly one line")
    fields = lines[0].split()
    if len(fields) not in (2, 3):
        raise EnrollError("public key line malformed (options are not accepted)")
    if fields[0] != "ssh-ed25519":
        raise EnrollError("only ssh-ed25519 administrative keys are supported")
    try:
        trust.decode_key("ssh-ed25519", fields[1])
    except trust.TrustError:
        raise EnrollError("public key blob malformed") from None
    if not site_comment.startswith("home-infra-") or not site_comment.replace("-", "").replace(
            "_", "").isalnum():
        raise EnrollError("invalid enrollment comment")
    return fields[1], f"ssh-ed25519 {fields[1]} {site_comment}\n".encode("ascii")


def interpret(stdout: bytes) -> EnrollOutcome:
    """Map the script's fixed output tokens. Unknown or extra output is never trusted."""
    try:
        tokens = stdout.decode("ascii").split()
    except UnicodeDecodeError:
        tokens = ["?"]
    if "ENROLL_COMMITTING" in tokens:
        rest = tokens[tokens.index("ENROLL_COMMITTING") + 1:]
        if tokens[:tokens.index("ENROLL_COMMITTING")]:
            return EnrollOutcome.INDETERMINATE
        if rest == ["ENROLL_ADDED"]:
            return EnrollOutcome.ADDED
        if rest == ["ENROLL_COMMITTED_SYNC_FAILED"]:
            return EnrollOutcome.ENROLLED_UNVERIFIED
        return EnrollOutcome.INDETERMINATE    # includes mv failure: not claimed unchanged
    if len(tokens) == 1 and tokens[0] in _PRE_COMMIT:
        return _PRE_COMMIT[tokens[0]]
    return EnrollOutcome.INDETERMINATE
