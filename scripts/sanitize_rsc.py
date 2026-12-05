#!/usr/bin/env python3
"""Sanitize MikroTik RouterOS text exports (.rsc) before they are tracked by Git.

Two modes:

* sanitize (default): read raw exports, redact them in memory, verify the
  result and only then write the copies, by default to an ``observed/``
  directory next to each input file. Input files are never modified. If any
  output of the batch fails verification, nothing is written.
* ``--check``: scan files and report findings that are still present.

Exit status: 0 clean (sanitize: written, possibly with redaction warnings),
1 sensitive, ambiguous or suspicious content found (sanitize: nothing written),
2 invalid arguments or unsafe input/output paths (nothing read or written).

Reports contain only the file, line number and finding type, never values.

This is a defense-in-depth tool, not a comprehensive secret scanner. Supported
formats, fail-closed rules and known limitations are documented in
``docs/conventions.md``. Manual review of every export before committing
remains mandatory. Only the Python standard library is used.
"""

from __future__ import annotations

import argparse
import os
import re
import stat
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

OBSERVED_DIR_NAME = "observed"

EXIT_OK = 0
EXIT_FINDINGS = 1
EXIT_UNSAFE_PATH = 2

REDACTED = "<REDACTED>"
REDACTED_MAC = "<REDACTED-MAC>"
REDACTED_SECRET = "<REDACTED-SECRET>"
FACTORY_SSID_REDACTED = "MikroTik-<REDACTED>"

PLACEHOLDERS = frozenset({REDACTED, REDACTED_MAC, REDACTED_SECRET})

# Header lines written by `/export`, e.g. "# serial number = HXXXXXXXX".
HEADER_RE = re.compile(
    r"^(?P<prefix># (?P<field>serial number|software id) = )(?P<value>[^\r\n]*)(?=\r?$)",
    re.MULTILINE,
)

# Six colon-separated octets that are not part of a longer colon/hex sequence
# (avoids matching fragments of IPv6 addresses).
MAC_RE = re.compile(r"(?<![0-9A-Fa-f:])[0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5}(?![0-9A-Fa-f:])")

# Factory SSID, e.g. "MikroTik-A1B2C3" (last octets of the device MAC).
FACTORY_SSID_RE = re.compile(r"(?<![\w-])MikroTik-[0-9A-Fa-f]{6}(?![0-9A-Za-z])")

# RouterOS properties whose values are credentials: exact names plus name
# suffixes (e.g. "ipsec-secret", "tcp-md5-key", "registry-password").
CREDENTIAL_NAMES = frozenset(
    {
        "password",
        "passphrase",
        "secret",
        "key",
        "psk",
        "token",
        "api-key",
        "private-key",
        "pre-shared-key",
        "preshared-key",
        "auth-key",
        "authentication-key",
        "management-protection-key",
        "static-sta-private-key",
        "static-key-0",
        "static-key-1",
        "static-key-2",
        "static-key-3",
    }
)
# RouterOS properties whose values are stable host identifiers rather than
# credentials (e.g. a DHCP lease "client-id" holding an RFC 4361 IAID/DUID,
# which MAC_RE does not match). Values are replaced with REDACTED.
IDENTIFIER_NAMES = frozenset({"client-id"})

CREDENTIAL_SUFFIXES = (
    "-password",
    "-passphrase",
    "-secret",
    "-private-key",
    "-pre-shared-key",
    "-preshared-key",
    "-psk",
    "-token",
    "-api-key",
    "-md5-key",
    "-auth-key",
)

# A RouterOS line continuation: backslash, newline, indentation of the next line.
_CONT = r"\\\r?\n[ \t]*"
_CONT_RE = re.compile(_CONT)
_LEAD_CONT_RE = re.compile(rf"(?:{_CONT})*")
# Quoted string: escapes and continuations allowed, raw line breaks are not.
_QUOTED_RE = re.compile(rf'"(?:[^"\\\r\n]|{_CONT}|\\.)*"', re.DOTALL)
# Bare token: escapes and continuations allowed; escaped whitespace is not.
_BARE_RE = re.compile(rf'(?:[^\s"\\]|{_CONT}|\\[^\s])+')
_VALUE_BOUNDARY_RE = re.compile(rf"\s|{_CONT}|\Z")
_TRAILING_CONT_RE = re.compile(rf"{_CONT}\Z")

# Lexer tokens: "#" (comment line if at line start), '"' (quoted string) and
# "name=" property assignments. Everything else is skipped.
_TOKEN_RE = re.compile(r'(?P<hash>#)|(?P<quote>")|(?<![\w-])(?P<assign>[A-Za-z][\w-]*)=')

