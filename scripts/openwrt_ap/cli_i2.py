"""I2 command handlers (device-facing and local-state commands).

Imported lazily by ``__main__`` only for I2 commands, so ``check`` and ``render`` never
import ``runner``, ``transport`` or ``subprocess`` (tested).

Bootstrap order (I2-R2; no step depends on a later one):
1. ``localnet``; 2. ``trust import``; 3. ``auth-methods``; 4. ``enroll-key``;
5. ``verify-key``; 6. ``preflight``. ``observe`` and ``baseline propose`` follow. Initial
``preflight``, ``observe`` and ``baseline propose`` work without an approved baseline or
binding and report them as missing (I2-C2).

Mutating commands (trust import, enroll-key, baseline bind, backup create, backup
discard-remote-temp, package manifest) need all of the following (I2 plan §8):
- ``--confirm``;
- an interactive terminal on stdin;
- a printed summary;
- the typed phrase naming the operation and the device.
Without ``--confirm`` they refuse (exit 3) before doing anything; without a terminal or with
a wrong phrase they refuse (exit 3) before the mutation.

Endpoints: each device command checks the local network preconditions of its endpoint.
In I2 the management endpoint is checked by ``localnet`` only; device connections through
it are refused (not authorized before S2).
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from pathlib import Path

from . import backup as bk
from . import binding as bd
from . import cli_args
from . import compare as cmp
from . import controller as ctl
from . import enroll as en
from . import localnet as ln
from . import model as m
from . import observe as ob
from . import output, packages, paths, probes, sshargs
from . import stages as st
from . import transport as tp
from . import trust
from .observed import baseline_eligible, clean_state_reasons, present
from .runner import PosixRunner

EXIT_OK = 0
EXIT_REFUSED = 3
EXIT_IDENTITY = 6
EXIT_UNRESOLVED = 7
EXIT_REMOTE = 9
EXIT_DEVIATION = 10


class Refused(Exception):
    def __init__(self, code: int, category: str) -> None:
        super().__init__(category)
        self.code = code
        self.category = category


@dataclass
class Ctx:
    args: object
    model: m.DesiredModel
    repo_root: Path
    runner: object
    home: Path
    confirm: object = None   # callable(summary_lines, phrase) -> bool; tests inject one
    environ: object = None   # None: process environment (SSH_AUTH_SOCK for KEY_ONLY, P2)

    @property
    def site(self) -> str:
        return self.model.site

    @property
    def device(self) -> str:
        return self.model.device


# --------------------------------------------------------------------------- helpers

def terminal_confirm(summary: list[str], phrase: str) -> bool:
    """Interactive confirmation: requires a TTY on stdin; prints the summary and reads one
    line that must equal the phrase exactly."""
    if not sys.stdin.isatty():
        raise Refused(EXIT_REFUSED, "mutating command needs an interactive terminal; nothing "
                                    "was done")
    output.emit_lines(summary)
    output.emit(f"to proceed, type exactly: {phrase}")
    return sys.stdin.readline(256).rstrip("\n") == phrase


def _require_confirm_flag(ctx: Ctx) -> None:
    if not getattr(ctx.args, "confirm", False):
        raise Refused(EXIT_REFUSED, "mutating command: --confirm required; nothing was done")


def _authorize(ctx: Ctx, operation: str, summary: list[str], extra: str = "") -> None:
    """Flag + terminal + summary + typed phrase. Called after the read-only preconditions and
    immediately before the mutation."""
    _require_confirm_flag(ctx)
    phrase = f"{operation} {ctx.device}" + (f" {extra}" if extra else "")
    if not (ctx.confirm or terminal_confirm)(summary, phrase):
        raise Refused(EXIT_REFUSED, "confirmation phrase not entered exactly; nothing was done")


def _endpoint(ctx: Ctx) -> tp.Endpoint:
    return tp.endpoints(ctx.model)[ctx.args.endpoint]


def _localnet(ctx: Ctx, endpoint: tp.Endpoint) -> ln.Verdict:
    facts = ln.collect(ctx.runner, endpoint.address)
    if endpoint.name == "recovery":
        return ln.evaluate_recovery(facts, ctx.args.owner_confirms_cabling)
    devices = tuple(ctx.model.management.addresses.values())
    return ln.evaluate_management(facts, ctx.model.management.network, devices)


def _network_ready(ctx: Ctx) -> tp.Endpoint:
    endpoint = _endpoint(ctx)
    if endpoint.name == "management":
        raise Refused(EXIT_REFUSED, "device connections through the management endpoint are not "
                                    "authorized in I2 (management exists only from S2)")
    verdict = _localnet(ctx, endpoint)
    output.emit_lines(verdict.lines())
    if not verdict.passed:
        raise Refused(EXIT_REFUSED, "local network preconditions not met; no connection made")
    return endpoint


def _session(ctx: Ctx, endpoint: tp.Endpoint, with_identity: bool = True) -> tp.Session:
    identity = None
    if with_identity:
        c = ctl.load_controller(ctx.repo_root, ctx.site, ctx.device)
        ipath = c.identity_path(ctx.home)
        ctl.check_identity_file(ipath)
        identity = str(ipath)
    return tp.Session(site=ctx.site, device=ctx.device, endpoint=endpoint, runner=ctx.runner,
                      home=ctx.home, identity=identity, environ=ctx.environ)


def _observe(ctx: Ctx, session: tp.Session):
    obs = ob.observe(ob.session_runner(session))
    return obs


def _baseline_and_binding(ctx: Ctx, session: tp.Session, obs, *, required: bool) -> tuple[str, str]:
    """(approved baseline status, binding status) lines; refuse when required."""
    if not st.APPROVED_S0:
        if required:
            raise Refused(EXIT_REFUSED, "no approved S0 baseline (APPROVED_S0 is empty until the "
                                        "owner approves an observation in I2.9)")
        return "approved S0 baseline: NONE (not yet approved)", "baseline binding: not applicable"
    status = bd.check(ctx.site, ctx.device, baseline_digest=cmp.baseline_digest(st.APPROVED_S0),
                      host_key_blob=session._trust.record.blob,
                      facts=bd.identity_facts(obs.state) if obs else None, home=ctx.home)
    if status.state is bd.BindingState.MISMATCH or status.state is bd.BindingState.INCONSISTENT:
        raise Refused(EXIT_IDENTITY, f"baseline binding {status.state.value}: {status.reason}")
    if status.state is bd.BindingState.MISSING and required:
        raise Refused(EXIT_REFUSED, "no local baseline binding (run baseline bind, I2.9)")
    return ("approved S0 baseline: present (digest recorded)",
            f"baseline binding: {status.state.value}")


# --------------------------------------------------------------------------- handlers

def cmd_localnet(ctx: Ctx) -> int:
    verdict = _localnet(ctx, _endpoint(ctx))
    output.emit_lines(verdict.lines())
    return EXIT_OK if verdict.passed else EXIT_REFUSED


def cmd_trust(ctx: Ctx) -> int:
    if ctx.args.trust_command == "show":
        s = trust.inspect(ctx.site, ctx.device, ctx.home)
        output.emit(f"trust store: {s.state.value}" + (f" ({s.reason})" if s.reason else ""))
        if s.record:
            output.emit(f"  alias: {s.record.alias}; algorithm: {s.record.algorithm}; "
                        "key and fingerprint not printed")
        return {trust.State.CONSISTENT: EXIT_OK, trust.State.ABSENT: EXIT_REFUSED}.get(
            s.state, EXIT_IDENTITY)
    # import
    _require_confirm_flag(ctx)
    endpoint = _endpoint(ctx)
    data = trust.read_owner_file(ctx.args.known_hosts)
    cands, others = trust.candidates(data, endpoint.address)
    if len(cands) != 1:
        raise Refused(EXIT_IDENTITY, f"expected exactly one ssh-ed25519 entry for the endpoint, "
                                     f"found {len(cands)} ({others} of other algorithms)")
    fp = trust.fingerprint(trust.decode_key(cands[0].algorithm, cands[0].key_b64))
    status = trust.inspect(ctx.site, ctx.device, ctx.home)
    if status.state is trust.State.CONSISTENT:
        if status.record.key_b64 == cands[0].key_b64:
            output.emit("trust import: already-trusted (no change)")
            return EXIT_OK
        raise Refused(EXIT_IDENTITY, "a different key is already trusted; it is never replaced")
    _authorize(ctx, "trust", [
        f"trust import: alias {sshargs.alias_for(ctx.site, ctx.device)}",
        f"  source: owner known_hosts entry for {endpoint.address}",
        f"  host key: {cands[0].algorithm} {fp}",
        "  compare the fingerprint with the independent record of the I0 acceptance"],
        extra=fp[-8:])
    result = trust.import_key(ctx.site, ctx.device, cands[0], home=ctx.home)
    output.emit(f"trust import: {result.value} (alias {sshargs.alias_for(ctx.site, ctx.device)})")
    return EXIT_OK


def cmd_auth_methods(ctx: Ctx) -> int:
    session = _session(ctx, _network_ready(ctx), with_identity=False)
    methods = session.probe_methods()
    output.emit("offered authentication methods: " + ", ".join(methods))
    if "password" in methods:
        output.emit("password authentication offered (required once for enroll-key)")
    return EXIT_OK


def cmd_enroll(ctx: Ctx) -> int:
    _require_confirm_flag(ctx)
    endpoint = _network_ready(ctx)
    c = ctl.load_controller(ctx.repo_root, ctx.site, ctx.device)
    _b64, line = en.enrollment_line(
        en.read_public_key(Path(str(c.identity_path(ctx.home)) + ".pub")), c.key_comment)
    session = _session(ctx, endpoint)
    if "password" not in session.probe_methods():
        raise Refused(EXIT_REFUSED, "password authentication not offered; enrollment impossible")
    _authorize(ctx, "enroll", [
        f"enroll-key: append the administrative key (ssh-ed25519, comment {c.key_comment}) to "
        "/etc/dropbear/authorized_keys on the device",
        f"  endpoint: {endpoint.name} {endpoint.address}; password authentication is NOT changed"])
    output.emit("OpenSSH will prompt for the device root password once (not handled by this tool)")
    try:
        reply = session.run("enroll", profile=sshargs.Profile.PASSWORD_ENROLL, stdin=line,
                            timeout_s=120.0, stdout_cap=4096)
        outcome = en.interpret(reply.stdout) if reply.status == 0 else en.EnrollOutcome.INDETERMINATE
    except tp.TransportError as exc:
        if exc.kind is tp.Kind.AUTH:
            raise
        outcome = en.EnrollOutcome.INDETERMINATE if exc.kind is tp.Kind.INDETERMINATE else None
        if outcome is None:
            raise
        output.emit(f"transport: {exc.category}")
    if outcome is en.EnrollOutcome.ADDED:
        try:
            if session.run("noop").status != 0:
                outcome = en.EnrollOutcome.ENROLLED_UNVERIFIED
        except tp.TransportError as exc:
            if exc.kind in (tp.Kind.INDETERMINATE, tp.Kind.IDENTITY):
                # F3: the enrollment reported ADDED, but the trust store changed afterwards
                # or the verifying host's identity failed: never an ordinary exit 6.
                output.emit(f"transport: {exc.category}")
                outcome = en.EnrollOutcome.INDETERMINATE
            else:
                outcome = en.EnrollOutcome.ENROLLED_UNVERIFIED
    output.emit(f"enrollment: {outcome.label}: {outcome.text}")
    if outcome is en.EnrollOutcome.INDETERMINATE:
        output.emit("retry only after a fresh verify-key/preflight shows the current state and a "
                    "new explicit authorization; no retry state is kept")
    return outcome.exit_code


def cmd_verify_key(ctx: Ctx) -> int:
    """Four separate properties (I2 plan §5, R5); BatchMode success is never reported as
    the server's key-only policy."""
    session = _session(ctx, _network_ready(ctx))
    board = session.run("board")
    if board.status != 0:
        raise tp.TransportError(tp.Kind.REMOTE, "key-only session ran but the identity probe failed")
    probes.board(board.stdout)
    output.emit("(a) key-based authentication: PASS (KEY_ONLY session ran the identity probe; "
                "host key verified against the tool trust store)")
    output.emit("(b) client configured key-only: PASS (argv policy and ssh -G self-check)")
    dropbear = probes.export(session.run("export_dropbear").stdout, "dropbear")
    values = []
    for sec in dropbear:
        for opt in ("PasswordAuth", "RootPasswordAuth"):
            v = sec.option(opt)
            values.append(f"{opt}={v if v in ('on', 'off', '0', '1') else ('unset' if v is None else '<withheld>')}")
    key_only = bool(dropbear) and all(sec.option(o) in ("off", "0") for sec in dropbear
                                      for o in ("PasswordAuth", "RootPasswordAuth"))
    output.emit(f"(c) server configured to reject passwords: {'YES' if key_only else 'NO'} "
                f"(UCI dropbear: {', '.join(values) or 'no section'}; expected NO at S0)")
    probe = tp.Session(site=ctx.site, device=ctx.device, endpoint=session.endpoint,
                       runner=ctx.runner, home=ctx.home)
    methods = probe.probe_methods()
    output.emit(f"(d) server offers: {', '.join(methods)} (method probe without credentials; "
                "expected publickey,password at S0 and publickey only after S1)")
    return EXIT_OK


