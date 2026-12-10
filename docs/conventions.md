# Conventions

## Naming

- Sites: `{city}_{site_id}`, lowercase, e.g. `wroclaw_01`. The suffix only distinguishes
  directories; it is **not** the numeric network site identifier (see `addressing.md`).
- Devices: short lowercase identifiers, used consistently in file names, inventory and docs:
  `hex`, `hap`, `xiaomi_01`, `xiaomi_02`.
- Files and directories: English, lowercase, `-` or `_` as already used in the path.

## State categories

| Category | Location | In Git |
|---|---|---|
| Binary recovery backups (`*.backup`) | `sites/<site>/network/<device>/`; since 2026-12-09 outside the repository in `~/Downloads/<device>/config-backups/<date>/` (0700, files 0600, with `SHA256SUMS`) | never |
| Raw RouterOS exports (`*.rsc`) | as for binary backups | no (ignored) |
| Sanitized observed snapshots | `sites/<site>/network/<device>/observed/` | yes |
| Desired configuration source and scripts | `sites/<site>/network/<device>/desired/` | yes, after review |
| Server desired configuration (Docker daemon, Compose files) | `sites/<site>/servers/<device>/desired/` | yes, after review |
| Server application data (persistent volumes, generated application configuration) | on the server only | never |
| Server application backups (archives of Compose file, configuration and data) | on the server in `~/config-backups/<service>/<date>/`, copy on the admin MacBook in `~/Downloads/<device>/config-backups/<service>/<date>/` (0700, files 0600, with `SHA256SUMS`) | never |
| Reusable templates and components | `common/` (future) | yes |
| Operational documentation | `docs/`, `sites/<site>/docs/` | yes |
| Secrets and credentials | owner's password manager, outside the repo | never |

Rules:

- **Observed** snapshots describe what a device looked like at a point in time. They are
  evidence, not intent, and are never imported into a device.
- **Desired** configuration is written by hand, reviewed, and must be safe to apply
  (idempotent where possible, with preconditions and rollback). It is applied manually by the
  owner; nothing is deployed automatically, and `desired/` does not describe the whole
  infrastructure declaratively. A file may hold a complete configuration fragment or only the
  source body of a device script (e.g. a RouterOS `/system script` `source`); the file or the
  site documentation must state which, and installation commands, preconditions, validation and
  rollback are documented in the site documentation. A script body is never `/import`ed as
  configuration. First entry: `sites/wroclaw_01/network/hex/desired/wan-upstream-sync.rsc`
  (2026-12-06).
- Raw exports and binary backups are local-only, sensitive artifacts (table above); they never
  move into `observed/` or `desired/` unsanitized or unreviewed.
- `desired/*.rsc` files are included in `scripts/sanitize_rsc.py --check` and in leak scans.
  A passing check does not prove RouterOS syntax or deployment correctness.
- OpenWrt access points use TOML desired state (`docs/openwrt-ap-provisioning.md`): a site
  profile `sites/<site>/network/openwrt-ap.toml` (shared AP policy) and one final-state file
  per device, `sites/<site>/network/<device>/desired/ap.toml`. Both are validated by
  `python3 -m scripts.openwrt_ap ... check` (generic schema and approved architecture). They
  contain credential references (`secret_ref`) only, never values; temporary provisioning
  conditions are lifecycle overlays in code, not part of the files. They are not covered by the
  RouterOS sanitizer; the tool rejects secret material and MAC addresses, and they are included
  in leak scans.
- OpenWrt controller (transport) settings live in `sites/<site>/network/openwrt-ap-controller.toml`
  (identity path and key type only; no key material). They are not desired device state and
  not part of `desired_sha256` (`docs/openwrt-ap-provisioning.md` §16).
- Local controller state of the OpenWrt tool (trust store, baseline binding) lives outside the
  repository in `~/.local/state/home-infra/<site>/<device>/` (0700, files 0600). Host keys,
  fingerprints and binding digests never enter Git or review artifacts.