# Free-text heuristics (comment lines, quoted strings, bare comment values).
_SECRET_WORD = (
    r"(?:password|passwd|passphrase|secret|token|api[-_]?key|psk"
    r"|pre-?shared-?key|private-?key|auth-?key)"
)
SUSPICIOUS_ASSIGN_RE = re.compile(
    r"(?<![A-Za-z0-9])[\w-]*" + _SECRET_WORD + r"[ \t]*[=:][ \t]*(?P<value>\S+)",
    re.IGNORECASE,
)
BEARER_RE = re.compile(r"\bbearer[ \t]+[A-Za-z0-9._~+/=-]{8,}", re.IGNORECASE)
# URL with userinfo "scheme://user:password@" (scanned everywhere).
URL_CREDENTIALS_RE = re.compile(r'[A-Za-z][A-Za-z0-9+.-]*://[^\s/@"\\]*:[^\s/@"\\]+@')

SUSPICIOUS_KIND = "suspicious credential-like text (manual review)"
URL_KIND = "credentials in URL (manual review)"


@dataclass(frozen=True)
class Finding:
    line: int
    kind: str


@dataclass(frozen=True)
class _Credential:
    name: str
    assign_pos: int
    start: int
    end: int
    harmless: bool
    identifier: bool = False


class UnsafePathError(ValueError):
    """Raised when an input/output path is unsupported or could damage files."""


def is_credential_name(name: str) -> bool:
    lowered = name.lower()
    return lowered in CREDENTIAL_NAMES or lowered.endswith(CREDENTIAL_SUFFIXES)


def is_identifier_name(name: str) -> bool:
    return name.lower() in IDENTIFIER_NAMES


