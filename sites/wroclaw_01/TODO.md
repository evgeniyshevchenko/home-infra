# TODO — wroclaw_01

Legend: `[x]` done · `[ ]` planned · `[ ] (blocked: ...)` · `[ ] (deferred)` · `[-]` superseded
(not implemented)

**Status (2026-12-07):** the network deployment is complete and operational; Milestone 8 is
closed (`docs/xiaomi-openwrt-migration.md` §28, `docs/architecture.md` I17). Remaining network
items are non-blocking follow-ups ("Network follow-ups" below).

**Status (2026-12-07, Milestone 9 in progress):** the `infra_node` container runtime (Docker)
and AdGuard Home behind the `hex` DNS relay are deployed (`docs/infra-node.md` §13–§14,
`docs/architecture.md` I18, AD-39). The other infrastructure services are not deployed
("Infrastructure services follow-ups" below). **Next operational task:** secure Bitaxe
connectivity in IoT VLAN 30 (not started; item under "Implementation").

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

- [x] Reconnect the `hex` WAN uplink to `xiaomi_01` (disconnected 2026-12-04; reconnected,
  Xiaomi LAN → `hex` `ether1`, 1 Gbps full duplex, 2026-12-05).
- [x] `hap` uplink moved to `hex` `ether3` ↔ `hap` `ether1` (I9) and `infra_node` DHCP
  reservation on `hex` (I10), 2026-12-05; recovery-ready exports and backups collected,
  sanitized and checked (`docs/architecture.md` §3.9).
- [x] Bootstrap network `192.168.88.0/24` removed on `hex` and `hap` after the VLAN migration
  (DHCP server, network, pool, `infra_node` reservation, addresses, routes, temporary rules;
  2026-12-05, I12).
- [x] Restore the Lab after the temporary isolation for the `xiaomi_02` migration (2026-12-05;
  `docs/xiaomi-openwrt-migration.md` §8). Done 2026-12-06 (owner), not in the exact planned
  order; actual sequence:
  1. `xiaomi_02` DHCPv4/DHCPv6, DNS and RA services disabled;
  2. temporary `xiaomi_02` `lan2` ↔ `hap` `ether2` connection removed;
  3. `xiaomi_02` WAN connected to `hex` `ether2`;
  4. MacBook DHCP restored (temporary static addresses removed); Management connectivity
     validated;
  5. `hap` `ether1` connected to `hex` `ether3`;
  6. `dhcp60-lab` re-enabled on `hap`;
  7. Lab and Management connectivity validated (MacBook Lab lease `10.69.60.196`).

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
- [ ] Management access and recovery strategy — management path decided and implemented on
  `hap` (Management Wi-Fi, AD-18, visible SSID AD-23; WireGuard deferred, AD-19); recovery
  approach decided (AD-22) with the `hex` recovery exception implemented (I12); recovery
  validation open (U1).
- [ ] Upstream network isolation requirements in the firewall design (incl. modem management).

### Unresolved implementation details (`docs/target-architecture.md` §15)

- [ ] U1 — Physical recovery via `infra_node` on `hex` `ether4` (AD-17, AD-22; before step 2):
  exact recovery access policy and authorization mechanism (IP address alone is not
  sufficient), recovery procedure (SSH, authorized MAC-based management, Safe Mode,
  Netinstall and backup restore) and practical validation; stays open until practically
  validated. Prerequisite: `infra_node` delivered, base OS installed and connected to `ether4`
  (met 2026-12-05). Bootstrap preparation done 2026-12-05 (local console, recovery SSH key
  for `netadmin`, SSH and WinBox TCP reachability from `infra_node`, I11; static-address SSH
  without DHCP, owner-confirmed). VLAN stage (2026-12-05, I12): `hex` recovery exception for `infra_node` (VLAN 50 ingress, `INFRA-NODE`,
  `available-from`); SSH from the `infra_node` console to `hex`, TCP 8291 reachability (not a
  WinBox login), Safe Mode explicit and automatic rollback tested. Readiness is **partial**:
  recovery from arbitrary bridge/VLAN misconfiguration, MAC-WinBox from `infra_node`,
  recovery of `hap` from `infra_node`, offline Management access without `hex` DHCP and
  Netinstall are not validated (`docs/recovery.md`).
- [ ] (deferred) U2 — WireGuard implementation for secure remote administration (AD-19):
  server and clients, tunnel addressing, firewall rules, key lifecycle. Not in the initial scope.
- [ ] U3 — Management Wi-Fi on `hap` (AD-18, AD-23): Management SSID (2.4 GHz) alongside the
  Lab SSID (2.4/5 GHz); WPA2-AES baseline, WPA3 evaluation (legacy wireless package), WPS off,
  client admission, management services restricted to authorized paths; random 32-character
  password generated and stored outside Git (shared with U7). Implemented 2026-12-05 (visible
  SSID, WPA2-AES, WPS off, I12); open: WPA3 evaluation.