def cmd_preflight(ctx: Ctx) -> int:
    endpoint = _network_ready(ctx)
    session = _session(ctx, endpoint)
    output.emit("trust store: consistent; ssh effective configuration: compliant")
    b = probes.board(session.run("board").stdout)
    p = ctx.model.platform
    identity_ok = (b["board_name"], b["version"], b["revision"], b["target"]) == \
        (p.board, p.openwrt_version, p.openwrt_revision, p.target)
    output.emit(f"key-only access: OK; platform identity: {'MATCH' if identity_ok else 'DIFFERS'}")
    pending = probes.uci_changes(session.run("uci_changes").stdout)
    txn = probes.txn(session.run("txn").stdout)
    residue = probes.residue(session.run("residue").stdout)
    output.emit(f"pending uci changes: {pending}; /etc/ap-txn: "
                f"{'absent' if txn is None else 'PRESENT'}; residue: "
                f"{'PRESENT' if any(residue.values()) else 'none'}")
    base, binding = _baseline_and_binding(ctx, session, None, required=False)
    output.emit(base)
    output.emit(binding)
    if not identity_ok:
        return EXIT_IDENTITY
    if pending or txn is not None or any(residue.values()):
        return EXIT_DEVIATION
    return EXIT_OK


def cmd_observe(ctx: Ctx) -> int:
    session = _session(ctx, _network_ready(ctx))
    obs = _observe(ctx, session)
    output.emit_lines(present(obs, ctx.model))
    output.emit_lines(cmp.compare_expected(obs.state, ctx.model).lines())
    base, binding = _baseline_and_binding(ctx, session, obs, required=False)
    output.emit(base)
    output.emit(binding)
    reasons = baseline_eligible(obs, ctx.model)
    output.emit("baseline eligibility: " + ("ELIGIBLE for owner review" if not reasons
                                            else "NOT ELIGIBLE: " + "; ".join(reasons)))
    return EXIT_OK if obs.stable else EXIT_REMOTE


