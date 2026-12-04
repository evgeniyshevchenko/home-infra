# TODO — wroclaw_01

Legend: `[x]` done · `[ ]` planned · `[ ] (blocked: ...)` · `[ ] (deferred)`

## Bootstrap (completed)

- [x] Receive `hex` and `hap`; initial diagnostics.
- [x] Administrator passwords and device identities configured.
- [x] Bootstrap LAN `192.168.88.0/24`; DHCP and DNS centralized on `hex`.
- [x] `hap` as bridged AP: NAT, DHCP server and client disabled.
- [x] Homelab Wi-Fi (WPA2-PSK).
- [x] Internet connectivity behind `xiaomi_01`; DNS verified.
- [x] Basic IPv4 isolation from the home subnet (`192.168.31.0/24`).
- [x] IPv6 forwarding, RA acceptance and redirects disabled on both devices.
- [x] NTP (`Europe/Warsaw`, Polish pool) configured and synchronized.
- [x] RouterOS and RouterBOOT 7.24.7 long-term on both devices; wireless package on `hap`.
- [x] Persistence after reboot verified; temporary maintenance rules removed and verified.
- [x] Final connectivity tests; baseline exports and binary backups saved locally.
- [x] Sanitized snapshots and initial site documentation.

### Temporary conditions

- [ ] (blocked: Cat 6A patch cables) Reconnect the `hex` WAN uplink to `xiaomi_01`
  (temporarily disconnected since 2026-12-04, patch-cable shortage).

## Read-only verification (owner, no changes)

- [x] `/ip service print` on `hex` and `hap` — enabled services recorded (`docs/architecture.md` §3.4, V2).
- [x] Record service source-address limits — none: all static administrative services have
  `available-from=""` (V7).
- [x] TCP reachability from the admin MacBook on Homelab (R1): 18/18 checks as expected; only
  SSH and WinBox open on both devices (`docs/architecture.md` §3.7).
- [ ] Broader management-plane exposure tests (no changes): other Homelab clients, other network
  segments (incl. the upstream side of `hex`), unlisted TCP ports, UDP services, MAC-level access.
- [x] Routing and WAN DHCP client on `hex` (read-only) — match the bootstrap architecture (V9).
- [x] `/user print` — only the default `admin` account, group `full` (V3; pre-hardening, see H5).
- [x] `/system routerboard print` — RouterBOOT 7.24.7 current and upgrade firmware (V1).
- [ ] Identify modem management address; test (without changes) whether it is reachable from Homelab.
- [x] `/disk print` — no disks attached; auto SMB/media sharing was enabled (V5; disabled since, H2).
- [x] `/tool bandwidth-server print` on both devices — enabled, no address restrictions (V8, R6).
- [x] Identify required management services (H1) — SSH and WinBox; all others disabled (I3, I4).
- [x] SSH connectivity — authenticated sessions from the admin MacBook on Homelab to `hex` and
  `hap`, TCP 22 (owner-confirmed, 2026-12-03). WinBox also confirmed on both devices.
- [x] Confirm whether the existing binary backups were created with a password — yes
  (owner-reported, 2026-12-03; see `docs/recovery.md`).

## Design

Target architecture approved 2026-12-03 (`docs/target-architecture.md`, AD-7 to AD-16).
Approval covers the design only; every item under "Unresolved implementation details" and
"Implementation" stays open until done.

- [x] Addressing scheme and network site ID: `10.SITE.VLAN.HOST`, site ID 69 (AD-8).
- [x] VLAN design incl. Compute VLAN 70 (AD-9, AD-11).
- [x] Physical port allocation on `hex` and inter-Xiaomi trunk (AD-16).
- [x] Firewall access matrix (IPv4) at policy level (AD-11); exact rules: U4.
- [x] Stock Xiaomi firmware multi-SSID question — superseded by the OpenWrt decision (AD-10).
- [x] DNS redundancy and fallback strategy at policy level: AdGuard fail-open for Home and
  Guest (AD-14); implementation: U9.
