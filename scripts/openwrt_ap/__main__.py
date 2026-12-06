"""Command-line interface (offline, I1).

    python3 -m scripts.openwrt_ap --site SITE --device DEVICE check
    python3 -m scripts.openwrt_ap --site SITE --device DEVICE render --stage S0..S5 [--target]

Exit codes:
    0  success, no unresolved owner decision
    2  usage, identifier or configuration error
    4  internal error (no traceback, no exception text)
    7  success, but owner decisions are unresolved (O3): the output is a valid offline
       preview and NOT deployable. Applies to check and every render stage and view.

Argument and configuration errors never echo the offending value (I1-C3).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import model as m
from . import output, render
from .stages import STAGES, StageError
from .uci import UciError

EXIT_OK = 0
EXIT_USAGE = 2
EXIT_INTERNAL = 4
EXIT_UNRESOLVED = 7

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
        description="Offline OpenWrt AP provisioning tool (I1): validates the desired "
                    "configuration and prints offline desired-state previews. No device access.",
        epilog="Exit codes: 0 ok; 2 usage/configuration error; 4 internal error; "
               "7 valid but unresolved owner decisions (not deployable).")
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


def main(argv: list[str] | None = None, repo_root: Path | None = None) -> int:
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
    except Exception as exc:  # noqa: BLE001 - fail closed without traceback or message
        output.error(f"internal error ({type(exc).__name__}); no details are printed")
        return EXIT_INTERNAL


if __name__ == "__main__":
    sys.exit(main())