def cmd_baseline(ctx: Ctx) -> int:
    if ctx.args.baseline_command == "bind":
        _require_confirm_flag(ctx)
    session = _session(ctx, _network_ready(ctx))
    obs = _observe(ctx, session)
    reasons = baseline_eligible(obs, ctx.model)
    if ctx.args.baseline_command == "propose":
        if reasons:
            raise Refused(EXIT_REFUSED, "observation not eligible: " + "; ".join(reasons))
        output.emit_lines(cmp.proposal_lines(cmp.propose(obs.state, ctx.model)))
        output.emit("approval: edit stages.APPROVED_S0 in a reviewed commit (owner; I2.9); this "
                    "command never approves anything")
        return EXIT_OK
    # bind
    if not st.APPROVED_S0:
        raise Refused(EXIT_REFUSED, "no approved S0 baseline; nothing to bind")
    if reasons:
        raise Refused(EXIT_REFUSED, "observation not eligible: " + "; ".join(reasons))
    comp = cmp.compare_approved(obs.state, st.APPROVED_S0, ctx.model)
    if not comp.matches:
        output.emit_lines(comp.lines())
        raise Refused(EXIT_DEVIATION, "observation does not match the approved baseline")
    _authorize(ctx, "bind", ["baseline bind: create the local S0 binding (approved baseline "
                             "digest, trusted host-key digest, identity facts)",
                             "  the observation matches the approved baseline exactly"])
    bd.create(ctx.site, ctx.device, baseline_digest=cmp.baseline_digest(st.APPROVED_S0),
              host_key_blob=session._trust.record.blob, facts=bd.identity_facts(obs.state),
              home=ctx.home)
    output.emit("baseline binding created (local file; host key digest not printed)")
    return EXIT_OK