- [ ] U4 — Exact firewall rules per P exception; logging policy; Lab internet egress rule
  (WAN only; not other VLANs, upstream local networks or modem management). Implemented
  2026-12-05 (I12): Lab egress to WAN with the upstream block, Management → `infra_node`
  TCP 22 and ICMP. Open: the other P exceptions (when services exist), logging policy, modem
  management isolation.
- [ ] U5 — Input filtering and Lab/Management isolation on `hap` (with and without uplink):
  from the Lab, only DHCP and diagnostic ICMP (owner decision, 2026-12-05) and no
  administrative services (the rules match the incoming interface, not the destination
  address `10.69.60.2`); verify no Lab access to `hap` management via IPv4, IPv6
  link-local, MAC-based protocols or Layer 2 access to the Management VLAN. Done 2026-12-05:
  input filtering; IPv4 negative tests; WinBox Neighbors and MAC-WinBox negative tests. Open:
  IPv6 link-local and MAC Telnet runtime negative tests; verify the Lab ICMP exposure of
  `hap`'s Management address `10.69.99.2` (offline Management access to `hap` is tracked
  under "Recovery Workstation").
- [ ] U6 — Lab DNS: server advertised by `hap` DHCP (`hex` resolver in connected mode),
  offline client behavior, optional local name resolution; Lab reservations. Done
  2026-12-05: `hap` DHCP advertises `10.69.60.1`; offline lease renewal tested. Open: Lab
  reservations, optional local name resolution.
- [ ] U7 — OpenWrt support and configuration on both Xiaomi devices (incl. six VAPs, inter-AP
  trunk, 802.11k/v/r, channel plan, 5 GHz coverage, gigabit backhaul) and their Management
  Wi-Fi (AD-18, AD-23): visible SSID on 5 GHz, WPA2-AES baseline, WPA3 evaluation, WPS off, client
  admission, management services restricted to authorized paths, password as in U3.
  Progress 2026-12-06: `xiaomi_02` configured (six VAPs, channels 1 / 36 / 11, visible
  `Zeon-Management`, WPA2 CCMP, WPS off, SSH-only management; AD-25, AD-27 to AD-29). Open:
  `xiaomi_01`, inter-AP trunk, 802.11k/v/r and roaming, WPA3 evaluation, 5 GHz coverage.
  Progress 2026-12-07: `xiaomi_01` configured and the inter-AP trunk in operation (I17). Open:
  802.11k/v/r and roaming, WPA3 evaluation, 5 GHz coverage, channel optimization (see
  "Network follow-ups").
- [ ] U8 — Guest client isolation across radios and both access points (Guest on `radio1`
  and `radio2`, AD-25). Progress 2026-12-06: per-AP `isolate` and `bridge_isolate` on
  `xiaomi_02` with a limited cross-radio test (AD-30). Progress 2026-12-07: per-AP isolation on
  `xiaomi_01`, both Guest bridge ports `isolated=1` (I17). Open (deferred, non-blocking):
  cross-AP isolation.
- [ ] U9 — DNS fail-open mechanism on RouterOS (research and validation). Status 2026-12-07:
  AdGuard Home runs behind the `hex` relay without a fail-open mechanism (AD-39); open: whether
  and how fail-open applies to the agreed direct DNS design.
- [ ] U10 — `hex` WAN addressing behind the ZTE MC889 in bridge mode. Progress 2026-12-06:
  `hex` `ether1` connected directly to the ZTE (I15); DHCP-assigned private `/29` observed.
  Open: verify the ZTE operating mode (IP Passthrough likely, not confirmed), the ZTE management
  subnet mask (`192.168.254.0/24` protected conservatively), operator-side NAT and public IPv4
  availability. Progress 2026-12-08: ZTE Web UI reachable from Management (I19, AD-40);
  firmware, operator and radio baseline recorded (`docs/wan-migration.md` §14.4).
- [ ] U11 — DHCP reservation lists (final primary IPs of `infra_node` and `compute_node`
  decided 2026-12-05, AD-24).
- [ ] U12 — Docker address range on servers (`/docs/addressing.md` decision 6). Docker is
  installed on `infra_node` (2026-12-07) without `default-address-pools`.
- [ ] U13 — IPv6 architecture and security policy.
- [ ] U14 — Acceptance criteria and rollback procedure per roadmap stage.
- [ ] U15 — Re-addressing plan for household devices (Home `192.168.31.0/24` → `10.69.20.0/24`).
  Note 2026-12-06: `xiaomi_01` disconnected from the production Ethernet topology (I15);
  household client status not reported.

