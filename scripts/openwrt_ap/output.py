"""The only module of the tool that writes to stdout or stderr.

Every line passes through ``sanitize``: registered secret values are replaced by
``<secret:ref>`` (longest value first) and every character outside printable ASCII is
escaped. In I1 no credential values are handled by the CLI; the registry exists so that
later milestones cannot print a value by accident and is exercised by tests with synthetic
values only.
"""

from __future__ import annotations

import sys

_SECRETS: dict[str, str] = {}  # value -> reference


def register_secret(ref: str, value: str) -> None:
    if value:
        _SECRETS[value] = ref


def clear_secrets() -> None:
    _SECRETS.clear()


def _escape(text: str) -> str:
    out = []
    for ch in text:
        code = ord(ch)
        if 0x20 <= code <= 0x7E:
            out.append(ch)
        elif code <= 0xFF:
            out.append(f"\\x{code:02x}")
        else:
            out.append(f"\\u{code:04x}" if code <= 0xFFFF else f"\\U{code:08x}")
    return "".join(out)


def sanitize(text: str) -> str:
    for value in sorted(_SECRETS, key=len, reverse=True):
        text = text.replace(value, f"<secret:{_SECRETS[value]}>")
    return _escape(text)


def emit(line: str) -> None:
    """Write one line to stdout (newlines inside the line are escaped)."""
    sys.stdout.write(sanitize(line) + "\n")


def emit_lines(lines) -> None:
    for line in lines:
        emit(line)


def error(line: str) -> None:
    """Write one line to stderr."""
    sys.stderr.write(sanitize(line) + "\n")