def _validated_observation(ctx: Ctx, session):
    obs = _observe(ctx, session)
    if not obs.stable:
        raise Refused(EXIT_REMOTE, "observation inconsistent (changed: " + ", ".join(obs.changed) + ")")
    _baseline_and_binding(ctx, session, obs, required=True)
    return obs


def cmd_validate(ctx: Ctx) -> int:
    if not st.APPROVED_S0:
        raise Refused(EXIT_REFUSED, "no approved S0 baseline; validate refuses")
    session = _session(ctx, _network_ready(ctx))
    obs = _validated_observation(ctx, session)
    if obs.state.txn is not None:
        # R18.2: standalone validate refuses any /etc/ap-txn residue (confirmation-time
        # validation inside a transaction is I3).
        raise Refused(EXIT_REFUSED, "transaction directory /etc/ap-txn present; standalone "
                                    "validate refuses (report only; nothing removed)")
    comp = cmp.compare_stage(obs.state, ctx.model, st.APPROVED_S0, ctx.args.stage)
    output.emit_lines(comp.lines())
    if not comp.matches:
        return EXIT_DEVIATION
    if ctx.args.stage != "S0" and ctx.model.unresolved_decisions():
        return EXIT_UNRESOLVED
    return EXIT_OK


def cmd_plan(ctx: Ctx) -> int:
    if not st.APPROVED_S0:
        raise Refused(EXIT_REFUSED, "no approved S0 baseline; plan refuses")
    session = _session(ctx, _network_ready(ctx))
    obs = _validated_observation(ctx, session)
    blockers = clean_state_reasons(obs)
    if blockers:
        raise Refused(EXIT_REFUSED, "clean state required: " + "; ".join(blockers))
    try:
        source, _ = cmp.detect_stage(obs.state, ctx.model, st.APPROVED_S0)
        lines = cmp.plan_lines(ctx.model, source, ctx.args.stage)
    except cmp.CompareError as exc:
        raise Refused(EXIT_DEVIATION, exc.category) from None
    output.emit_lines(lines)
    return EXIT_UNRESOLVED if ctx.model.unresolved_decisions() else EXIT_OK


