# Site wroclaw_01

Multi-floor house in Wroclaw, Poland (~180 m², basement and workshop). Internet via a
roof-mounted 5G modem. Ethernet cabling between floors is available.

**Stage (2026-12-07): network deployed and operational; Milestone 8 closed.** The approved
network architecture runs in the AD-16 target topology: ZTE MC889 → `hex` `ether1`; `hex`
`ether2` → `xiaomi_01` (OpenWrt Layer 2 AP, `10.69.99.3`) → `lan1` → `xiaomi_02` (OpenWrt
Layer 2 AP, `10.69.99.4`); `hex` `ether3` → `hap` (Lab AP, `10.69.99.2`); `ether4` and
`ether5` are the designated Infrastructure and Compute access ports. `xiaomi_01` was
deployed manually through stages S0–S5 (AD-38, superseding the automated I3–I6 plan); see
[docs/xiaomi-openwrt-migration.md](docs/xiaomi-openwrt-migration.md) §28. Non-blocking
follow-ups (bufferbloat, channel optimization, cross-AP Guest isolation, firewall matrix,
Failsafe and restore tests) are listed in `TODO.md`.

**Milestone 9 (in progress, 2026-12-07):** `infra_node` (Lenovo M715q, `10.69.50.11`) runs
Docker Engine and AdGuard Home; the `hex` resolver relays DNS to it (AD-39; not strict DNS
enforcement, fallback untested). Monitoring, logging and the other infrastructure services
are not deployed; the agreed direct per-VLAN DNS design is not implemented. `compute_node`
is connected to `ether5` and powered on (DHCP `10.69.70.199`) but not configured; Compute
workloads are not deployed. See [docs/infra-node.md](docs/infra-node.md) §13–§14. **Next
operational task:** secure Bitaxe connectivity in IoT VLAN 30 (not started).

**2026-12-08:** the ZTE Web UI (`http://192.168.254.1`) is reachable from the Management
VLAN only (I19, AD-40); an initial Internet performance investigation is recorded in
[docs/wan-migration.md](docs/wan-migration.md) §14 (root cause not established; follow-ups in
`TODO.md`).

**2026-12-09:** fresh `hex` and `hap` backups and sanitized snapshots (restore not tested);
`xiaomi_02` `lan1` and `lan2` serve wired Home devices since 2026-12-08 (AD-41).

**2026-12-10:** a fresh `xiaomi_02` configuration backup and a first AdGuard Home backup
([docs/infra-node.md](docs/infra-node.md) §14.3). All five current infrastructure targets
now have backup artifacts. No restore has been tested, so the site is not recovery-tested.

