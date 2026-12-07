# TODO — repository-wide

Site-specific work is tracked in `sites/<site>/TODO.md`.

Legend: `[x]` done · `[ ]` planned · `[ ] (blocked: ...)` · `[ ] (deferred)`

## Repository

- [x] Create private Git repository and clone it locally.
- [x] Exclude binary RouterOS backups and macOS metadata via `.gitignore`.
- [x] Ignore raw RouterOS exports; track sanitized copies in `observed/`.
- [x] Preserve `.rsc` line endings via `.gitattributes`.
- [x] Add `scripts/sanitize_rsc.py` with unit tests.
- [x] Initial documentation (README, CLAUDE.md, conventions, security, backups, addressing proposal).
- [x] Rename local branch `master` to `main` (owner).
- [x] Sanitizer remediation from the initial code review: input/output path validation,
  fail-closed credential parsing, suspicious free-text detection, extended credential
  coverage, verified output before writing (in the initial commit).
- [x] Regression tests for the sanitizer remediation (in the initial commit).
- [ ] Manual review of all sanitized exports and commit candidates (owner, mandatory; mark
  done only on explicit owner confirmation).
- [x] Initial commit and push (owner).

## Cross-site architecture

- [x] Approve multi-site addressing convention (`docs/addressing.md`) and numeric network site
  IDs (2026-12-03; `wroclaw_01` = 69).
- [ ] Corporate VPN compatibility with `10.69.0.0/16`: no explicit overlap found in the
  currently observed routes (not a guarantee); verify before and after the migration.
- [ ] Reservations for VPN/transit and inter-site tunnel addressing (`docs/addressing.md`
  decision 5).
- [ ] Define where reusable components live (`common/`) once a second consumer exists.
- [ ] Multi-site WireGuard connectivity (deferred).

## Backups

- [ ] Define backup retention policy.
- [ ] Choose encrypted off-device backup storage.
- [ ] Document and perform a first restore test (e.g. on spare hardware or Netinstall).

## Tooling

- [ ] Define concrete requirements for configuration validation and network tests.
- [ ] Automated deployment (deferred). The manual, owner-run OpenWrt AP provisioning tool
  (AD-34, `docs/openwrt-ap-provisioning.md`) is not automated deployment. Its automated I3–I6
  stages were superseded by manual deployment (AD-38, 2026-12-07); the I1/I2 tooling is kept
  (`sites/wroclaw_01/TODO.md`, Step 7).
- [ ] Ansible / Terraform / Proxmox / k3s / GitOps (deferred until justified).