## Hardening of the bootstrap network (live changes, need approval)

Items from `docs/architecture.md` §3.5; all are implemented (change records: §3.6, I1–I8 and,
for H6 and H7, I12). Their remaining runtime negative tests are tracked under U5 and
"Recovery Workstation".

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
- [x] H6 — Restrict management services by source address and input firewall rules
  (2026-12-05, I12: `available-from` on SSH and WinBox, VLAN input chains; configuration
  verified in the `*-vlan-ready` exports).
- [x] H7 — Narrow MAC server, MAC-WinBox and neighbor discovery (2026-12-05, I12: MAC server
  `none`, MAC Ping off, MAC-WinBox and neighbor discovery on `MGMT`; configuration verified in
  export, Management MAC-WinBox owner-confirmed).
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
- [x] Step 2 — VLANs, DHCP, routing and firewall on `hex` (2026-12-05, I12).
- [x] Step 3 — Lab VLAN, autonomous DHCP (VLAN 60 only) and Management Wi-Fi (visible,
  AD-23) on `hap` (2026-12-05, I12).
- [ ] Step 4 — Validate VLAN isolation, management access and recovery procedures. Partly
  done 2026-12-05: Lab (connected, negative and autonomous tests) and Management validated
  (`docs/vlan-migration.md` §12, §13); remaining items below and under U1/U5.
- [x] Step 5 — OpenWrt on `xiaomi_02` (keep `xiaomi_01` as production router). Done
  2026-12-05 (I13, `docs/xiaomi-openwrt-migration.md`): stock SSH unlock, stock backup,
  OpenWrt 25.12.6 installed (owner-reported).
- [ ] Step 6 — Multi-SSID (incl. the Management SSID), VLAN trunking, gigabit connectivity
  and wireless validation on `xiaomi_02`. Interim topology: `xiaomi_02` WAN → `hex` `ether2`
  (target AD-16 unchanged). Largely done 2026-12-06 (I14, `docs/xiaomi-openwrt-migration.md`
  §15–§25; owner-reported). Sub-tasks:
  - [x] Block 25: install the infrastructure Ed25519 public key `home_infra_wroclaw_01`.
  - [x] Block 26: disable SSH password authentication after verifying key-based access.
  - [x] VLAN-aware bridge and tagged WAN trunk (10, 20, 30, 40, 99; no untagged traffic).
  - [x] Static management IP `10.69.99.4/24`.
  - [x] Restrict management services to the authorized management network (AD-29).
  - [x] Disable unnecessary DHCP, DNS, RA and routing services on `xiaomi_02` (AD-28).
  - [x] Configure all three radios and six SSID instances for five logical SSIDs (AD-25,
    AD-27).
  - [x] Guest client isolation on `xiaomi_02` (AD-30; cross-AP under U8).
  - [x] Lab restoration and `hap` reconnection (see "Temporary conditions").
  - [x] Connect `xiaomi_02` to `hex` `ether2` (1000 Mbps full duplex).
  - [x] Verify configuration persistence after reboot (tested configuration, two reboots).
  - [x] Verify the `Europe/Warsaw` timezone (correct time after reboot).
  - [x] Configuration backups with verified checksums (AD-31; restore not tested).
  - [ ] Verify VLAN connectivity and firewall isolation. Done 2026-12-06: per-network client
    tests for all six SSIDs (`docs/xiaomi-openwrt-migration.md` §21). Open: complete
    inter-VLAN firewall validation matrix.
  - [ ] Dedicated negative test of untagged frame ingress on the `xiaomi_02` trunk.
  - [ ] Physical cable attachment test on the disabled LAN ports, if required by the
    acceptance criteria. Update 2026-12-08: `xiaomi_02` `lan1` and `lan2` are now Home access
    ports in use (I20, AD-41); only `lan3` remains disabled.
  - [ ] `xiaomi_02` Home access ports (I20): reboot persistence check. The backup refresh is done:
    `xiaomi02-2026-12-10.tar.gz` (2026-12-10, `sysupgrade -b -` over SSH, AD-31; checksum and
    archive readability verified by the owner; restore not tested; `docs/recovery.md`). It was
    taken before any reboot check.
  - [ ] Verify wireless security and Management Wi-Fi roaming (no roaming, fast roaming or
    802.11r implemented or validated).
  - [ ] Validate `radio0` (IoT, 2.4 GHz, HT20) coverage, stability and coexistence with
    `radio2`.
  - [ ] Investigate the `phy0` regulatory domain display (US shown, PL applied by the driver).
  - [ ] Investigate Wi-Fi latency spikes; RF optimization.
  - [ ] More exhaustive same-BSS and cross-radio Guest client tests, if required.
  - [ ] Confirm the root password rotation on `xiaomi_02`.
  - [ ] Sanitized OpenWrt configuration snapshots (no sanitizer support for OpenWrt yet).
  - [x] Failsafe recovery access independent of the Management VLAN: root SSH to the OpenWrt
    Failsafe shell on LAN1 via the temporary `hap` Recovery Gateway, exit and return to the
    normal topology (M8c, 2026-12-06; AD-32, `docs/recovery.md` Procedure F).
  - [ ] Recovery procedure and restore validation: overlay mounting and configuration repair
    in Failsafe, configuration restore incl. service states and packages (`ip-bridge`),
    restore verification of the configuration archives (incl. the current
    `xiaomi02-2026-12-10.tar.gz` and the intermediate `xiaomi02-hardening.tar.gz`), vendor recovery image, U-Boot/TFTP recovery test, stock
    backup restore assessment (`xiaomi_02` is not recovery-ready; no intentional corruption
    of devices for testing).