- OpenWrt configuration backups created by the tool live outside the repository in
  `~/Downloads/<device>/config-backups/` (0700). They are sensitive (they contain credentials)
  and never enter Git; a backup is not restorable until a restore has been tested.
- Approval as code: an owner-approved OpenWrt S0 baseline is a reviewed Git change of
  `stages.APPROVED_S0` (I2.9); no tool command approves anything by itself. Mutating tool
  commands require, in every run, `--confirm`, an interactive terminal, a printed summary and
  a typed phrase naming the operation and device.
- Server desired configuration (`sites/<site>/servers/<device>/desired/`, first entry
  `infra_node`, 2026-12-07) holds reviewed files such as `/etc/docker/daemon.json` and
  Compose files, applied manually by the owner. It never contains credentials, password
  hashes, generated application configuration (e.g. `AdGuardHome.yaml`), query logs or
  persistent data; `.gitignore` excludes the AdGuard Home data directories
  (`adguardhome/work/`, `adguardhome/conf/` below `servers/`), `AdGuardHome.yaml` and `.env`
  files. Exclusions are scoped per service: a new service with persistent data gets its own
  narrow rule, so that declarative configuration in directories named `conf/` or `work/` stays
  trackable. A file that mirrors a deployed configuration with an unpinned image tag records
  that configuration; it is not a version-pinned, fully reproducible deployment. These files are not covered by the RouterOS
  sanitizer; they are included in leak scans. Host paths are documented in the site docs.
- Historical snapshots are kept as they are; they document how the configuration evolved.

## RouterOS snapshot workflow

1. Export on the device (`/export file=<device>-<stage>`; RouterOS 7 hides sensitive values
   by default — never use `show-sensitive` for files that may reach the repository).
