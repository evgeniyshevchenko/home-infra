"""Controller (transport) settings, kept separate from the desired device state (I2-R11).

``sites/<site>/network/openwrt-ap-controller.toml`` describes how the owner's controller
reaches a device: the administrative identity path and the key type. It is not part of the
desired device configuration:

- ``check`` and ``render`` never load it;
- it never influences ``desired_sha256``, stage targets or previews;
- changing a local identity path is therefore not device configuration drift.

Endpoints (recovery and management addresses) come from the reviewed desired model. The
enrolled key comment is fixed in code (O5).
"""

from __future__ import annotations

import os
import re
import stat
import tomllib
from dataclasses import dataclass
from pathlib import Path

from . import model as m

CONTROLLER_SCHEMA = 1
IDENTITY_RE = re.compile(r"^~/\.ssh/[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
SUPPORTED_KEY_TYPES = ("ssh-ed25519",)
# Sites/devices with an approved controller profile. Anything else is refused.
APPROVED_CONTROLLERS = {("wroclaw_01", "xiaomi_01"): {"admin_key_type": "ssh-ed25519"}}


@dataclass(frozen=True)
class Controller:
    site: str
    device: str
    admin_identity: str     # "~/.ssh/<name>" (expanded against the real home directory)
    admin_key_type: str

    @property
    def key_comment(self) -> str:
        """Fixed enrollment comment (O5), constructed in memory; never read from the key."""
        return f"home-infra-{self.site}"

    def identity_path(self, home: Path) -> Path:
        return Path(home) / self.admin_identity[2:]


def controller_path(root: Path, site: str) -> Path:
    if not m.SITE_RE.fullmatch(site):
        raise m.ConfigError("site", "invalid site identifier")
    root = Path(root).resolve()
    path = root
    for part in ("sites", site, "network", "openwrt-ap-controller.toml"):
        path = path / part
        if path.is_symlink():
            raise m.ConfigError("controller", "symbolic links are not allowed")
    if not path.is_file():
        raise m.ConfigError("controller", "controller file not found")
    try:
        path.resolve().relative_to(root)
    except ValueError:
        raise m.ConfigError("controller", "path escapes the repository") from None
    return path


def load_controller(root: Path, site: str, device: str) -> Controller:
    if (site, device) not in APPROVED_CONTROLLERS:
        raise m.ConfigError("controller", "no approved controller profile for this site and device")
    path = controller_path(root, site)
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError):
        raise m.ConfigError("controller", "controller file is not valid TOML") from None
    return build_controller(raw, site, device)


def build_controller(raw: dict, site: str, device: str) -> Controller:
    p = "controller"
    keys = {"schema", "site", "device", "admin_identity", "admin_key_type"}
    if not isinstance(raw, dict):
        raise m.ConfigError(p, "expected a table")
    if set(raw) - keys:
        raise m.ConfigError(p, "unknown key")
    if keys - set(raw):
        raise m.ConfigError(p, "missing key")
    if type(raw["schema"]) is not int or raw["schema"] != CONTROLLER_SCHEMA:
        raise m.ConfigError(f"{p}.schema", "unsupported schema version")
    if raw["site"] != site:
        raise m.ConfigError(f"{p}.site", "does not match --site")
    if raw["device"] != device:
        raise m.ConfigError(f"{p}.device", "does not match --device")
    ident = raw["admin_identity"]
    if not isinstance(ident, str) or not IDENTITY_RE.fullmatch(ident) or ".." in ident:
        raise m.ConfigError(f"{p}.admin_identity", "must be ~/.ssh/<file name>")
    ktype = raw["admin_key_type"]
    if ktype not in SUPPORTED_KEY_TYPES:
        raise m.ConfigError(f"{p}.admin_key_type", "unsupported key type")
    if ktype != APPROVED_CONTROLLERS[(site, device)]["admin_key_type"]:
        raise m.ConfigError(f"{p}.admin_key_type", "differs from the approved controller profile")
    return Controller(site=site, device=device, admin_identity=ident, admin_key_type=ktype)


def check_identity_file(path: Path) -> None:
    """Metadata checks on the private key (stat only; the file is never opened)."""
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        raise m.ConfigError("controller.admin_identity", "identity file not found") from None
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode):
        raise m.ConfigError("controller.admin_identity", "identity file is not a regular file")
    if st.st_uid != os.geteuid() or stat.S_IMODE(st.st_mode) & 0o077:
        raise m.ConfigError("controller.admin_identity", "identity file owner or mode unsafe")
