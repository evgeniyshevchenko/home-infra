# home-infra

Infrastructure as Code monorepo for independent home infrastructure sites.

The goal is secure, reliable, energy-efficient home infrastructure built with production
engineering practices: managed networking, VLAN segmentation, default-deny firewalling,
centralized DNS filtering, monitoring, documented recovery, and isolated environments for
experiments.

> **Status (2026-12-07):** the `wroclaw_01` network is deployed and operational: direct 5G WAN
> on the MikroTik router, VLAN segmentation with default-deny firewall policies, management
> isolation, and two OpenWrt Xiaomi access points plus the Lab AP in the approved topology
> (Milestone 8 closed). On the infrastructure node, Docker and AdGuard Home DNS filtering
> (relayed through the router, not strict enforcement) are deployed (Milestone 9 in
> progress); monitoring, logging and other services are not. Several acceptance, recovery and
> restore tests remain open as follow-ups. Nothing in this repository should be read as a description
> of a hardened environment unless it explicitly says so.

## Principles

- **Production first, experiments second.** Experimental workloads never become a dependency
  of household services (DNS, DHCP, routing, Wi-Fi).
- Simplicity, reliability, security and maintainability over premature optimization.
- **KISS (Keep It Simple):** additional services, scripts, automation and security mechanisms
  address demonstrated requirements, not speculative ones. KISS never weakens established
  network isolation or security requirements.
- Every tool must solve a concrete problem that justifies its operational cost.
- Observed state, desired state and secrets are kept strictly apart
  (see [docs/conventions.md](docs/conventions.md)).
- Every disruptive change has preconditions, validation, rollback and a recovery path.

## Sites

Each site is an independent physical location under `sites/{city}_{site_id}/`. A change to one
site never affects another.

| Site | Location | Status |
|---|---|---|
| [`wroclaw_01`](sites/wroclaw_01/README.md) | Wroclaw, Poland | Network operational; AdGuard Home (relay) on the infrastructure node (2026-12-07) |

## Repository layout

```
.
├── README.md            # this file
├── CLAUDE.md            # rules for Claude Code
├── TODO.md              # repository-wide and cross-site tasks
├── docs/                # cross-site conventions, security, backups, addressing
├── scripts/             # helper tools (Python, standard library only), incl. openwrt_ap/
├── tests/               # unit tests for scripts/ (synthetic data and local fake executables only)
└── sites/<site>/        # one directory per physical location
    ├── README.md        # site overview and navigation
    ├── TODO.md          # site implementation progress
    ├── inventory.yaml   # hardware inventory
    ├── docs/            # architecture, history, recovery
    ├── network/<device>/
    │   ├── observed/    # sanitized configuration snapshots (tracked)
    │   └── desired/     # reviewed configuration source and scripts (tracked; applied manually)
    └── servers/<device>/
        └── desired/     # reviewed server configuration, e.g. Docker, Compose (tracked; applied manually)
```

`network/<device>/desired/` exists only where reviewed content exists (`hex`, 2026-12-06;
`xiaomi_01` `ap.toml`, 2026-12-06). The OpenWrt AP site profile is
`sites/<site>/network/openwrt-ap.toml`. `servers/<device>/desired/` exists for `infra_node`
(2026-12-07); server application data and generated application configuration are never
tracked. Directories such as `common/` and `services/` will be added when the corresponding
work starts.

## Documentation

- [docs/conventions.md](docs/conventions.md) — naming, state categories, snapshot workflow.
- [docs/security.md](docs/security.md) — security principles, secrets, change safety.
- [docs/backup-and-recovery.md](docs/backup-and-recovery.md) — backup types and recovery policy.
- [docs/addressing.md](docs/addressing.md) — multi-site IP addressing and naming convention (approved).
- [docs/openwrt-ap-provisioning.md](docs/openwrt-ap-provisioning.md) — OpenWrt AP provisioning
  tool (AD-34; I1/I2 implemented; I3–I6 automation superseded by manual deployment, AD-38).
- Site documentation: start at `sites/<site>/README.md`.

## Workflow

1. Requirements → 2. Architecture → 3. Implementation plan → 4. Owner review →
5. Approved repository changes → 6. Code/configuration review → 7. Validation →
8. Explicit deployment approval → 9. Controlled deployment → 10. Post-deployment
verification → 11. Documentation update.

Roles: the owner makes decisions, deploys, commits and pushes, and controls all secrets.
ChatGPT assists with architecture and reviews. Claude Code inspects the repository, proposes
plans, and makes approved repository changes (see [CLAUDE.md](CLAUDE.md)).

## Security expectations

- No passwords, Wi-Fi keys, private keys, tokens or other credentials in Git.
- No binary RouterOS backups (`*.backup`) in Git.
- Raw RouterOS exports stay local; only sanitized copies are tracked.

## Local validation (before every commit)

Validation is local and started manually by the owner. There is no CI/CD, no Git hook and no
external scanning service (owner decision). Run from the repository root:

```sh
# Unit tests (standard library only)
python3 -m unittest discover -s tests -v

# Sanitized RouterOS snapshots: must exit 0
python3 scripts/sanitize_rsc.py --check sites/*/network/*/observed/*.rsc

# OpenWrt AP desired state: exit 0 (exit 7 only while an owner decision is unresolved)
# (-B: no bytecode caches, so the run writes no files at all)
python3 -B -m scripts.openwrt_ap --site wroclaw_01 --device xiaomi_01 check

# Server desired configuration: JSON must parse. YAML files are reviewed manually (no YAML
# parser in the standard library); a YAML syntax check is not Docker Compose validation —
# `sudo docker compose config` runs only on the server, by the owner
python3 -m json.tool sites/wroclaw_01/servers/infra_node/desired/docker/daemon.json > /dev/null

# The device-facing I2 commands (docs/openwrt-ap-provisioning.md §13) are not part of local
# validation: they are run only by the owner, with explicit authorization.

# Git hygiene: backups, raw exports, .DS_Store and __pycache__ must be ignored (!!),
# observed/*.rsc must be eligible; `git add -n` is a dry run and stages nothing
git status --short --ignored
git ls-files
git add -n .
```

The sanitizer is defense in depth; its behavior and limitations are described in
[docs/conventions.md](docs/conventions.md#sanitizer). Automated checks do not replace manual
review: read every sanitized export and every other file of the commit before committing.

## Primary branch

`main`.