- [x] Fresh `hap` export and binary backup after the SSID rename and Management password change
  (2026-12-06, M8c): `hap-zeon-ready-7.24.7` sanitized, checked and tracked; backup restore
  not tested (general restore test: root `/TODO.md`, "Backups").
- [x] Step 7 — OpenWrt on `xiaomi_01` after successful validation of `xiaomi_02`, then move to
  the AD-16 target topology (`xiaomi_01` on `hex` `ether2`, `xiaomi_02` via the inter-floor
  trunk). Done 2026-12-07 by manual deployment (I17, AD-38;
  `docs/xiaomi-openwrt-migration.md` §28; owner-reported).
  - [x] Stock unlock, stock backup and OpenWrt 25.12.6 installation (2026-12-06, I16,
    `docs/xiaomi-openwrt-migration.md` §27; owner-reported).
  - [x] Layer 2 AP configuration of `xiaomi_01` (S0–S5): I1/I2 tooling for bootstrap, S0
    approval and binding, structural validation S0–S3 and backups; stages applied manually
    (AD-38); S4 and S5 applied together; final S5 structural CLI validation not performed
    (AD-34, `/docs/openwrt-ap-provisioning.md` §11):
    - [x] I1 — offline configuration model, stage model, previews and CLI (implemented,
      corrected after the full code review I1-R1 to I1-R11, and approved by the owner in the
      I1 final review, 2026-12-06; offline only, no live device validation).
      Carried into later review gates: I2 sanitizes untrusted observed UCI package, section
      and option identifiers before diagnostics and never uses the synthetic baseline for
      device approval; I2/I3 revalidate prerequisites and observed state (a stage marker
      alone is insufficient evidence); I3 separates transaction-critical S5 verification
      from the extended I6 client acceptance tests; all R13–R18 obligations remain.
    - [ ] I2 — SSH transport, trust enrollment, read-only probes, observed and
      owner-approved S0 baseline, configuration backup and offline `ip-bridge` preparation
      from a trusted source (R15). Plan approved with amendments I2-R1 to I2-R12 and
      I2-C1 to I2-C7.
      - [x] I2.1–I2.7 — offline implementation (runner, SSH transport, trust store,
        enrollment, probes and observation, comparisons, binding, plan, backup, package
        manifest; `docs/openwrt-ap-provisioning.md` §13–§21): implemented and tested with
        synthetic data and local fake executables only; reviewed and approved offline by the
        owner in the I2 final review, including corrections F1–F5 (2026-12-07). Offline
        only; not run against a device.
      - [x] I2.8 — practical bootstrap on the isolated recovery link (localnet, trust import,
        auth-methods, enroll-key, verify-key, preflight, observe, backup). Completed
        (owner-run, 2026-12-07): findings P1–P5 fixed and verified live
        (`docs/openwrt-ap-provisioning.md` §14, §15, §20, §21); backup exit 0; restore not
        tested; recovery cable on `lan2`.
      - [x] I2.9 — owner approval of the real S0 baseline (`stages.APPROVED_S0`, committed in
        `d6f19f2`) and local binding (`baseline bind` exit 0); `validate --stage S0` MATCH,
        exit 0 (2026-12-07).
    - [-] I3 — transactions, snapshots, watchdog and rollback: superseded by manual
      deployment (AD-38), not implemented. S2 used a temporary detached shell rollback
      instead (restoration not tested).
    - [-] I4 — automated isolated configuration S1–S3: superseded (AD-38). Done manually:
      S1–S3 applied, structurally validated and backed up; `ip-bridge` installed from a
      verified offline index; runtime VLAN checks (owner).
    - [-] I5 — automated finalization and radio activation: superseded (AD-38). Done
      manually: S4 and S5 together after the cutover; runtime VLAN membership checked.
    - [-] I6 — automated acceptance: superseded (AD-38). Done manually: functional
      acceptance and final backup (`docs/xiaomi-openwrt-migration.md` §28.6–§28.8).
    - [x] Owner decision O3: NTP server selection for the access points. Approved
      2026-12-07: client enabled, server disabled, servers `0.pl.pool.ntp.org` and
      `1.pl.pool.ntp.org` (`openwrt-ap.toml`, `APPROVED_SITES`).
  - [ ] (deferred) Practical `xiaomi_01` Failsafe access test — intentionally skipped before
    the cutover (AD-37; Failsafe tested on `xiaomi_02`). See "Network follow-ups".
  - [x] AD-16 physical cutover (M8e), finalization and radio activation, client acceptance
    (2026-12-07, I17; scope and limits: `docs/xiaomi-openwrt-migration.md` §28.6).
  - [x] Restore the temporary provisioning topology (owner, verified 2026-12-07): temporary
    recovery cable removed; `hap` `ether1` ↔ `hex` `ether3`; Management SSH to `hap`
    `10.69.99.2`; `dhcp60-lab` re-enabled on `vlan60-lab` with `pool60-lab`; MacBook on
    `Zeon-Lab` obtained `10.69.60.199`.
  - [ ] Independent copy of the `xiaomi_01` stock backups on a second medium (both current
    copies are on the same MacBook disk). Storage choice: root `/TODO.md` "Backups"
    (encrypted off-device storage).
  - [ ] Verify root password authentication on `xiaomi_01` independently (owner-confirmed only).
