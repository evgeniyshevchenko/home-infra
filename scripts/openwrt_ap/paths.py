"""Local controller state and backup paths with fail-closed safety checks (I2, I2-R3).

Trusted ancestor boundary
-------------------------
The boundary is the user's home directory (from the password database, not ``$HOME``).

- Ancestors *above* home (``/``, ``/Users``) are system-owned. They must be directories,
  owned by root or by the effective user, and not writable by group or other.
- Home and every component below it must be directories owned by the effective user and
  not writable by group or other. They must not be symbolic links.
- Leaf directories created by the tool (``home-infra``, ``<site>``, ``<device>``,
  ``config-backups``) must have mode exactly 0700.

Race handling
-------------
All access below home is directory-relative:
- each component is opened with ``O_DIRECTORY | O_NOFOLLOW`` relative to its parent
  descriptor and checked with ``fstat`` on the opened descriptor;
- files are opened with ``O_NOFOLLOW`` and created with ``O_CREAT | O_EXCL``;
- renames, links and unlinks use directory descriptors.

Residual limitation: another process running as the same user can still change files
between two operations. That process already has full control of the user's files, so this
module does not defend against it.

Nothing here repairs, chmods, chowns or deletes existing paths.
"""

from __future__ import annotations

import os
import pwd
import stat
from pathlib import Path

STATE_REL = (".local", "state", "home-infra")
OWN_DIR_MODE = 0o700
FILE_MODE = 0o600
_DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC


class PathSafetyError(Exception):
    """Unsafe or unexpected local path. ``category`` is a fixed, value-free string."""

    def __init__(self, category: str) -> None:
        super().__init__(category)
        self.category = category


def home_dir() -> Path:
    return Path(pwd.getpwuid(os.geteuid()).pw_dir)


def _check_ancestors(home: Path) -> None:
    euid = os.geteuid()
    for anc in home.parents:
        st = os.lstat(anc)
        if not stat.S_ISDIR(st.st_mode):
            raise PathSafetyError("ancestor of the home directory is not a directory")
        if st.st_uid not in (0, euid):
            raise PathSafetyError("ancestor of the home directory has an unexpected owner")
        if st.st_mode & 0o022:
            raise PathSafetyError("ancestor of the home directory is group/other writable")


def _check_owned_dir(fd: int, exact_mode: bool) -> None:
    st = os.fstat(fd)
    if not stat.S_ISDIR(st.st_mode):
        raise PathSafetyError("path component is not a directory")
    if st.st_uid != os.geteuid():
        raise PathSafetyError("directory is not owned by the current user")
    mode = stat.S_IMODE(st.st_mode)
    if exact_mode and mode != OWN_DIR_MODE:
        raise PathSafetyError("directory mode is not 0700")
    if mode & 0o022:
        raise PathSafetyError("directory is group/other writable")


def open_home(home: Path | None = None) -> int:
    home = Path(home or home_dir())
    if not home.is_absolute():
        raise PathSafetyError("home directory is not absolute")
    real = Path(os.path.realpath(home))
    _check_ancestors(real)
    try:
        fd = os.open(real, _DIR_FLAGS)
    except OSError:
        raise PathSafetyError("home directory cannot be opened safely") from None
    try:
        _check_owned_dir(fd, exact_mode=False)
    except Exception:
        os.close(fd)
        raise
    return fd


def open_chain(home: Path | None, parts: tuple[str, ...], *, create: bool,
               own_from: int) -> int | None:
    """Open ``home/parts...`` component by component.

    Components with index >= ``own_from`` are tool-owned: created with mode 0700 when
    ``create`` is true, and required to be exactly 0700. Returns ``None`` when a component
    is missing and ``create`` is false; nothing is created in that case.
    """
    for part in parts:
        if part in ("", ".", "..") or "/" in part or "\x00" in part:
            raise PathSafetyError("invalid path component")
    fd = open_home(home)
    try:
        for i, part in enumerate(parts):
            own = i >= own_from
            try:
                nfd = os.open(part, _DIR_FLAGS, dir_fd=fd)
            except FileNotFoundError:
                if not create:
                    os.close(fd)
                    return None
                os.mkdir(part, OWN_DIR_MODE if own else 0o700, dir_fd=fd)
                nfd = os.open(part, _DIR_FLAGS, dir_fd=fd)
            except OSError:
                raise PathSafetyError("path component is a symbolic link or unreadable") from None
            os.close(fd)
            fd = nfd
            _check_owned_dir(fd, exact_mode=own)
        return fd
    except Exception:
        os.close(fd)
        raise