- [ ] Management access and recovery strategy — management path decided (hidden Management
  Wi-Fi, AD-18; WireGuard deferred, AD-19); recovery approach decided (AD-22); exact recovery
  access policy, procedure and validation open (U1).
- [ ] Upstream network isolation requirements in the firewall design (incl. modem management).

### Unresolved implementation details (`docs/target-architecture.md` §15)

- [ ] U1 — Physical recovery via `infra_node` on `hex` `ether4` (AD-17, AD-22; before step 2):
  exact recovery access policy and authorization mechanism (IP address alone is not
  sufficient), recovery procedure (SSH, authorized MAC-based management, Safe Mode,
  Netinstall and backup restore) and practical validation; stays open until practically
  validated. Prerequisite: `infra_node` delivered, base OS installed and connected to `ether4`.
- [ ] (deferred) U2 — WireGuard implementation for secure remote administration (AD-19):
  server and clients, tunnel addressing, firewall rules, key lifecycle. Not in the initial scope.
- [ ] U3 — Management Wi-Fi on `hap` (AD-18): hidden Management SSID (2.4 GHz) alongside the
  Lab SSID (2.4/5 GHz); WPA2-AES baseline, WPA3 evaluation (legacy wireless package), WPS off,
  client admission, management services restricted to authorized paths; random 32-character
  password generated and stored outside Git (shared with U7).
- [ ] U4 — Exact firewall rules per P exception; logging policy; Lab internet egress rule
  (WAN only; not other VLANs, upstream local networks or modem management).
- [ ] U5 — Input filtering and Lab/Management isolation on `hap` (with and without uplink);
  verify no Lab access to `hap` management via IPv4, IPv6 link-local, MAC-based protocols or
  Layer 2 access to the Management VLAN.
- [ ] U6 — Lab DNS: server advertised by `hap` DHCP (`hex` resolver in connected mode),
  offline client behavior, optional local name resolution; Lab reservations.
- [ ] U7 — OpenWrt support and configuration on both Xiaomi devices (incl. six VAPs, inter-AP
  trunk, 802.11k/v/r, channel plan, 5 GHz coverage, gigabit backhaul) and their Management
  Wi-Fi (AD-18): hidden SSID on 5 GHz, WPA2-AES baseline, WPA3 evaluation, WPS off, client
  admission, management services restricted to authorized paths, password as in U3.
- [ ] U8 — Guest client isolation across radios and both access points.
- [ ] U9 — DNS fail-open mechanism on RouterOS (research and validation).
- [ ] U10 — `hex` WAN addressing behind the ZTE MC889 in bridge mode.
- [ ] U11 — DHCP reservation lists; final primary IPs of `infra_node` and `compute_node`.
- [ ] U12 — Docker address range on servers (`/docs/addressing.md` decision 6).
- [ ] U13 — IPv6 architecture and security policy.
- [ ] U14 — Acceptance criteria and rollback procedure per roadmap stage.
- [ ] U15 — Re-addressing plan for household devices (Home `192.168.31.0/24` → `10.69.20.0/24`).

## Hardening of the bootstrap network (live changes, need approval)

Items from `docs/architecture.md` §3.5; H1–H5 and H8–H11 are completed (change
records: §3.6, I1–I8). H6 and H7 are the only remaining hardening items.

- [x] H2 — Automatic SMB and media sharing disabled on `hex` and `hap` (2026-12-03, owner-confirmed).
- [x] H3 — Bandwidth-test server disabled on `hex` and `hap` (2026-12-03, owner-confirmed).
- [x] H2/H3 follow-up — Post-change output of `/disk settings print` and
  `/tool bandwidth-server print` supplied for both devices; I1 and I2 verified.
- [x] H4 — FTP, Telnet, HTTP (www), API and API-SSL disabled on `hex` and `hap` (2026-12-03,
  I3, verified with `/ip service print`).
