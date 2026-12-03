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
- [ ] Record the `address=` limit of each enabled service and test, without changes, which
  services are reachable from a Homelab client (R1).
- [x] `/user print` — only the default `admin` account, group `full` (V3).
- [x] `/system routerboard print` — RouterBOOT 7.24.7 current and upgrade firmware (V1).
- [ ] Identify modem management address; test (without changes) whether it is reachable from Homelab.
- [x] `/disk print` — no disks attached; auto SMB/media sharing still enabled (V5).
- [ ] `/tool bandwidth-server print` on both devices — origin of the dynamic bandwidth-test
  service on `hap` (R6).
- [ ] Identify which management services and protocols are actually used (H1).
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

Proposals from `docs/architecture.md` §3.5; none implemented.

- [ ] H2 — Disable automatic SMB and media sharing on both devices.
- [ ] H3 — Disable the bandwidth-test server where not needed (after R6).
- [ ] H4 — Disable unused services (Telnet, FTP, HTTP, API, API-SSL, reverse-proxy) unless H1 shows a need.
- [ ] H5 — Named administrator account; then disable (not delete) the default `admin`.
- [ ] H6 — Restrict management services with `address=` and input firewall rules.
- [ ] H7 — Narrow MAC server, MAC-WinBox and neighbor discovery (decide with recovery strategy).
- [ ] H8 — Clean up unused defconf objects on `hap` (IPv4 FastTrack rule, DHCP leftovers, `router.lan`).

## Implementation

- [ ] Desired-state configuration scripts with validation.
- [ ] Automated network and isolation tests.
- [ ] VLANs on the experimental network; validate isolation.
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