2. Create a binary backup at the same time if the snapshot marks a recovery point.
3. Copy both files to `sites/<site>/network/<device>/` with unchanged names.
4. Sanitize:

   ```sh
   python3 scripts/sanitize_rsc.py sites/<site>/network/<device>/<file>.rsc
   python3 scripts/sanitize_rsc.py --check sites/<site>/network/<device>/observed/<file>.rsc
   ```

   Exit status `1` means nothing was written; see [Sanitizer](#sanitizer).
5. Review the sanitized file manually and add an entry to the site's
   `docs/bootstrap-history.md` (or a later history document).

File naming: `<device>-<stage>[-<routeros-version>].rsc`, e.g. `hex-baseline-7.24.7.rsc`.
Existing historical names are kept as they are.

### Sanitizer

`scripts/sanitize_rsc.py` is a lightweight, standard-library defense-in-depth tool. It is
**not** a comprehensive secret scanner, and a passing check does not prove a file is free of
secrets. Manual review of every sanitized export before committing is mandatory.

**Inputs and outputs.** Only regular `.rsc` files are accepted, in both modes. `.backup` files,
other file types, symbolic links and missing files are rejected, and the whole batch is
validated before any file is read. Outputs go only into an `observed/` directory; symlinked
or non-directory output locations, outputs that would overwrite an input, and inputs that are
already in `observed/` are rejected. Inputs are never modified. Sanitize mode verifies every
redacted output with the same rules as `--check` and writes the batch (atomically, per file)
only if every output passes; otherwise nothing is written and existing snapshots stay as they
are. Output is deterministic, idempotent and keeps original line endings.

**Redacted** (placeholders `<REDACTED>`, `<REDACTED-MAC>`, `<REDACTED-SECRET>`,
`MikroTik-<REDACTED>`):

- `# serial number = ...` and `# software id = ...` header values;
- MAC addresses (`AA:BB:CC:DD:EE:FF`) and factory SSIDs (`MikroTik-XXXXXX`);
- values of identifier properties: `client-id` (DHCP leases and clients; e.g. an RFC 4361
  IAID/DUID, which the MAC pattern does not match), replaced with `<REDACTED>`. Same value
  parsing and fail-closed rules as for credentials; findings are reported as
  `identifier assignment (client-id)` or `ambiguous identifier value (client-id)`;
- values of credential properties: `password`, `passphrase`, `secret`, `key`, `psk`, `token`,
  `api-key`, `private-key`, `pre-shared-key`, `preshared-key`, `auth-key`,
  `authentication-key`, `management-protection-key`, `static-sta-private-key`,
  `static-key-0`…`static-key-3`, and any property ending in `-password`, `-passphrase`,
  `-secret`, `-private-key`, `-pre-shared-key`, `-preshared-key`, `-psk`, `-token`,
  `-api-key`, `-md5-key` or `-auth-key` (e.g. `wpa2-pre-shared-key`, `ipsec-secret`,
  `tcp-md5-key`). Supported value formats: quoted strings with escapes (`\"`, `\\`, hex
  escapes such as `\3F`) and bare tokens with escapes, including LF or CRLF line continuations
  directly after `=` and inside the value. The whole value is replaced; continuations before
  the value are kept. Empty values and existing placeholders are left as they are.

**Fail closed** (reported as `ambiguous credential value`, `ambiguous identifier value` or
`unterminated quoted string`;
never partially redacted): unterminated quotes or quotes spanning raw line breaks, `"` inside
a bare value, escaped whitespace (`\` followed by a space or tab), a trailing `\` or
continuation at the end of the file or value, and a value directly followed by another token.

**Flagged for manual review** (not redacted, because free text cannot be redacted safely):

- in `#` comment lines, in any quoted string that is not itself a credential value
  (`comment=`, script `source=`, scheduler `on-event=` and other script or free-text fields)
  and in bare `comment=` values: a credential-like word (`password`, `passwd`, `passphrase`,
  `secret`, `token`, `api-key`/`api_key`, `psk`, `pre-shared-key`, `private-key`,
  `auth-key`) followed by `=` or `:` and a value, and `Bearer <token>`;
- anywhere: URLs with embedded credentials (`scheme://user:password@host`).

Descriptive text such as `rotate the password monthly` is not flagged. There is no allowlist:
if a harmless line is flagged, remove the content on the device or adjust the heuristic in a
reviewed change with a test.

Approved by the owner (2026-12-03): fail closed without an allowlist, and suffix-based
credential names even where that redacts a harmless value (e.g. a boolean `*-password`
property).

**Exit status:** `0` clean (sanitize: written, possibly with redaction warnings); `1`
sensitive, ambiguous or suspicious content (sanitize: nothing written); `2` invalid
arguments or unsafe input/output paths (nothing read or written). Reports contain only file,
line number and finding type, never values.

**Known limitations:**

- Assumes RouterOS export formatting: wraps between tokens are written as `<space>\`, wraps
  inside a token as `\` without a preceding space, and indentation after a continuation is
  not part of the value.
- Only the listed property names are treated as credentials; unknown or future RouterOS
  secret properties with other names are not recognized.
- Only `client-id` is treated as an identifier property. Other host identifiers (e.g. a
  DHCPv6 `duid`, host names in leases) are not recognized; extend the list in a reviewed change
  with a test when such a property appears in an export.
- Secrets in free text that do not have a `name=value` / `name: value` shape (e.g. a bare
  passphrase in a comment or an interface name) cannot be detected.
- Certificates, keys or credentials stored in files on the device are out of scope; exports
  made with `show-sensitive` must never be used.
- Credentials inside scripts are flagged, not redacted.
- Validation and writing are not atomic as a whole (local single-user tool).

The required local validation commands are listed in the root `README.md`.

## Status vocabulary

Used in inventory and documentation:

- Hardware: `available`, `ordered`, `planned`.
- Facts: `verified` (observed in exports or measured), `reported` (stated by owner or seller,
  not independently verified), `unverified` (must be checked).
- Decisions: `proposal`, `approved`, `implemented`, `deferred`.

## TODO files

Markdown checkboxes. Root `TODO.md` holds repository-wide and cross-site work; each site's
`TODO.md` holds that site's work. A task lives in exactly one file.

## Line endings

`.rsc` files keep their original CRLF line endings (`.gitattributes`: `*.rsc -text`).