- [x] H9 — Reverse-proxy service: no rules configured; disabled on `hex` and `hap` (2026-12-03,
  I4, verified with `/ip service print`).
- [x] H5 — Named administrator account `netadmin` (group `full`) created; default `admin`
  disabled, not deleted, on `hex` and `hap` (2026-12-03, I5, owner-confirmed).
- [x] H5 follow-up — `/user print` output supplied for both devices: `admin` disabled,
  `netadmin` enabled, both group `full` (verified through device output).
- [x] H10 — SSH key-based authentication for `netadmin` on `hex` and `hap`: public key imported
  with `/user ssh-keys import`; aliases `ssh hex` and `ssh hap` on the admin MacBook (2026-12-03, I6).
- [x] H10 follow-up — Key-only check (`PreferredAuthentications=publickey`, `BatchMode=yes`)
  first failed (key not imported), then succeeded on both devices after the import
  (owner-confirmed, I6).
- [x] H10 follow-up — Temporary `home_infra_wroclaw_01.pub` upload removed from both devices
  (`/file print` empty) and key inventory verified with `/user ssh-keys print` (I6).
- [x] H11 — SSH password authentication disabled and strong crypto enabled on `hex` and `hap`
  (2026-12-03, I7; configuration verified through `/ip ssh print`, authentication tests
  owner-confirmed).
- [ ] H6 — Restrict management services by source address (field `available-from` in print
  output; verify the writable parameter and syntax for RouterOS 7.24.7 first) and input firewall rules.
- [ ] H7 — Narrow MAC server, MAC-WinBox and neighbor discovery (decide with recovery strategy).
- [x] H8 — `hap` defconf cleanup: DHCP server/network/client, IP pool, masquerade and
  `router.lan` removed; FastTrack, IPv4 forwarding and ICMP redirects disabled (2026-12-03, I8,
  verified through device output).
- [x] After the hardening batch: new exports and binary backups of both devices collected
  locally (`*-hardened-7.24.7`, 2026-12-03; backup encryption requested by the owner, not
  independently verified; restore not tested); exports sanitized into `observed/` and checked.
- [x] Manual review of the two sanitized `*-hardened-7.24.7.rsc` snapshots and the tracked-file
  diff (independent reviewer, 2026-12-03): approved for Git.

## Implementation (roadmap, `docs/target-architecture.md` §14)

Step 1 is documentation only. Steps 2–10 are live infrastructure changes: each is a separate
change with owner approval, backup, acceptance criteria and rollback.

- [x] Step 1 — Document the approved architecture in Git (documentation only; committed in
  `4681e54`).
- [ ] Step 2 — VLANs, DHCP, routing and firewall on `hex`.
- [ ] Step 3 — Lab VLAN, autonomous DHCP (VLAN 60 only) and hidden Management Wi-Fi on `hap`.
- [ ] Step 4 — Validate VLAN isolation, management access and recovery procedures.
- [ ] Step 5 — OpenWrt on `xiaomi_02` (keep `xiaomi_01` as production router).
- [ ] Step 6 — Multi-SSID (incl. hidden Management SSID), VLAN trunking, gigabit connectivity
  and wireless validation on `xiaomi_02`.
- [ ] Step 7 — OpenWrt on `xiaomi_01` after successful validation of `xiaomi_02`.
- [ ] Step 8 — Migrate the ZTE MC889 WAN connectivity directly to `hex`.
- [ ] Step 9 — Validate internet, GlobalProtect, roaming, coverage, firewall and performance.
- [ ] Step 10 — Infrastructure Node services and AdGuard Home with automatic DNS fail-open.
- [ ] Desired-state configuration scripts with validation.
- [ ] Automated network and isolation tests.
- [ ] Update the SSH host aliases on the admin MacBook when management addresses change
  during the VLAN migration.
