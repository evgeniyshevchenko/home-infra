"""UCI primitives: name validation, value quoting and a parser for `uci export` text.

Offline only. Nothing in this module executes `uci` or touches a device. Error messages
never contain the offending value.

Supported `uci export` grammar (deliberately narrow; I1-R7):

    line     := blank | comment | package | config | option | list
    comment  := '#' ...                       (ignored; fixture headers)
    package  := 'package' VALUE               (each package at most once)
    config   := 'config' TYPE [VALUE]         (named sections unique per package;
                                               anonymous sections may repeat)
    option   := 'option' NAME VALUE           (at most once per section)
    list     := 'list' NAME VALUE             (may repeat; entries keep their order)
    VALUE    := one token of single-quoted, double-quoted and backslash-escaped parts,
                printable ASCII only

Ambiguous input is rejected, never normalized: a name used both as an option and as a list
in one section (either order), a duplicate option, a duplicate named section in a package,
a repeated package declaration, content outside a package or section, unknown keywords,
unterminated quotes and non-printable characters. Not supported: `uci show` format, line
continuations, `uci export` output with unusual quoting produced by other tools. The parser
is used only on synthetic fixtures in I1; compatibility with every OpenWrt export is not
claimed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# Section and option names. Dropbear uses CamelCase option names (PasswordAuth, ...).
NAME_RE = re.compile(r"^[A-Za-z0-9_]{1,64}$")
# Section types such as "wifi-device" and "bridge-vlan" contain hyphens.
TYPE_RE = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")
PACKAGE_RE = re.compile(r"^[a-z][a-z0-9_]{0,31}$")


class UciError(ValueError):
    """Invalid UCI name, value or export text. The message never contains values."""


def check_name(name: object, what: str = "name") -> str:
    if not isinstance(name, str) or not NAME_RE.fullmatch(name):
        raise UciError(f"invalid UCI {what}")
    return name


def check_type(name: object) -> str:
    if not isinstance(name, str) or not TYPE_RE.fullmatch(name):
        raise UciError("invalid UCI section type")
    return name


def check_package(name: object) -> str:
    if not isinstance(name, str) or not PACKAGE_RE.fullmatch(name):
        raise UciError("invalid UCI package name")
    return name


def check_value(value: object) -> str:
    """Accept printable ASCII only (0x20-0x7E). Newlines, NUL and other controls are rejected."""
    if not isinstance(value, str):
        raise UciError("UCI value must be a string")
    for ch in value:
        code = ord(ch)
        if code < 0x20 or code > 0x7E:
            raise UciError("UCI value contains a control or non-ASCII character")
    return value


def quote(value: str) -> str:
    """Quote a value the way `uci` does: single quotes, embedded ' written as '\\''."""
    check_value(value)
    return "'" + value.replace("'", "'\\''") + "'"


@dataclass(frozen=True)
class ParsedSection:
    """One section of a parsed `uci export`. `name` is None for anonymous sections."""

    package: str
    type: str
    name: str | None
    options: tuple[tuple[str, str], ...]
    lists: tuple[tuple[str, tuple[str, ...]], ...]

    def option(self, key: str) -> str | None:
        for name, value in self.options:
            if name == key:
                return value
        return None

    def list(self, key: str) -> tuple[str, ...]:
        for name, values in self.lists:
            if name == key:
                return values
        return ()


def unquote(raw: str) -> str:
    """Parse one UCI export value token (quoted segments, backslash escapes, bare text)."""
    raw = raw.strip()
    if not raw:
        raise UciError("empty value token")
    out: list[str] = []
    i, n = 0, len(raw)
    while i < n:
        ch = raw[i]
        if ch in ("'", '"'):
            end = raw.find(ch, i + 1)
            if end < 0:
                raise UciError("unterminated quoted value")
            out.append(raw[i + 1:end])
            i = end + 1
        elif ch == "\\":
            if i + 1 >= n:
                raise UciError("dangling escape in value")
            out.append(raw[i + 1])
            i += 2
        elif ch.isspace():
            raise UciError("unexpected whitespace in value")
        else:
            out.append(ch)
            i += 1
    return check_value("".join(out))


def parse_export(text: str) -> tuple[ParsedSection, ...]:
    """Parse `uci export` output. Lines starting with '#' are ignored (fixture headers)."""
    sections: list[ParsedSection] = []
    package: str | None = None
    current: dict | None = None
    seen_packages: set[str] = set()
    seen_named: set[tuple[str, str]] = set()

    def flush() -> None:
        nonlocal current
        if current is not None:
            sections.append(ParsedSection(
                package=current["package"],
                type=current["type"],
                name=current["name"],
                options=tuple(current["options"]),
                lists=tuple((k, tuple(v)) for k, v in current["lists"].items()),
            ))
            current = None

    for lineno, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        parts = stripped.split(None, 1)
        keyword = parts[0]
        rest = parts[1] if len(parts) > 1 else ""
        try:
            if keyword == "package":
                flush()
                package = check_package(unquote(rest))
                if package in seen_packages:
                    raise UciError("repeated package declaration")
                seen_packages.add(package)
            elif keyword == "config":
                if package is None:
                    raise UciError("section outside a package")
                flush()
                bits = rest.split(None, 1)
                if not bits:
                    raise UciError("section without a type")
                sec_type = check_type(bits[0])
                name = check_name(unquote(bits[1]), "section name") if len(bits) > 1 else None
                if name is not None:
                    if (package, name) in seen_named:
                        raise UciError("duplicate named section")
                    seen_named.add((package, name))
                current = {"package": package, "type": sec_type, "name": name,
                           "options": [], "lists": {}}
            elif keyword in ("option", "list"):
                if current is None:
                    raise UciError("option outside a section")
                bits = rest.split(None, 1)
                if len(bits) != 2:
                    raise UciError("option without a value")
                opt = check_name(bits[0], "option name")
                value = unquote(bits[1])
                is_option = any(name == opt for name, _ in current["options"])
                if keyword == "option":
                    if is_option:
                        raise UciError("duplicate option")
                    if opt in current["lists"]:
                        raise UciError("name used as both option and list")
                    current["options"].append((opt, value))
                else:
                    if is_option:
                        raise UciError("name used as both option and list")
                    current["lists"].setdefault(opt, []).append(value)
            else:
                raise UciError("unknown keyword")
        except UciError as exc:
            raise UciError(f"line {lineno}: {exc}") from None
    flush()
    return tuple(sections)