- [x] Step 8 — Migrate the ZTE MC889 WAN connectivity directly to `hex`. Done 2026-12-06
  (I15, `docs/wan-migration.md`), **executed before step 7** by owner decision (execution order
  only; AD-16 target unchanged). Upstream isolation extended (AD-33); `hex-wan-ready-7.24.7`
  baseline. Follow-ups:
  - [ ] Validate `wan-upstream-sync` during a real WAN subnet change (not tested; only cleanup
    of a synthetic obsolete entry was tested). Decide whether the script error branches must be
    tested deliberately. Evidence 2026-12-08 (owner): managed entry `10.214.0.160/28` created
    2026-12-08 03:12:50 (previously `10.186.49.200/29`), ZTE WAN IP `10.214.0.168` inside that
    subnet; consistent with the script handling a real subnet change. The transition and the
    script execution were not directly observed; a controlled subnet-change validation
    remains open (`docs/architecture.md` §3.13).
  - [ ] Decide when the legacy `192.168.31.0/24` entry can be removed from `UPSTREAM-NETWORKS`
    (retained for rollback compatibility; owner decision).
  - [ ] Compute VLAN practical acceptance when `compute_node` is powered on (configuration
    validated 2026-12-06; `ether5` link at 10 Mbps while powered off, cause not verified).
  - [ ] NTP from client VLANs (IoT NTP permission confirmed by configuration only); Guest peer
    isolation retest after the WAN migration.
  - [ ] External WAN-side port scan, if required (the WAN security review of 2026-12-06 was a
    configuration review only).
  - [ ] Rollback to the Xiaomi upstream (`docs/recovery.md` Procedure G) is not tested.
- [ ] Step 9 — Validate internet, GlobalProtect, roaming, coverage, firewall and performance.
  Partly done 2026-12-07 (I17): internet on Home, Work and Guest, IoT without internet,
  speed tests (`docs/xiaomi-openwrt-migration.md` §28.7). Open: GlobalProtect, roaming and
  coverage; performance and firewall items are under "Network follow-ups".
- [ ] Step 10 — Infrastructure Node services and AdGuard Home with automatic DNS fail-open.
  Partly done (Milestone 9, 2026-12-07, I18):
  - [x] Docker container runtime on `infra_node` (`docs/infra-node.md` §13).
  - [x] AdGuard Home on `infra_node` with the `hex` DNS relay (AD-39; `docs/infra-node.md`
    §14). Verified from `hex`; not strict DNS enforcement.
  - [ ] Automatic DNS fail-open (U9) and the agreed direct DNS design (follow-ups below).
  - [ ] Remaining infrastructure services (monitoring, logging; follow-ups below).
- [ ] Desired-state configuration scripts with validation.
- [ ] Automated network and isolation tests.
- [ ] Update the SSH host aliases on the admin MacBook and on `infra_node` when management
  addresses change during the VLAN migration. Done 2026-12-05: MacBook `hex`, `hap`, `infra`;
  `infra_node` `hex`. Open: the old `hap` alias on `infra_node` (see Recovery Workstation).
