# CLAUDE.md

Persistent rules for Claude Code in this repository. Project details live in `README.md`,
`docs/` and `sites/<site>/`; do not duplicate them here.

## Project

- Private IaC monorepo for independent home infrastructure sites: `sites/{city}_{site_id}/`.
- Only `wroclaw_01` exists. Devices there: `hex` (MikroTik hEX refresh, central router),
  `hap` (MikroTik hAP ac lite, lab AP), `xiaomi_01`, `xiaomi_02`. Use these identifiers
  everywhere.
- Principle: **production first, experiments second.** Experimental systems (AI node, lab
  devices) must never become dependencies of household services.
- Do not introduce new tools (Ansible, Terraform, Proxmox, k3s, ...) unless a concrete problem
  requires them and the owner approves.

## Language

- Repository content (docs, code, comments, configuration comments, file names): English.
- Communication with the owner: English (owner decision, 2026-12-03).

## Repository conventions

- State categories and their locations are defined in `docs/conventions.md`. Keep observed
  state (`network/<device>/observed/`: sanitized evidence of actual device configuration),
  desired state (`network/<device>/desired/`: reviewed, version-controlled configuration
  source and scripts; applied manually by the owner, never deployed automatically, and not a
  declarative description of the whole infrastructure),
  secrets (never in repo), and raw exports and binary backups (local-only sensitive artifacts)
  strictly separate.
- Raw RouterOS exports are snapshots of observed state, not deployment scripts. Never treat
  them as idempotent or safe to import.
- Preserve original filenames of exports and backups.
- Create directories only when they get real content. No placeholders or speculative
  abstractions.
- TODO tracking: repository-wide tasks in `/TODO.md`, site tasks in `sites/<site>/TODO.md`.
  No duplicates.

## Security

- Never commit or print passwords, Wi-Fi keys, private keys, tokens or other credentials.
- If sensitive data is found, report its type and location only, never the value.
- Before proposing a commit of configuration snapshots, run the sanitizer tests and
  `scripts/sanitize_rsc.py --check`, then review the files manually.
- Clearly separate verified facts, owner-reported facts, assumptions and proposals.
  Never describe a planned control as implemented.

## Backups

- Never read, decode, parse or modify `*.backup` files. Computing checksums for integrity
  verification is allowed.
- Never commit or force-add `*.backup` files or raw `.rsc` exports.
- Never delete, move, rename or overwrite existing exports or backups.
- A backup is not considered restorable until a restore has been tested.

## Approval required (explicit, per action)

Claude Code must not, without explicit owner approval for that specific action:

- connect to any network device or live system;
- change live infrastructure or deploy configuration;
- stage, commit or push (the owner does this);
- delete, move or rename existing files;
- change VLAN IDs, subnets or other decisions marked as proposals;
- add dependencies or new technologies.

Use Plan Mode before implementation. Keep changes focused and reviewable.

## Infrastructure changes

Follow the 11-step workflow in `README.md`. Every potentially disruptive network change must
include preconditions, expected results, validation commands, rollback instructions and a
recovery procedure. Treat these as high risk for loss of management access: firewall, VLAN
filtering, bridge, management IP, DHCP, wireless, RouterOS and RouterBOOT updates. Account for
Safe Mode limitations and reboots; validate persistence after reboot and after firmware
updates (see `sites/wroclaw_01/docs/bootstrap-history.md`).

## Testing and validation

- Python 3, standard library and `unittest` unless the owner approves a dependency.
- Run: `python3 -m unittest discover -s tests -v` and
  `python3 scripts/sanitize_rsc.py --check sites/*/network/*/observed/*.rsc`
  (full local validation list: `README.md`).
- Security-relevant tooling gets tests before it is used on real data.
- The sanitizer must fail closed: never partially redact, never publish unverified output.
- Validation is local and manually initiated. Do not add CI/CD, `.github/`, Git hooks or
  external secret-scanning services (owner decision, 2026-12-03).

## Uncertainty

If information is missing or exports disagree with documentation, report the discrepancy and
document the open question. Do not invent details and do not silently "fix" exports.