def _line_of(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def _line_end(text: str, pos: int) -> int:
    end = text.find("\n", pos)
    return len(text) if end < 0 else end


def _at_line_start(text: str, pos: int) -> bool:
    """True if only indentation precedes pos on a line that is not a continuation."""
    start = text.rfind("\n", 0, pos) + 1
    if text[start:pos].strip(" \t"):
        return False
    before = text[max(0, start - 3) : start]
    return not (before.endswith("\\\n") or before.endswith("\\\r\n"))


def _is_harmless_value(value: str) -> bool:
    """Empty values and existing redaction placeholders are not leaks."""
    unquoted = value[1:-1] if len(value) >= 2 and value[0] == value[-1] == '"' else value
    return unquoted == "" or unquoted in PLACEHOLDERS


def _parse_credential_value(text: str, pos: int) -> tuple[int, int] | None:
    """Return the (start, end) span of the value at pos, or None if ambiguous.

    Leading continuations stay outside the span; everything else up to the next
    token boundary (including escapes and inner continuations) is inside it.
    """
    start = _LEAD_CONT_RE.match(text, pos).end()
    if start == len(text) or text[start] in " \t\r\n":
        # Empty value; a continuation followed by nothing is ambiguous.
        return (start, start) if start == pos else None
    matcher = _QUOTED_RE if text[start] == '"' else _BARE_RE
    match = matcher.match(text, start)
    if match is None or not _VALUE_BOUNDARY_RE.match(text, match.end()):
        return None
    if _TRAILING_CONT_RE.search(text, start, match.end()):
        return None
    return start, match.end()


def _free_text_findings(text: str, pos: int, segment: str) -> list[Finding]:
    """Heuristic check of free text for credential-like content."""
    normalized = _CONT_RE.sub("", segment)
    findings = []
    for match in SUSPICIOUS_ASSIGN_RE.finditer(normalized):
        value = match.group("value").strip('"\\')
        if value and value not in PLACEHOLDERS:
            findings.append(Finding(_line_of(text, pos), SUSPICIOUS_KIND))
    for _ in BEARER_RE.finditer(normalized):
        findings.append(Finding(_line_of(text, pos), SUSPICIOUS_KIND))
    return findings


def _scan(text: str) -> tuple[list[_Credential], list[Finding]]:
    """Lex the export once: credential assignments and problems (never values).

    This is a minimal lexer that distinguishes comment lines, quoted strings and
    property assignments. It is not a general RouterOS parser.
    """
    credentials: list[_Credential] = []
    problems: list[Finding] = []
    pos = 0
    while True:
        match = _TOKEN_RE.search(text, pos)
        if match is None:
            break
        start = match.start()
        if match.group("hash"):
            if _at_line_start(text, start):
                end = _line_end(text, start)
                problems += _free_text_findings(text, start, text[start:end])
                pos = end
            else:
                pos = match.end()
        elif match.group("quote"):
            if start > 0 and text[start - 1] == "\\":
                pos = match.end()
                continue
            quoted = _QUOTED_RE.match(text, start)
            if quoted is None:
                problems.append(Finding(_line_of(text, start), "unterminated quoted string"))
                break
            problems += _free_text_findings(text, start, quoted.group()[1:-1])
            pos = quoted.end()
        else:
            name = match.group("assign")
            pos = match.end()
            identifier = is_identifier_name(name)
            if identifier or is_credential_name(name):
                span = _parse_credential_value(text, pos)
                if span is None:
                    label = "identifier" if identifier else "credential"
                    problems.append(
                        Finding(_line_of(text, start), f"ambiguous {label} value ({name})")
                    )
                    pos = _line_end(text, pos)
                    continue
                value = text[span[0] : span[1]]
                credentials.append(
                    _Credential(
                        name, start, span[0], span[1], _is_harmless_value(value), identifier
                    )
                )
                pos = span[1]
            elif name.lower() == "comment":
                value_start = _LEAD_CONT_RE.match(text, pos).end()
                if value_start < len(text) and text[value_start] not in '"\\ \t\r\n':
                    bare = _BARE_RE.match(text, value_start)
                    problems += _free_text_findings(text, value_start, bare.group())
                    pos = bare.end()
                else:
                    pos = value_start
    return credentials, problems


def _credential_finding(text: str, cred: _Credential) -> Finding:
    label = "identifier" if cred.identifier else "credential"
    return Finding(_line_of(text, cred.assign_pos), f"{label} assignment ({cred.name})")


def find_sensitive(text: str) -> list[Finding]:
    """Return all findings (line number and type only, never the value)."""
    findings: list[Finding] = []
    for match in HEADER_RE.finditer(text):
        if match.group("value").strip() != REDACTED:
            findings.append(Finding(_line_of(text, match.start()), match.group("field")))
    for match in MAC_RE.finditer(text):
        findings.append(Finding(_line_of(text, match.start()), "mac address"))
    for match in FACTORY_SSID_RE.finditer(text):
        findings.append(Finding(_line_of(text, match.start()), "factory ssid"))
    credentials, problems = _scan(text)
    findings += [_credential_finding(text, c) for c in credentials if not c.harmless]
    findings += problems
    for match in URL_CREDENTIALS_RE.finditer(text):
        findings.append(Finding(_line_of(text, match.start()), URL_KIND))
    return sorted(findings, key=lambda f: (f.line, f.kind))


def sanitize_text(text: str) -> tuple[str, list[Finding]]:
    """Redact identifiers and credentials. Returns new text and redacted credentials.

    Ambiguous or suspicious content is left untouched, so callers must verify
    the result with ``find_sensitive`` before using it (``cmd_sanitize`` does).
    Line endings and all non-redacted content are preserved. The function is
    idempotent: sanitizing already sanitized text returns it unchanged.
    """
    credentials = [c for c in _scan(text)[0] if not c.harmless]
    # Only credential redactions are reported (they need manual review);
    # identifier redactions are routine, like MAC addresses.
    findings = [_credential_finding(text, c) for c in credentials if not c.identifier]

    pieces: list[str] = []
    last = 0
    for cred in credentials:
        pieces.append(text[last : cred.start])
        pieces.append(REDACTED if cred.identifier else REDACTED_SECRET)
        last = cred.end
    pieces.append(text[last:])
    text = "".join(pieces)

    text = HEADER_RE.sub(lambda m: m.group("prefix") + REDACTED, text)
    text = MAC_RE.sub(REDACTED_MAC, text)
    text = FACTORY_SSID_RE.sub(FACTORY_SSID_REDACTED, text)
    return text, findings


def read_text(path: Path) -> str:
    # newline="" keeps CRLF intact; surrogateescape round-trips any byte.
    with path.open("r", encoding="utf-8", errors="surrogateescape", newline="") as fh:
        return fh.read()


def write_text_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", errors="surrogateescape", newline="") as fh:
            fh.write(text)
        os.replace(tmp_name, path)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise


def default_output_path(input_path: Path) -> Path:
    return input_path.parent / OBSERVED_DIR_NAME / input_path.name


def validate_inputs(paths: list[Path]) -> None:
    """Accept only regular, non-symlink .rsc files. Never opens any file."""
    for path in paths:
        if path.suffix.lower() == ".backup":
            raise UnsafePathError(f"{path}: binary RouterOS backups are never read")
        if path.suffix != ".rsc":
            raise UnsafePathError(f"{path}: input must be a .rsc file")
        try:
            mode = os.lstat(path).st_mode
        except FileNotFoundError:
            raise UnsafePathError(f"{path}: input file does not exist") from None
        except OSError as exc:
            raise UnsafePathError(f"{path}: cannot access input ({exc.strerror})") from None
        if stat.S_ISLNK(mode):
            raise UnsafePathError(f"{path}: input must not be a symbolic link")
        if not stat.S_ISREG(mode):
            raise UnsafePathError(f"{path}: input must be a regular file")


def validate_paths(pairs: list[tuple[Path, Path]]) -> None:
    """Reject output combinations that could overwrite or chain-process files."""
    inputs = {p.resolve() for p, _ in pairs}
    outputs: set[Path] = set()
    for src, dst in pairs:
        if src.resolve().parent.name == OBSERVED_DIR_NAME:
            raise UnsafePathError(f"{src}: input is already a sanitized snapshot")
        out_dir = dst.parent
        if out_dir.is_symlink():
            raise UnsafePathError(f"{out_dir}: output directory must not be a symlink")
        if out_dir.exists() and not out_dir.is_dir():
            raise UnsafePathError(f"{out_dir}: output directory is not a directory")
        if dst.is_symlink():
            raise UnsafePathError(f"{dst}: output must not be a symlink")
        if dst.exists() and not dst.is_file():
            raise UnsafePathError(f"{dst}: existing output is not a regular file")
        dst_resolved = dst.resolve()
        if dst_resolved in inputs:
            raise UnsafePathError(f"{dst}: output would overwrite an input file")
        if dst.exists() and os.path.samefile(src, dst):
            raise UnsafePathError(f"{dst}: output is the same file as the input")
        if dst_resolved.parent.name != OBSERVED_DIR_NAME:
            raise UnsafePathError(
                f"{dst}: output must be inside an '{OBSERVED_DIR_NAME}' directory"
            )
        if dst_resolved in outputs:
            raise UnsafePathError(f"{dst}: several inputs map to the same output")
        outputs.add(dst_resolved)


def _report(path: Path, findings: list[Finding], stream) -> None:
    for finding in findings:
        print(f"{path}:{finding.line}: {finding.kind}", file=stream)


def cmd_check(paths: list[Path]) -> int:
    try:
        validate_inputs(paths)
    except UnsafePathError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return EXIT_UNSAFE_PATH
    total = 0
    for path in paths:
        findings = find_sensitive(read_text(path))
        _report(path, findings, sys.stdout)
        total += len(findings)
    if total:
        print(
            f"FAIL: {total} potential sensitive or ambiguous item(s) found; values not shown.",
            file=sys.stderr,
        )
        return EXIT_FINDINGS
    print(f"OK: {len(paths)} file(s) checked, nothing found.")
    return EXIT_OK


def cmd_sanitize(paths: list[Path], output_dir: Path | None) -> int:
    pairs = [(p, (output_dir / p.name) if output_dir else default_output_path(p)) for p in paths]
    try:
        validate_inputs(paths)
        validate_paths(pairs)
    except UnsafePathError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return EXIT_UNSAFE_PATH

    results: list[tuple[Path, Path, str]] = []
    failed = False
    for src, dst in pairs:
        sanitized, credentials = sanitize_text(read_text(src))
        if credentials:
            print(f"WARNING: credential values redacted in {src} (review manually):", file=sys.stderr)
            _report(src, credentials, sys.stderr)
        remaining = find_sensitive(sanitized)
        if remaining:
            failed = True
            print(
                f"ERROR: {src}: unsafe or ambiguous content remains after sanitization "
                "(line numbers refer to the sanitized text):",
                file=sys.stderr,
            )
            _report(src, remaining, sys.stderr)
        results.append((src, dst, sanitized))

    if failed:
        print("FAIL: nothing written; resolve the findings and review manually.", file=sys.stderr)
        return EXIT_FINDINGS
    for src, dst, sanitized in results:
        write_text_atomic(dst, sanitized)
        print(f"{src} -> {dst}")
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0],
        epilog="Exit status: 0 clean, 1 findings (nothing written), 2 invalid or unsafe paths.",
    )
    parser.add_argument("files", nargs="+", type=Path, help=".rsc files to process")
    parser.add_argument(
        "--check",
        action="store_true",
        help="only report remaining identifiers, credentials and ambiguous content",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        help=f"write all outputs here (must be named '{OBSERVED_DIR_NAME}'); "
        f"default: '{OBSERVED_DIR_NAME}/' next to each input",
    )
    args = parser.parse_args(argv)
    if args.check:
        if args.output_dir:
            parser.error("--output-dir cannot be used with --check")
        return cmd_check(args.files)
    return cmd_sanitize(args.files, args.output_dir)


if __name__ == "__main__":
    sys.exit(main())