- [x] Client-side VLAN acceptance for Work, Home, IoT and Guest (DHCP, DNS, internet policy,
  inter-VLAN denial), when clients exist on these VLANs. Done 2026-12-06 after the `hex`
  reboot (owner; `docs/wan-migration.md` §10): MacBook addresses from the VLAN pools, gateway,
  DNS, Internet policy (IoT restricted), upstream isolation, SSH to `hex`, `hap`, `xiaomi_02`
  and `infra_node` timed out. Not a complete inter-VLAN matrix (open under Step 6); IoT NTP
  not practically tested.
- [ ] Acceptance of an additional Infrastructure DHCP client (VLAN 50 pool).
- [ ] Deploy local DNS names (`*.wroclaw-01.home.arpa`, AD-15).
- [ ] Network throughput and load testing. Internet speed tests recorded 2026-12-07 (Home
  243/7.14, Guest 207/6.07, Work 228/7.55 Mbps down/up) and 2026-12-08 (wired `infra_node`
  mean 275.73/21.00 Mbps; `docs/wan-migration.md` §14); LAN throughput not measured.
  Bufferbloat and periodic monitoring: see "Network follow-ups".
- [ ] Remove the bootstrap-era static DNS entry `router.lan` → `192.168.88.1` on `hex`
  (open cleanup; no live change made in Milestone 7).
- [ ] Review the necessary ICMP types and rate limiting for ICMP accepted on the `hex` input
  chain from WAN (observed policy). The direct ZTE WAN cutover took place on 2026-12-06 without
  this review (the WAN security review of 2026-12-06 confirmed the policy but did not change
  it); the review remains open.
- [ ] Reboot persistence acceptance after the VLAN migration: normal reboot of `hex`, `hap`
  and `infra_node`, then verify VLAN filtering, firewall, DHCP, Management Wi-Fi, `infra_node`
  Netplan/UFW and recovery SSH. Progress 2026-12-06: `hex` rebooted after I15 and passed the
  automation and VLAN acceptance (`docs/wan-migration.md` §9–§10); reboots of `hap` and
  `infra_node` and the recovery SSH check not recorded.
- [ ] Clean up stale SSH sessions referencing bootstrap addresses, if still present (seen in
  the final diagnostics, 2026-12-05; not confirmed terminated).
- Bitaxe lifecycle (`docs/target-architecture.md` §8): Lab VLAN 60 for firmware experiments,
  initial evaluation and testing of potentially untrusted devices; IoT VLAN 30 as the
  permanent operational network after firmware verification, with narrowly scoped
  permissions. The Lab and IoT items below are complementary stages. Bitaxe firmware work is
  an external dependency handled in the separate Arduino project (outside this repository).
- [ ] **Next operational task:** secure Bitaxe connectivity in IoT VLAN 30 with narrowly
  scoped network permissions (operational stage, after firmware verification; owner,
  2026-12-07). Not started; the Bitaxe has not joined the network; no firewall rules exist.
- [ ] Bitaxe pool connectivity in connected Lab mode (evaluation stage; default-allow
  internet).
- [ ] Bitaxe test against a local Stratum server without internet access (offline Lab mode,
  evaluation stage).
- [ ] Sanitized snapshots and backups after each successful implementation stage (ongoing).
  Done 2026-12-09 for `hex` and `hap`: exports, sanitized snapshots `hex-2026-12-09` and
  `hap-2026-12-09` and binary backups, covering the AdGuard Home DNS relay (I18), the
  `Management: ZTE Web UI` exception (I19) and the restored Lab DHCP (`docs/architecture.md`
  §3.13); historical snapshots unchanged. Done 2026-12-10: `xiaomi_02` configuration backup
  and the first AdGuard Home backup. All five current targets now have backup artifacts
  (`docs/recovery.md` "Recovery points"). Open: restore testing, retention and encrypted
  redundant storage (root `/TODO.md` "Backups"). The router and `xiaomi_02` backups exist only
  on the MacBook.

## Network follow-ups (deferred, non-blocking; recorded at M8 closure, 2026-12-07)

These do not reopen the completed network deployment.

- [ ] (deferred) Bufferbloat investigation and possible traffic shaping / queue management
  on `hex`. Observed: wired loaded latency about 190–440 ms (2026-12-08) and Wi-Fi latency
  above two seconds under upload load (2026-12-07). Location and mechanism not established;
  Ethernet error counters and queue configuration not fully evaluated
  (`docs/wan-migration.md` §14).
- [ ] 5G WAN performance investigation (ZTE MC889; operating mode still U10). Initial
  investigation done 2026-12-08 (`docs/wan-migration.md` §14): no WAN negotiation bottleneck,
  no sampled `hex` CPU saturation; mobile radio conditions and operator capacity are leading
  suspects, not proven. Automatic network selection retained. Open (deferred):
  - [ ] ZTE radio metrics collection through a local read-only interface, if supported.
  - [ ] Optional test with an Orange or T-Mobile SIM (nearby n78-capable base station).
  - [ ] Direct throughput test on the ZTE or a `hex` bypass test, if justified.
