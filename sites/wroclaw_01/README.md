# Site wroclaw_01

Multi-floor house in Wroclaw, Poland (~180 m², basement and workshop). Internet via a
roof-mounted 5G modem. Ethernet cabling between floors is available.

**Stage:** bootstrap. A temporary MikroTik lab network (`hex` + `hap`) runs behind the existing
Xiaomi home router using NAT. It is **not** a secured production environment: VLANs,
management isolation and default-deny policies are not implemented. Untrusted experimental
devices must not be connected yet.

**Target:** the network architecture (VLANs, firewall policy, OpenWrt access points,
autonomous Lab, hidden Management Wi-Fi, DNS) is approved but **not implemented**; see
[docs/target-architecture.md](docs/target-architecture.md).

## Navigation

| File | Content |
|---|---|
| [inventory.yaml](inventory.yaml) | Hardware, status, verified vs. reported specs |
| [docs/architecture.md](docs/architecture.md) | Current architecture, findings, hardening records, decisions, open questions |
| [docs/target-architecture.md](docs/target-architecture.md) | Approved target network architecture and migration roadmap (not implemented) |
| [docs/bootstrap-history.md](docs/bootstrap-history.md) | Snapshot timeline and lessons learned |
| [docs/recovery.md](docs/recovery.md) | Maintenance access and recovery procedures |
| [docs/infra-node.md](docs/infra-node.md) | Infrastructure Node provisioning and hardware acceptance record |
| [TODO.md](TODO.md) | Implementation progress for this site |
| `network/<device>/observed/` | Sanitized RouterOS configuration snapshots |

## Configuration snapshots

Authoritative current baselines (observed state after I1–I11, 2026-12-05, not deployment
scripts):

- `network/hex/observed/hex-recovery-ready-7.24.7.rsc`
- `network/hap/observed/hap-recovery-ready-7.24.7.rsc`

All other snapshots are historical; `*-hardened-7.24.7.rsc` is the previous baseline (after
I1–I8) and `*-baseline-7.24.7.rsc` the pre-hardening baseline.
Text exports do not contain users, passwords or SSH keys (see `docs/architecture.md` §3.8).
Raw exports and binary backups exist only locally in `network/<device>/` and are excluded
from Git.