**AdGuard Home dashboard:** from `Zeon-Management`, `ssh -N -L 127.0.0.1:3000:127.0.0.1:3000 infra`,
then `http://localhost:3000`; full procedure in
[docs/infra-node.md §14.1](docs/infra-node.md#141-adguard-home-dashboard-access-ssh-tunnel).

Historical stage notes (2026-12-05 and 2026-12-06):

**Stage:** VLAN segmentation implemented on `hex`, `hap` and `infra_node` (2026-12-05; see
[docs/vlan-migration.md](docs/vlan-migration.md)). Since 2026-12-06 the ZTE MC889 is
connected directly to `hex` `ether1`: the `xiaomi_01` routing and NAT layer is removed from the
WAN path (ZTE operating mode and operator-side NAT not verified); see
[docs/wan-migration.md](docs/wan-migration.md). Pending: the `xiaomi_01` OpenWrt access point,
the service-specific firewall exceptions, DNS filtering and the infrastructure services;
several acceptance and recovery tests are open (`TODO.md`).

**In progress (Milestone 8, checkpoint 2026-12-06):** `xiaomi_02` runs OpenWrt 25.12.6 as a
managed Layer 2 access point with the `Zeon-` SSIDs, connected directly to `hex` `ether2` as
an interim topology (AD-16 target unchanged). Since 2026-12-06 `xiaomi_01` runs OpenWrt 25.12.6.
It is not yet configured, sits on a temporary isolated provisioning network through `hap` (`hap`
disconnected from `hex`, `hap` Lab DHCP server disabled) and is not recovery-ready (I16). See
[docs/xiaomi-openwrt-migration.md](docs/xiaomi-openwrt-migration.md). M8c (2026-12-06): backups
verified, fresh `hap` snapshot, and OpenWrt Failsafe access to `xiaomi_02` via a temporary
`hap` Recovery Gateway tested (AD-32, `docs/recovery.md` Procedure F); configuration and
backup restores remain untested. WAN migration (2026-12-06, roadmap step 8 executed before
step 7): direct ZTE WAN, upstream isolation automation (AD-33), post-reboot VLAN acceptance and
the new `hex` baseline `hex-wan-ready-7.24.7`. M8 remains in
progress. In progress: M8d — `xiaomi_01` migration (firmware installed; configuration,
Failsafe access test and AD-16 cutover open).

**Target:** the network architecture (VLANs, firewall policy, OpenWrt access points,
autonomous Lab, visible Management Wi-Fi, DNS) is approved and **partly implemented**; see
[docs/target-architecture.md](docs/target-architecture.md).

## Navigation

| File | Content |
|---|---|
| [inventory.yaml](inventory.yaml) | Hardware, status, verified vs. reported specs |
| [docs/architecture.md](docs/architecture.md) | Current architecture, findings, change records (I1–I17), decisions (AD-1 to AD-38), open questions |
| [docs/target-architecture.md](docs/target-architecture.md) | Approved target network architecture and migration roadmap (network implemented; services pending) |
| [docs/vlan-migration.md](docs/vlan-migration.md) | VLAN segmentation and network migration record (Milestone 7, 2026-12-05) |
| [docs/xiaomi-openwrt-migration.md](docs/xiaomi-openwrt-migration.md) | `xiaomi_02` OpenWrt migration and Layer 2 AP configuration; `xiaomi_01` firmware installation (§27) and deployment with the AD-16 cutover (§28) (Milestone 8, closed 2026-12-07) |
| [docs/wan-migration.md](docs/wan-migration.md) | Direct ZTE → `hex` WAN migration and upstream isolation automation (2026-12-06, roadmap step 8 before step 7); ZTE management access and Internet performance diagnostics (§13–§14, 2026-12-08) |
| [docs/bootstrap-history.md](docs/bootstrap-history.md) | Snapshot timeline and lessons learned |
| [docs/recovery.md](docs/recovery.md) | Maintenance access and recovery procedures (incl. `xiaomi_02` Failsafe, Procedure F; `hex` WAN troubleshooting and rollback, Procedure G) |
| [docs/infra-node.md](docs/infra-node.md) | Infrastructure Node provisioning, hardware acceptance, Docker runtime and AdGuard Home deployment and administration (§13–§14) |
| [TODO.md](TODO.md) | Implementation progress for this site |
| `network/<device>/observed/` | Sanitized RouterOS configuration snapshots |
| `servers/infra_node/desired/` | Reviewed `infra_node` configuration: `docker/daemon.json`, `adguardhome/compose.yaml` (applied manually) |

## Configuration snapshots

Authoritative current baselines (observed state, not deployment scripts):

- `network/hex/observed/hex-2026-12-09.rsc` (2026-12-09: includes the AdGuard Home DNS relay,
  I18, and the `Management: ZTE Web UI` rule, I19; `docs/architecture.md` §3.13)
- `network/hap/observed/hap-2026-12-09.rsc` (2026-12-09: Lab DHCP `dhcp60-lab` enabled)

All other snapshots are historical; `hex-wan-ready-7.24.7.rsc` (after I15) and
`hap-zeon-ready-7.24.7.rsc` (after I14) are the previous baselines,
`hex-vlan-ready-7.24.7.rsc` the `hex` baseline before I15, `hap-vlan-ready-7.24.7.rsc` the `hap`
baseline before the SSID rename, `*-recovery-ready-7.24.7.rsc` the previous (bootstrap)
baseline after I1–I11, `*-hardened-7.24.7.rsc` the baseline after I1–I8 and
`*-baseline-7.24.7.rsc` the pre-hardening baseline.
Text exports do not contain users, passwords or SSH keys (see `docs/architecture.md` §3.8).
Raw exports and binary backups exist only locally in `network/<device>/` and are excluded
from Git.

Desired configuration (reviewed source, applied manually, not deployed automatically):
`network/hex/desired/wan-upstream-sync.rsc` is the body of the `hex` system script
`wan-upstream-sync` (AD-33), not an import script; installation steps are in
`docs/wan-migration.md` §8 and `docs/recovery.md` Procedure G.

`infra_node` desired files (`servers/infra_node/desired/`, 2026-12-07): `docker/daemon.json`
(host `/etc/docker/daemon.json`) and `adguardhome/compose.yaml` (host
`/opt/home-infra/adguardhome`). Persistent AdGuard Home data, the generated `AdGuardHome.yaml`
and credentials stay on the server and are excluded by `.gitignore`.

No sanitized OpenWrt configuration snapshots exist (`xiaomi_01`, `xiaomi_02`); the stock
firmware dumps, OpenWrt images and configuration archives of both Xiaomi devices (sensitive,
AD-31) stay outside the repository. The `xiaomi_01` desired state is
`network/xiaomi_01/desired/ap.toml` with the site profile `network/openwrt-ap.toml`
(`desired_sha256` `90dd0b9a06f52253e15bc6965893d31be904420f9254be9dfad36a7cf896ec87`, the
value in the device's S5 stage marker). Exports cannot show the shared Management password set on `hap` on 2026-12-06.