- [ ] (deferred) Recheck `hex` CPU utilization if WAN throughput recovers to about 600 Mbps
  (no saturation sampled at about 293 Mbps; FastTrack stays disabled; no routing, queue or
  firewall change based on current results).
- [ ] (deferred) Periodic wired Internet throughput monitoring from `infra_node` (Speedtest
  CLI, `docs/infra-node.md` §15) with controlled data usage and narrow, approved firewall
  permissions (currently only temporary TCP 8080 exceptions, removed after use).
- [ ] (deferred) Radio channel optimization between `xiaomi_01` and `xiaomi_02` (co-channel
  baseline, AD-36; U7), together with the Step 6 sub-item "Investigate Wi-Fi latency spikes;
  RF optimization" (local spikes MacBook → `hex` up to 85.7 ms on 2026-12-08, cause not
  established).
- [ ] (deferred) Inter-AP Guest client isolation — U8.
- [ ] (deferred) Complete firewall policy matrix validation — Step 6 sub-item "Verify VLAN
  connectivity and firewall isolation" (now covering both APs).
- [ ] (deferred) Practical Failsafe test on `xiaomi_01` (AD-37; intentionally skipped).
- [ ] (deferred) Backup restore testing — root `/TODO.md` "Backups"; for the Xiaomi devices
  including package (`ip-bridge`) and service-state restoration (AD-31).
- [ ] (deferred) Persistent automated provisioning transaction engine — only if ever
  justified (AD-38).
- [ ] (deferred) Management endpoint support in the provisioning CLI — only if needed
  (`/docs/openwrt-ap-provisioning.md` §21, known limitation).

## Infrastructure services follow-ups (deferred, non-blocking; recorded 2026-12-07, Milestone 9)

These do not reopen the completed runtime and AdGuard Home deployment.

- [ ] (deferred) Pin the AdGuard Home image to a version or digest (deployed tag `latest`;
  version and digest not collected).
- [x] Back up the AdGuard Home configuration and data outside Git (2026-12-10, owner: cold
  archive of `compose.yaml`, `conf` and `work`, copies on `infra_node` and on the MacBook;
  checksum and archive readability verified; unencrypted; `docs/infra-node.md` §14.3).
- [ ] (deferred) Test the restoration of the AdGuard Home backup (not tested). General restore
  testing: root `/TODO.md` "Backups".
