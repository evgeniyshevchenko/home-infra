"""Local package staging manifest (I2.7, I2-R10). Local integrity only, never authenticity.

- ``package manifest --dir D --manifest M --confirm`` (mutating, local; typed phrase): records
  the name, size and SHA-256 of every ``*.apk`` file in D, plus the approved OpenWrt
  release and target. M is created exclusively (0600) and never overwritten.
- ``package verify --dir D --manifest M`` (read-only): requires an existing owner-created
  manifest and never creates one. It checks:
  - every manifest entry against the files;
  - no extra files, no symlinks, regular files only;
  - release and target equal the approved platform.

What PASS means: the files are the ones recorded when the manifest was created (local
integrity). It does not mean the packages are authentic, signed or compatible.
- Authenticity rests on the APK v3 chain: the signed repository index (``packages.adb``)
  verified by ``apk`` against ``/etc/apk/keys``, and the package hashes in that index.
- Whether ``apk`` verifies the payloads of local package files, and with which options, has
  not been established yet. ``--simulate`` is not assumed to verify payloads.
- Device-side verification is a separate, reviewed procedure (I2.8 or before I4).
  ``--allow-untrusted`` is forbidden.
- The manifest itself is not signed (I0 limitation). Anyone who can write the directory can
  also rewrite the manifest.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from pathlib import Path

PKG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,127}\.apk$")
FILE_CAP = 64 * 1024 * 1024
MANIFEST_CAP = 256 * 1024


class PackageError(Exception):
    def __init__(self, category: str) -> None:
        super().__init__(category)
        self.category = category


def _open_dir(path: Path) -> int:
    p = Path(path)
    if not p.is_absolute():
        raise PackageError("package directory must be an absolute path")
    try:
        fd = os.open(p, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError:
        raise PackageError("package directory missing, a symbolic link or unreadable") from None
    st = os.fstat(fd)
    if st.st_uid != os.geteuid() or st.st_mode & 0o022:
        os.close(fd)
        raise PackageError("package directory owner or mode unsafe")
    return fd


def _scan(path: Path) -> dict:
    dfd = _open_dir(path)
    try:
        dup = os.dup(dfd)
        names = sorted(os.listdir(dup))
        os.close(dup)
        files = {}
        for n in names:
            st = os.stat(n, dir_fd=dfd, follow_symlinks=False)
            if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode):
                raise PackageError("package directory contains a non-regular entry")
            if not PKG_RE.fullmatch(n):
                raise PackageError("package directory contains an unexpected file")
            fd = os.open(n, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=dfd)
            try:
                fst = os.fstat(fd)
                if not stat.S_ISREG(fst.st_mode) or fst.st_size > FILE_CAP:
                    raise PackageError("package file unexpected type or too large")
                h = hashlib.sha256()
                size = 0
                while chunk := os.read(fd, 1 << 20):
                    size += len(chunk)
                    if size > FILE_CAP:
                        raise PackageError("package file too large")
                    h.update(chunk)
            finally:
                os.close(fd)
            files[n] = {"size": size, "sha256": h.hexdigest()}
        if not files:
            raise PackageError("package directory is empty")
        return files
    finally:
        os.close(dfd)


def create_manifest(pkg_dir: Path, manifest: Path, *, release: str, target: str) -> int:
    files = _scan(pkg_dir)
    data = (json.dumps({"version": 1, "release": release, "target": target, "files": files,
                        "meaning": "local integrity only; not authenticity"},
                       sort_keys=True, indent=1) + "\n").encode("ascii")
    m = Path(manifest)
    if not m.is_absolute():
        raise PackageError("manifest path must be absolute")
    try:
        fd = os.open(m, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    except FileExistsError:
        raise PackageError("manifest exists; never overwritten") from None
    except OSError:
        raise PackageError("manifest cannot be created") from None
    try:
        os.write(fd, data)
        os.fsync(fd)
    finally:
        os.close(fd)
    return len(files)


def verify(pkg_dir: Path, manifest: Path, *, release: str, target: str) -> list[str]:
    """Return problems (fixed texts naming files only); empty = local integrity PASS."""
    m = Path(manifest)
    try:
        fd = os.open(m, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError:
        raise PackageError("manifest missing, a symbolic link or unreadable "
                           "(verify never creates one)") from None
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.geteuid() or st.st_mode & 0o022:
            raise PackageError("manifest type, owner or mode unsafe")
        raw = os.read(fd, MANIFEST_CAP + 1)
    finally:
        os.close(fd)
    if len(raw) > MANIFEST_CAP:
        raise PackageError("manifest too large")
    try:
        obj = json.loads(raw.decode("ascii"))
        files = obj["files"]
        if obj["version"] != 1 or not isinstance(files, dict):
            raise ValueError
    except (UnicodeDecodeError, ValueError, KeyError, TypeError):
        raise PackageError("manifest malformed") from None
    problems = []
    if obj.get("release") != release or obj.get("target") != target:
        problems.append("manifest release/target differs from the approved platform")
    actual = _scan(pkg_dir)
    for n in sorted(set(files) | set(actual)):
        if not PKG_RE.fullmatch(n):
            problems.append("manifest contains an invalid file name")
            continue
        if n not in actual:
            problems.append(f"missing file {n}")
        elif n not in files:
            problems.append(f"extra file {n}")
        elif actual[n] != files[n]:
            problems.append(f"size or SHA-256 differs: {n}")
    return problems
