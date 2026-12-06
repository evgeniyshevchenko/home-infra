# Site wroclaw_01

Multi-floor house in Wroclaw, Poland (~180 m², basement and workshop). Internet via a
roof-mounted 5G modem. Ethernet cabling between floors is available.

**Stage:** VLAN segmentation implemented on `hex`, `hap` and `infra_node` (2026-12-05; see
[docs/vlan-migration.md](docs/vlan-migration.md)). The MikroTik network still runs behind the
existing Xiaomi home router (double NAT). Pending: the Xiaomi OpenWrt access points, the
direct ZTE WAN connection, the service-specific firewall exceptions, DNS filtering and the
infrastructure services; several acceptance and recovery tests are open (`TODO.md`).

**In progress (Milestone 8, checkpoint 2026-12-06):** `xiaomi_02` runs OpenWrt 25.12.6 as a
managed Layer 2 access point with the `Zeon-` SSIDs, connected directly to `hex` `ether2` as
an interim topology (AD-16 target unchanged); `xiaomi_01` is still on stock firmware. See
[docs/xiaomi-openwrt-migration.md](docs/xiaomi-openwrt-migration.md).

**Target:** the network architecture (VLANs, firewall policy, OpenWrt access points,
autonomous Lab, visible Management Wi-Fi, DNS) is approved and **partly implemented**; see
[docs/target-architecture.md](docs/target-architecture.md).

## Navigation

| File | Content |
|---|---|
| [inventory.yaml](inventory.yaml) | Hardware, status, verified vs. reported specs |
| [docs/architecture.md](docs/architecture.md) | Current architecture, findings, hardening records, decisions, open questions |
| [docs/target-architecture.md](docs/target-architecture.md) | Approved target network architecture and migration roadmap (partly implemented) |
| [docs/vlan-migration.md](docs/vlan-migration.md) | VLAN segmentation and network migration record (Milestone 7, 2026-12-05) |
| [docs/xiaomi-openwrt-migration.md](docs/xiaomi-openwrt-migration.md) | `xiaomi_02` OpenWrt migration and Layer 2 AP configuration (Milestone 8, in progress) |
| [docs/bootstrap-history.md](docs/bootstrap-history.md) | Snapshot timeline and lessons learned |
| [docs/recovery.md](docs/recovery.md) | Maintenance access and recovery procedures |
| [docs/infra-node.md](docs/infra-node.md) | Infrastructure Node provisioning and hardware acceptance record |
| [TODO.md](TODO.md) | Implementation progress for this site |
| `network/<device>/observed/` | Sanitized RouterOS configuration snapshots |

## Configuration snapshots

Authoritative current baselines (observed state after I1–I12, 2026-12-05, not deployment
scripts):

- `network/hex/observed/hex-vlan-ready-7.24.7.rsc`
- `network/hap/observed/hap-vlan-ready-7.24.7.rsc`

All other snapshots are historical; `*-recovery-ready-7.24.7.rsc` is the previous (bootstrap)
baseline after I1–I11, `*-hardened-7.24.7.rsc` the baseline after I1–I8 and
`*-baseline-7.24.7.rsc` the pre-hardening baseline.
Text exports do not contain users, passwords or SSH keys (see `docs/architecture.md` §3.8).
Raw exports and binary backups exist only locally in `network/<device>/` and are excluded
from Git.

No sanitized OpenWrt configuration snapshots exist yet (`xiaomi_02`); the `xiaomi_02` stock
firmware dumps, OpenWrt images and configuration archives (sensitive, AD-31) stay outside the
repository. The `hap` SSIDs and Management password changed after `hap-vlan-ready-7.24.7`
(2026-12-06); a fresh `hap` export is pending.