- [ ] (deferred) Test the DNS fallback through the retained ZTE dynamic DNS server, and the
  start of Docker and AdGuard Home after an `infra_node` reboot (relates to "Reboot
  persistence acceptance" and "Define reboot and kernel-update handling").
- [ ] (deferred) Direct DNS migration for selected VLANs (AD-39 future design: Home, IoT,
  Guest and Lab direct to AdGuard; Work, Infrastructure, Compute and Management on MikroTik
  DNS), with fail-open per U9.
- [ ] (deferred) Corporate VPN (GlobalProtect) compatibility check with the current relay
  (Work DNS is currently filtered); see Step 9.
- [ ] (deferred) Additional filtering policies and blocklists, if needed.
- [ ] (deferred) Convenient internal AdGuard Home dashboard access under an internal name
  (e.g. `adguard.wroclaw-01.home.arpa`, AD-15), reachable exclusively from the Management
  VLAN, keeping administrator authentication; consider HTTPS and certificate management. An
  internal DNS name alone is not an access-control mechanism. Today: SSH tunnel only
  (`docs/infra-node.md` §14).
- [ ] (deferred) Uptime Kuma.
- [ ] (deferred) Prometheus and Grafana, including ZTE metrics (SINR, signal strength, band,
  PCI, cell changes) and connectivity, depending on the read-only ZTE metrics collection
  ("Network follow-ups").
- [ ] (deferred) Centralized logging with Loki and Alloy.
- [ ] (deferred) Further `infra_node` automation, only when justified (AD-21, KISS).

## Servers

- [x] Install the base OS on `infra_node`: Ubuntu Server 24.04.4 LTS, final OS choice
  (2026-12-04, `docs/infra-node.md`); upgraded to 24.04.5 LTS (2026-12-05).
- [x] Connect `infra_node` to `hex` `ether4` (2026-12-05; flat bootstrap LAN,
  `192.168.88.254` DHCP reservation; Recovery Workstation prerequisite, U1).
- [x] Docker Engine and Docker Compose on `infra_node` (2026-12-07; `docs/infra-node.md` §13;
  desired file `servers/infra_node/desired/docker/daemon.json`).
- [ ] Deploy services incrementally: AdGuard Home (done 2026-12-07, §14), Prometheus,
  Grafana, Uptime Kuma, Loki/syslog, Mosquitto.
- [ ] Monitoring and centralized logging (see "Infrastructure services follow-ups").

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
- [x] Verify Gigabit Ethernet: link 1 Gbps full duplex observed on `hex` `ether4` (owner,
  2026-12-07; 100 Mbps downshift earlier on the long temporary cable, 2026-12-04).
- [ ] (deferred) Network throughput test (`iperf3`); the Gigabit link is confirmed.
- [x] Verify automatic power-on after power restoration (2026-12-05; graceful shutdown,
  external power removed).
- [ ] Measure actual idle and load power consumption with an external meter (`fam15h_power`
  readings are unreliable).

### Provisioning and operations — `infra_node`

- [x] Configure dedicated SSH public-key authentication (2026-12-05).
- [x] Verify key-only access, then disable SSH password and keyboard-interactive
  authentication and root login (2026-12-05).
- [x] Review installed and enabled services; disable unused multipath, iSCSI, LVM monitoring
  and `wpa_supplicant` (2026-12-05).
- [x] Configure the timezone and verify time synchronization (2026-12-05).
- [x] Host firewall (UFW): deny incoming, allow outgoing, deny routed; SSH from
  `192.168.88.0/24` only (2026-12-05).
- [x] Enable automatic security updates without automatic reboot (2026-12-05).
- [ ] Define reboot and kernel-update handling (how pending reboots are noticed, when and by
  whom they are done).
- [x] Revise the `infra_node` UFW SSH rule and Netplan addressing for the VLAN migration
  (2026-12-05: static `10.69.50.11/24`; SSH from `10.69.99.0/24` only; bootstrap rule removed).
- [ ] Resolve the UFW routed-policy discrepancy on `infra_node`: the final status reported
  routed firewalling as disabled, the hardening record said "deny routed" (not equated with
  IP forwarding; no regression claimed).
- [ ] Monitor SSD SMART attributes over time (incl. Soft ECC Correction, high power-on hours;
  SMART monitoring active since 2026-12-05).
- [ ] Review BIOS update options (separate maintenance task).
- [ ] (deferred) Secure Boot compatibility investigation (Secure Boot disabled after MOK
  errors).

### Recovery Workstation — `infra_node` (U1, `docs/recovery.md`)

- [x] Local console, recovery SSH key for `netadmin` on `hex` and `hap`, SSH aliases and
  WinBox TCP reachability from `infra_node` on the bootstrap LAN (2026-12-05, I11).
- [ ] Practical recovery test after a VLAN configuration failure.
- [ ] MAC-WinBox recovery from `infra_node`.
- [ ] Recovery when IP connectivity is unavailable in the VLAN architecture (e.g. VLAN 50 or
  bridge failure on `hex`). Bootstrap-stage static-address recovery without DHCP was tested
  2026-12-05 (owner).
- [x] Recovery access policy on `hex` after VLAN segmentation (2026-12-05, I12: VLAN 50 ingress,
  source `INFRA-NODE`, `available-from`; SSH keys required).
- [ ] Recovery administration of `hap` from `infra_node` (not permitted today; decide the
  path and migrate the old `hap` alias on `infra_node`).
- [ ] Offline Management access to `hap` without `hex` DHCP (unverified; a static Management
  client address is a potential option, not a tested procedure).
- [ ] Netinstall procedure for `hex` and `hap` from `infra_node` (untested last resort).
- [ ] Backup strategy for the recovery SSH key.
- [ ] Verify the `hex` and `hap` host-key fingerprints in `infra_node`'s `known_hosts` against
  the fingerprints shown on the devices (out of band).

### Preventive hardware maintenance — `infra_node`

Deferred (owner decision, 2026-12-04): cooling performance is satisfactory. Not a mandatory
next step; do it only when justified by temperature measurements, increased noise or other
evidence of degraded cooling.

- [ ] (deferred) Clean fans and heatsinks.
- [ ] (deferred) Replace CPU thermal paste (owner's existing Endorfy Pactum 4; no PTM7950
  purchase).
- [ ] (deferred) Inspect existing thermal pads; replace only if necessary.

### `compute_node`

- [x] Check the link speed on `hex` `ether5`: 1 Gbps full duplex while powered on (owner,
  2026-12-07); DHCP lease `10.69.70.199` in VLAN 70, reported hostname `yt-worker`. The node
  was not configured or modified; SSH access not confirmed.
- [ ] Provision `compute_node` at `10.69.70.11/24` (AD-24) and run the VLAN 70 acceptance.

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