- [ ] Bitaxe pool connectivity in connected Lab mode (default-allow internet, after step 3).
- [ ] Bitaxe test against a local Stratum server without internet access (offline Lab mode).
- [ ] Sanitized snapshots and backups after each successful implementation stage.

## Servers

- [x] Install the base OS on `infra_node`: Ubuntu Server 24.04.4 LTS, final OS choice
  (2026-12-04, `docs/infra-node.md`).
- [ ] (blocked: Cat 6A patch cables) Connect `infra_node` to `hex` `ether4` (Recovery
  Workstation prerequisite, before roadmap step 2; U1).
- [ ] Docker Compose and infrastructure services on `infra_node` (VLAN 50, roadmap step 10).
- [ ] Deploy services incrementally: AdGuard Home, Prometheus, Grafana, Uptime Kuma, Loki/syslog, Mosquitto.
- [ ] Monitoring and centralized logging.

### Hardware acceptance — `infra_node` (`docs/infra-node.md`)

Accepted with observations and follow-up items (owner, 2026-12-04). Full offline RAM testing
was intentionally skipped (owner decision).

- [x] Verify hardware specifications against `inventory.yaml` (Bluetooth, additional M.2
  slot and maximum RAM capacity not verified).
- [x] Check SSD SMART health, incl. extended self-test and before/after-load comparison.
- [x] SSD performance and data-integrity test (`fio`, 2 GiB sequential write with CRC32C
  verification).
- [x] RAM test within a 5 GiB range (`memtester`).
- [x] CPU stress test (`stress-ng`, 30 min).
- [x] Measure idle and load temperatures.
- [x] Kernel log comparison before/after load tests; reboot after load tests.
- [ ] (blocked: Cat 6A patch cables) Verify Gigabit Ethernet (currently 100 Mbps downshift on
  a Cat 5e cable).
- [ ] Network throughput test (`iperf3`) after the Gigabit retest.
- [ ] Verify automatic power-on after power restoration (BIOS set to Power On).
- [ ] Measure actual idle and load power consumption with an external meter (`fam15h_power`
  readings are unreliable).

### Provisioning and operations — `infra_node`

- [ ] Configure dedicated SSH public-key authentication.
- [ ] Verify key-only access, then disable SSH password authentication.
- [ ] Review installed and enabled services.
- [ ] Configure the timezone and verify time synchronization.
- [ ] Define the OS update and security maintenance policy.
- [ ] Monitor SSD SMART attributes over time (incl. Soft ECC Correction, high power-on hours).
- [ ] Review BIOS update options (separate maintenance task).
- [ ] (deferred) Secure Boot compatibility investigation (Secure Boot disabled after MOK
  errors).

### Preventive hardware maintenance — `infra_node`

Deferred (owner decision, 2026-12-04): cooling performance is satisfactory. Not a mandatory
next step; do it only when justified by temperature measurements, increased noise or other
evidence of degraded cooling.

- [ ] (deferred) Clean fans and heatsinks.
- [ ] (deferred) Replace CPU thermal paste (owner's existing Endorfy Pactum 4; no PTM7950
  purchase).
- [ ] (deferred) Inspect existing thermal pads; replace only if necessary.

### Preventive hardware maintenance — `compute_node`

- [ ] Clean fans and heatsinks.
- [ ] Replace CPU thermal paste (owner's existing Endorfy Pactum 4; no PTM7950 purchase).
- [ ] Inspect existing thermal pads; replace only if necessary.
- [ ] Verify hardware specifications against `inventory.yaml`.
- [ ] Check SSD SMART health.
- [ ] Measure idle and load temperatures.
- [ ] Run CPU stress tests.
- [ ] Measure actual idle and load power consumption.

## Deferred

- [ ] (deferred) Managed switch, rack cabinet, UPS, NAS.
- [ ] (deferred) Proxmox, k3s, multi-site VPN, automatic deployment.

WireGuard for secure remote administration is deferred and tracked as U2 (AD-19).