def open_state_dir(site: str, device: str, *, create: bool, home: Path | None = None) -> int | None:
    """``~/.local/state/home-infra/<site>/<device>``; ``.local`` and ``state`` are the user's,
    ``home-infra`` and below are tool-owned (0700)."""
    return open_chain(home, STATE_REL + (site, device), create=create, own_from=2)


def open_backup_dir(device: str, *, create: bool, home: Path | None = None) -> int | None:
    """``~/Downloads/<device>/config-backups`` (D-I2-3); only ``config-backups`` is tool-owned.
    Sibling files (for example stock firmware backups) are never listed or opened."""
    return open_chain(home, ("Downloads", device, "config-backups"), create=create, own_from=2)


def _check_private_file(fd: int, cap: int) -> os.stat_result:
    st = os.fstat(fd)
    if not stat.S_ISREG(st.st_mode):
        raise PathSafetyError("not a regular file")
    if st.st_uid != os.geteuid():
        raise PathSafetyError("file is not owned by the current user")
    if stat.S_IMODE(st.st_mode) != FILE_MODE:
        raise PathSafetyError("file mode is not 0600")
    if st.st_size > cap:
        raise PathSafetyError("file is larger than expected")
    return st


def read_private_at(dirfd: int, name: str, cap: int) -> bytes | None:
    """Read a 0600 regular file owned by the user; ``None`` if it does not exist."""
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=dirfd)
    except FileNotFoundError:
        return None
    except OSError:
        raise PathSafetyError("file is a symbolic link or unreadable") from None
    try:
        _check_private_file(fd, cap)
        chunks, total = [], 0
        while True:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            total += len(chunk)
            if total > cap:
                raise PathSafetyError("file is larger than expected")
            chunks.append(chunk)
        return b"".join(chunks)
    finally:
        os.close(fd)


def exists_at(dirfd: int, name: str) -> bool:
    try:
        os.stat(name, dir_fd=dirfd, follow_symlinks=False)
        return True
    except FileNotFoundError:
        return False


def create_exclusive_at(dirfd: int, name: str) -> int:
    """Create a new 0600 file; fails if any entry (including a symlink) has that name."""
    try:
        return os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                       FILE_MODE, dir_fd=dirfd)
    except FileExistsError:
        raise PathSafetyError("file already exists") from None


def write_new_at(dirfd: int, name: str, data: bytes) -> None:
    fd = create_exclusive_at(dirfd, name)
    try:
        view = memoryview(data)
        while view:
            n = os.write(fd, view)
            view = view[n:]
        os.fsync(fd)
    finally:
        os.close(fd)


def publish_at(dirfd: int, src: str, dst: str) -> None:
    """Make ``src`` visible as ``dst`` without overwriting anything, then drop ``src``."""
    try:
        os.link(src, dst, src_dir_fd=dirfd, dst_dir_fd=dirfd, follow_symlinks=False)
    except FileExistsError:
        raise PathSafetyError("destination already exists; nothing is overwritten") from None
    os.unlink(src, dir_fd=dirfd)
    os.fsync(dirfd)


def rename_at(dirfd: int, src: str, dst: str) -> None:
    os.rename(src, dst, src_dir_fd=dirfd, dst_dir_fd=dirfd)
    os.fsync(dirfd)


def list_names(dirfd: int) -> tuple[str, ...]:
    dup = os.dup(dirfd)
    try:
        return tuple(sorted(os.listdir(dup)))
    finally:
        os.close(dup)