def cmd_backup(ctx: Ctx) -> int:
    if ctx.args.backup_command == "status":
        sets = bk.list_sets(ctx.device, ctx.home)
        output.emit(f"backup sets: {len([s for s in sets if not s[0].startswith('<')])}")
        for stem, state in sets:
            output.emit(f"  {stem}: {state}")
        return EXIT_OK
    _require_confirm_flag(ctx)
    if ctx.args.backup_command == "discard-remote-temp":
        return _discard_remote(ctx)
    if not re.fullmatch(cli_args.LABEL_RE, ctx.args.label):
        raise Refused(EXIT_REFUSED, "invalid label (allowed: [a-z0-9-]{1,32})")
    session = _session(ctx, _network_ready(ctx))
    obs = _observe(ctx, session)
    if not obs.stable:
        raise Refused(EXIT_REMOTE, "observation inconsistent; no backup created")
    if st.APPROVED_S0:
        _baseline_and_binding(ctx, session, obs, required=True)
    blockers = clean_state_reasons(obs)
    if blockers:
        raise Refused(EXIT_REFUSED, "clean state required: " + "; ".join(blockers))
    _authorize(ctx, "backup", [
        f"backup create: sysupgrade -b to {bk.REMOTE_ARCHIVE} on the device, transfer, verify",
        f"  local set: ~/Downloads/{ctx.device}/config-backups/ (label {ctx.args.label})",
        "  the remote temporary archive is removed only after the local set is complete"])
    try:
        result = bk.create(session, obs, device=ctx.device, label=ctx.args.label, home=ctx.home,
                           model=ctx.model)
    except bk.BackupError as exc:
        raise Refused(exc.kind.value, exc.category) from None
    output.emit_lines(result.lines())
    return result.exit_code


