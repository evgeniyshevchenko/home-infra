"""Command-line interface.

Offline (I1):
    python3 -m scripts.openwrt_ap --site SITE --device DEVICE check
    python3 -m scripts.openwrt_ap --site SITE --device DEVICE render --stage S0..S5 [--target]

Device-facing and local-state commands (I2; see docs/openwrt-ap-provisioning.md section 13
onwards): localnet, trust, auth-methods, enroll-key, verify-key, preflight, observe,
baseline, validate, plan, backup, package. Their handlers live in ``cli_i2`` and are
imported only when one of these commands runs.

Exit codes:
    0    success
    2    usage, identifier or configuration error
    3    refused (authorization missing or precondition not met; nothing changed)
    4    internal error (no traceback, no exception text)
    5    transport failure
    6    identity or trust failure (host key, trust store, baseline binding)
    7    desired-state result valid, but owner decisions are unresolved (O3): check, every
         render, validate S1+ and plan. Observation commands do not use 7.
    8    authentication failure
    9    remote, protocol or inconsistent-observation failure
    10   deviation or unsafe condition
    11   indeterminate: a remote mutation may have started and its outcome is unknown
         (also on Ctrl-C after it may have started)
    130  interrupted before any remote mutation could have started

Argument and configuration errors never echo the offending value (I1-C3).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import cli_args
from . import model as m
from . import output, render
from .stages import STAGES, StageError
from .uci import UciError

EXIT_OK = 0
EXIT_USAGE = 2
EXIT_INTERNAL = 4
EXIT_UNRESOLVED = 7
EXIT_INDETERMINATE = 11
EXIT_INTERRUPTED = 130

PROG = "python3 -m scripts.openwrt_ap"
REPO_ROOT = Path(__file__).resolve().parent.parent.parent
SITE_PROFILE = ("network", "openwrt-ap.toml")
DEVICE_FILE = ("desired", "ap.toml")


class _UsageError(Exception):
    pass


class _ParserExit(Exception):
    def __init__(self, status: int) -> None:
        super().__init__()
        self.status = status


class SafeArgumentParser(argparse.ArgumentParser):
    """argparse with a sanitized error path.

    argparse error messages quote the rejected value ("invalid choice: '...'",
    "unrecognized arguments: ..."). They are never printed; only the static usage line and
    a fixed message are written.
    """

    def error(self, message: str):  # noqa: ARG002 - the message is deliberately discarded
        for line in self.format_usage().rstrip("\n").split("\n"):
            output.error(line)
        output.error(f"{PROG}: error: invalid or missing arguments "
                     f"(details suppressed so that input is not echoed; see --help)")
        raise _UsageError()

    def exit(self, status: int = 0, message: str | None = None):
        if message:
            output.error(f"{PROG}: error: argument processing stopped (details suppressed)")
        raise _ParserExit(status)

    def print_help(self, file=None) -> None:  # noqa: ARG002
        for line in self.format_help().rstrip("\n").split("\n"):
            output.emit(line)

    def print_usage(self, file=None) -> None:  # noqa: ARG002
        for line in self.format_usage().rstrip("\n").split("\n"):
            output.emit(line)


def build_parser() -> SafeArgumentParser:
    parser = SafeArgumentParser(
        prog=PROG, allow_abbrev=False,
        description="OpenWrt AP provisioning tool. check/render are offline (I1); the I2 "
                    "commands observe the device read-only or change only what an explicitly "
                    "authorized command names.",
        epilog="Exit codes: 0 ok; 2 usage/configuration error; 3 refused; 4 internal error; "
               "5 transport; 6 identity/trust; 7 valid but unresolved owner decisions (not "
               "deployable); 8 authentication; 9 remote/protocol/inconsistent; "
               "10 deviation/unsafe; 11 indeterminate mutation outcome; 130 interrupted. "
               "Mutating commands need --confirm, an interactive terminal and a typed phrase.")
    parser.add_argument("--site", required=True, metavar="SITE", help="site identifier")
    parser.add_argument("--device", required=True, metavar="DEVICE", help="device identifier")
    sub = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")
    sub.add_parser("check", allow_abbrev=False,
                   help="validate the configuration against the schema and approved architecture")
    rp = sub.add_parser("render", allow_abbrev=False,
                        help="print the offline desired-state preview of one stage")
    rp.add_argument("--stage", required=True, choices=STAGES, metavar="{" + ",".join(STAGES) + "}",
                    help="S0 prints the expected baseline; S1-S5 the phase delta")
    rp.add_argument("--target", action="store_true",
                    help="print the complete stage target instead of the phase delta")
    cli_args.add_parsers(sub)
    return parser


def config_paths(root: Path, site: str, device: str) -> tuple[Path, Path]:
    """Resolve both configuration files inside ``root``; refuse symlinks and escapes."""
    if not m.SITE_RE.fullmatch(site):
        raise m.ConfigError("site", "invalid site identifier")
    if not m.DEVICE_RE.fullmatch(device):
        raise m.ConfigError("device", "invalid device identifier")
    root = root.resolve()
    rel_site = ("sites", site) + SITE_PROFILE
    rel_device = ("sites", site, "network", device) + DEVICE_FILE

    def safe(parts: tuple[str, ...]) -> Path:
        label = "/".join(parts)
        path = root
        for part in parts:
            path = path / part
            if path.is_symlink():
                raise m.ConfigError(label, "symbolic links are not allowed")
        if not path.is_file():
            raise m.ConfigError(label, "configuration file not found")
        try:
            path.resolve().relative_to(root)
        except ValueError:
            raise m.ConfigError(label, "path escapes the repository") from None
        return path

    return safe(rel_site), safe(rel_device)


def main(argv: list[str] | None = None, repo_root: Path | None = None, *,
         runner=None, home: Path | None = None, confirm=None, environ=None) -> int:
    """``runner``, ``home``, ``confirm`` and ``environ`` are injection points for tests (fake
    runner, temporary home, confirmation callable, environment with a synthetic agent
    socket)."""
    guard = None
    try:
        parser = build_parser()
        try:
            args = parser.parse_args(argv)
        except _ParserExit as exc:
            return exc.status if exc.status in (EXIT_OK,) else EXIT_USAGE
        except _UsageError:
            return EXIT_USAGE
        site_path, device_path = config_paths(repo_root or REPO_ROOT, args.site, args.device)
        model = m.load_model(site_path, device_path, args.site, args.device)
        if args.command in cli_args.COMMANDS:
            from . import cli_i2, transport
            guard = transport.GUARD
            guard.reset()
            code = cli_i2.dispatch(args, model, repo_root or REPO_ROOT, runner=runner, home=home,
                                   confirm=confirm, environ=environ)
            return code
        if args.command == "check":
            lines = render.render_check(model)
        elif args.target:
            lines = render.render_target(model, args.stage)
        else:
            lines = render.render_phase(model, args.stage)
        output.emit_lines(lines)
        return EXIT_UNRESOLVED if model.unresolved_decisions() else EXIT_OK
    except m.ConfigError as exc:
        output.error(f"configuration error: {exc.path}: {exc.reason}")
        return EXIT_USAGE
    except (StageError, UciError):
        output.error("configuration error: invalid stage or UCI value (details suppressed)")
        return EXIT_USAGE
    except KeyboardInterrupt:
        # I2-C1: after a remote mutation may have started, interruption is INDETERMINATE.
        if guard is not None and guard.started:
            output.error("interrupted after a remote mutation may have started: outcome "
                         "INDETERMINATE; inspect with a fresh read-only command before any retry")
            return EXIT_INDETERMINATE
        output.error("interrupted; no remote mutation had started")
        return EXIT_INTERRUPTED
    except Exception as exc:  # noqa: BLE001 - fail closed without traceback or message
        output.error(f"internal error ({type(exc).__name__}); no details are printed")
        if guard is not None and guard.started:
            output.error("a remote mutation may have started: outcome INDETERMINATE")
            return EXIT_INDETERMINATE
        return EXIT_INTERNAL


if __name__ == "__main__":
    sys.exit(main())
