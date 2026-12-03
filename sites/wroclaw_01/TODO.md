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

- [ ] Approve addressing scheme and network site ID (see `/docs/addressing.md`).
- [ ] Review VLAN design, incl. optional Compute VLAN.
- [ ] Physical port allocation on `hex` (5 ports incl. WAN, no switch yet).
- [ ] Management access and recovery strategy (no Ethernet on the MacBook).
- [ ] Firewall access matrix (IPv4 and IPv6), incl. upstream network isolation requirements.
- [ ] Check whether stock Xiaomi firmware supports multiple SSIDs mapped to VLANs.
- [ ] DNS redundancy and fallback strategy (no silent filtering bypass).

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

## Implementation

- [ ] Desired-state configuration scripts with validation.
- [ ] Automated network and isolation tests.
- [ ] VLANs on the experimental network; validate isolation.
- [ ] Update the SSH host aliases on the admin MacBook when management addresses change
  during the VLAN migration.
- [ ] Isolated Lab Wi-Fi on `hap`; temporary per-device internet exceptions.
- [ ] Bitaxe test against a local Stratum server without internet access.
- [ ] Production migration from `xiaomi_01` to `hex`.

## Servers

- [ ] (blocked: delivery) Verify `infra_node` hardware, SSD SMART, temperatures, power draw.
- [ ] Install Debian and Docker Compose on `infra_node`.
- [ ] Deploy services incrementally: AdGuard Home, Prometheus, Grafana, Uptime Kuma, Loki/syslog, Mosquitto.
- [ ] Monitoring and centralized logging.
- [ ] Measure `compute_node` idle/load power draw.

## Deferred

- [ ] (deferred) OpenWrt on Xiaomi until justified.
- [ ] (deferred) Managed switch, rack cabinet, UPS, NAS.
- [ ] (deferred) Proxmox, k3s, multi-site VPN, automatic deployment.