def _discard_remote(ctx: Ctx) -> int:
    session = _session(ctx, _network_ready(ctx))
    reply = session.run("backup_stat", stdout_cap=4096)
    state = bk.parse_stat(reply.stdout) if reply.status == 0 else None
    if state is None:
        raise Refused(EXIT_REMOTE, "remote temporary archive state unreadable")
    if state == "absent":
        output.emit("remote temporary archive: absent (nothing to discard)")
        return EXIT_OK
    if state == "unsafe":
        raise Refused(EXIT_DEVIATION, "remote temporary path is not a regular root-owned file; "
                                      "never removed by the tool")
    size, sha = state
    _authorize(ctx, "discard", [f"discard-remote-temp: remove {bk.REMOTE_ARCHIVE} on the device",
                                f"  size {size} bytes; removed only if type, owner, size and "
                                "SHA-256 are unchanged at removal time"])
    outcome = bk.remove_remote(session, sha, size)
    output.emit(f"remote temporary archive: {outcome}")
    return {"removed": EXIT_OK, "absent": EXIT_OK, "mismatch": EXIT_DEVIATION,
            "failed": EXIT_REMOTE}.get(outcome, 11)


def cmd_package(ctx: Ctx) -> int:
    p = ctx.model.platform
    if ctx.args.package_command == "manifest":
        _require_confirm_flag(ctx)
        _authorize(ctx, "manifest", ["package manifest: record name, size and SHA-256 of every "
                                     "*.apk in the directory (local integrity only)"])
        n = packages.create_manifest(Path(ctx.args.dir), Path(ctx.args.manifest),
                                     release=p.openwrt_version, target=p.target)
        output.emit(f"manifest created for {n} files: local integrity only; NOT authenticity")
        return EXIT_OK
    problems = packages.verify(Path(ctx.args.dir), Path(ctx.args.manifest),
                               release=p.openwrt_version, target=p.target)
    for prob in problems:
        output.emit(f"  FAIL {prob}")
    output.emit("local manifest integrity: " + ("PASS" if not problems else "FAIL")
                + "; package authenticity: NOT VERIFIED (APK v3 signature chain verified on the "
                  "device only in a reviewed procedure)")
    return EXIT_OK if not problems else EXIT_DEVIATION


HANDLERS = {"localnet": cmd_localnet, "trust": cmd_trust, "auth-methods": cmd_auth_methods,
            "enroll-key": cmd_enroll, "verify-key": cmd_verify_key, "preflight": cmd_preflight,
            "observe": cmd_observe, "baseline": cmd_baseline, "validate": cmd_validate,
            "plan": cmd_plan, "backup": cmd_backup, "package": cmd_package}


def dispatch(args, model, repo_root: Path, runner=None, home: Path | None = None,
             confirm=None, environ=None) -> int:
    ctx = Ctx(args=args, model=model, repo_root=repo_root, runner=runner or PosixRunner(),
              home=Path(home) if home is not None else paths.home_dir(), confirm=confirm,
              environ=environ)
    try:
        return HANDLERS[args.command](ctx)
    except Refused as exc:
        output.error(f"refused: {exc.category}")
        return exc.code
    except tp.TransportError as exc:
        output.error(f"{exc.kind.name.lower()}: {exc.category}")
        return exc.kind.value
    except trust.TrustError as exc:
        output.error(f"identity/trust: {exc.category}")
        return EXIT_IDENTITY
    except paths.PathSafetyError as exc:
        output.error(f"refused: unsafe local path ({exc.category})")
        return EXIT_REFUSED
    except (ln.LocalnetError, en.EnrollError, bd.BindingError, packages.PackageError,
            cmp.CompareError) as exc:
        output.error(f"refused: {exc.category}")
        return EXIT_REFUSED
    except probes.ObservationError as exc:
        output.error(f"remote/protocol: {exc.category}")
        return EXIT_REMOTE
