"""Argument definitions of the I2 commands (pure argparse; imports nothing device-facing).

Kept apart from ``cli_i2`` so that building the parser for ``check``/``render`` never imports
``runner``, ``transport`` or ``subprocess``.
"""

from __future__ import annotations

from .stages import STAGES as _STAGES

LABEL_RE = r"^[a-z0-9-]{1,32}$"

# Owner-confirmed I2.8 topology (I2-R1, final review F1). The controller has no Ethernet
# adapter: its only path to xiaomi_01 is its Wi-Fi via hap.
CABLING_STATEMENT = ("controller reaches xiaomi_01 only via controller Wi-Fi -> hap Zeon-Lab -> "
                     "hap ether2 -> xiaomi_01 lan2; hex ether3 <-> hap ether1 is disconnected; "
                     "xiaomi_01 wan is disconnected; hap Lab DHCP is disabled; controller Wi-Fi "
                     "has static 192.168.1.10/24 without gateway or DNS; unrelated controller "
                     "network paths are disabled")


def add_parsers(sub) -> None:
    def ep(p, recovery_only=False):
        p.add_argument("--endpoint", required=True,
                       choices=("recovery",) if recovery_only else ("recovery", "management"))
        p.add_argument("--owner-confirms-cabling", action="store_true",
                       help="owner confirms: " + CABLING_STATEMENT)

    def auth(p):
        p.add_argument("--confirm", action="store_true",
                       help="mutating command: also requires an interactive terminal, a printed "
                            "summary and the typed phrase naming the operation and device")

    ep(sub.add_parser("localnet", allow_abbrev=False,
                      help="check local network preconditions of an endpoint (local only)"))
    tr = sub.add_parser("trust", allow_abbrev=False, help="tool-local host trust store")
    ts = tr.add_subparsers(dest="trust_command", required=True, metavar="ACTION")
    ts.add_parser("show", allow_abbrev=False, help="show the trust store state (read-only)")
    ti = ts.add_parser("import", allow_abbrev=False,
                       help="import the device host key from an owner known_hosts file (mutating)")
    ti.add_argument("--endpoint", required=True, choices=("recovery",))
    ti.add_argument("--from", dest="known_hosts", required=True, metavar="PATH",
                    help="owner known_hosts file holding the accepted host key")
    auth(ti)
    ep(sub.add_parser("auth-methods", allow_abbrev=False,
                      help="list offered SSH authentication methods without credentials"))
    p = sub.add_parser("enroll-key", allow_abbrev=False,
                       help="enroll the administrative public key (password once; mutating)")
    ep(p, recovery_only=True)
    auth(p)
    ep(sub.add_parser("verify-key", allow_abbrev=False, help="key-only access check"))
    ep(sub.add_parser("preflight", allow_abbrev=False, help="read-only readiness checks"))
    ep(sub.add_parser("observe", allow_abbrev=False, help="read-only bracketed observation"))
    bl = sub.add_parser("baseline", allow_abbrev=False, help="S0 baseline proposal and binding")
    bs = bl.add_subparsers(dest="baseline_command", required=True, metavar="ACTION")
    ep(bs.add_parser("propose", allow_abbrev=False, help="print a proposal (read-only)"))
    p = bs.add_parser("bind", allow_abbrev=False, help="bind the approved baseline (mutating)")
    ep(p)
    auth(p)
    for name, text in (("validate", "compare the observation with a stage (read-only)"),
                       ("plan", "read-only plan to the adjacent next stage (never executed)")):
        p = sub.add_parser(name, allow_abbrev=False, help=text)
        ep(p)
        p.add_argument("--stage", required=True, choices=_STAGES,
                       metavar="{" + ",".join(_STAGES) + "}")
    bk_p = sub.add_parser("backup", allow_abbrev=False, help="configuration backups")
    bks = bk_p.add_subparsers(dest="backup_command", required=True, metavar="ACTION")
    p = bks.add_parser("create", allow_abbrev=False, help="create and transfer a backup (mutating)")
    ep(p)
    p.add_argument("--label", required=True, metavar="LABEL", help="[a-z0-9-]{1,32}")
    auth(p)
    p = bks.add_parser("discard-remote-temp", allow_abbrev=False,
                       help="remove the fixed remote temporary archive after identity checks "
                            "(mutating)")
    ep(p)
    auth(p)
    bks.add_parser("status", allow_abbrev=False, help="list local backup sets (read-only)")
    pk = sub.add_parser("package", allow_abbrev=False, help="local package manifests")
    pks = pk.add_subparsers(dest="package_command", required=True, metavar="ACTION")
    for name in ("manifest", "verify"):
        p = pks.add_parser(name, allow_abbrev=False,
                           help="create a manifest (mutating, local)" if name == "manifest"
                           else "verify against an existing manifest (read-only)")
        p.add_argument("--dir", required=True, metavar="DIR")
        p.add_argument("--manifest", required=True, metavar="FILE")
        if name == "manifest":
            auth(p)


COMMANDS = ("localnet", "trust", "auth-methods", "enroll-key", "verify-key", "preflight",
            "observe", "baseline", "validate", "plan", "backup", "package")
