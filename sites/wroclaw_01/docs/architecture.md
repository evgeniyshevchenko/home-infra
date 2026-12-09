# wroclaw_01 — Architecture

Sources: owner-reported context, the sanitized pre-hardening baselines
`network/{hex,hap}/observed/*-baseline-7.24.7.rsc` (exported 2026-12-03), owner-run read-only
diagnostics (§3.4), changes I1–I20 (§3.6), the hardened baselines
`network/{hex,hap}/observed/*-hardened-7.24.7.rsc` (exported 2026-12-03, §3.8), the
recovery-ready baselines `network/{hex,hap}/observed/*-recovery-ready-7.24.7.rsc` (exported
2026-12-05, §3.9) and the VLAN-ready baselines
`network/{hex,hap}/observed/*-vlan-ready-7.24.7.rsc` (exported 2026-12-05, §3.10) and the
`hap` Zeon-ready baseline `network/hap/observed/hap-zeon-ready-7.24.7.rsc` (exported
2026-12-06, §3.11) and the `hex` WAN-ready baseline
`network/hex/observed/hex-wan-ready-7.24.7.rsc` (exported 2026-12-06, §3.12) and the
2026-12-09 baselines `network/hex/observed/hex-2026-12-09.rsc` and
`network/hap/observed/hap-2026-12-09.rsc` (§3.13).
Labels: **verified** (seen in exports), **reported** (owner), **proposal** (not approved).

Section 1 describes the current state (VLAN segmentation, 2026-12-05; Xiaomi, `hap` and
direct WAN updates 2026-12-06; final AD-16 topology and `xiaomi_01` deployment 2026-12-07,
I17; `infra_node` container runtime, AdGuard Home and the `hex` DNS relay 2026-12-07, I18). Section 3.1 describes
the pre-hardening baselines; changes since then are recorded in §3.6, and the current observed
baselines are in §3.12 (`hex`) and §3.11 (`hap`). The detailed Milestone 7 record is [`vlan-migration.md`](vlan-migration.md).

## 1. Current architecture (network operational, 2026-12-07)

**Current state (2026-12-07, owner-reported, I17):** the network is deployed in the AD-16
target topology and operational; Milestone 8 is closed. `xiaomi_01` runs OpenWrt 25.12.6 as a
managed Layer 2 access point on `hex` `ether2` (Management `10.69.99.3`); `xiaomi_02` is
connected behind it through the `xiaomi_01` `lan1` inter-AP trunk (Management `10.69.99.4`);
`hap` is reconnected to `hex` `ether3`; there is no direct connection between `hap` and
`xiaomi_01`. The deployment was manual (AD-38); details: `xiaomi-openwrt-migration.md` §28.

**Update (2026-12-07, owner-reported, I18; Milestone 9 in progress):** `infra_node` runs
Docker Engine and AdGuard Home (`10.69.50.11:53`); the `hex` resolver forwards to it (DNS
relay, AD-39). Other infrastructure services (monitoring, logging) are not deployed.
`compute_node` is physically connected to `ether5` and powered on (1 Gbps, VLAN 70, DHCP
`10.69.70.199`) but not configured; Compute workloads are not deployed. The
paragraphs, diagram notes and "Transitional topology" below the diagram describe the
historical states of 2026-12-05 and 2026-12-06 where they differ.

```mermaid
flowchart TD
    internet((Internet / 5G)) --- zte[ZTE MC889<br/>roof modem<br/>mode not verified]
    zte --- |"PoE injector LAN/Data → ether1<br/>(WAN, DHCP client)"| hex[hex<br/>router and firewall<br/>VLAN gateways .1]
    hex --- |"ether2 trunk 10, 20, 30, 40, 99"| x1[xiaomi_01<br/>OpenWrt L2 AP<br/>10.69.99.3]
    x1 --- |"lan1 → WAN, inter-AP trunk<br/>10, 20, 30, 40, 99"| x2ap[xiaomi_02<br/>OpenWrt L2 AP<br/>10.69.99.4]
    hex --- |"ether3 trunk 60, 99"| hap[hap<br/>Lab AP<br/>10.69.60.2 / 10.69.99.2]
    hex --- |"ether4 access VLAN 50"| infra[infra_node<br/>10.69.50.11<br/>Docker, AdGuard Home]
    hex --- |"ether5 access VLAN 70"| compute[compute_node<br/>DHCP 10.69.70.199<br/>not provisioned]
    hap -.- clients[Lab Wi-Fi and ports: VLAN 60<br/>Management VAP: VLAN 99]
```

Historical (2026-12-05 and 2026-12-06): the approved VLAN architecture (`target-architecture.md`) is implemented on `hex`, `hap` and
`infra_node` (change record I12, §3.6; details: `vlan-migration.md`). Since 2026-12-06
`xiaomi_02` runs OpenWrt as a managed Layer 2 access point on `hex` `ether2` (interim topology,
I14), and the ZTE MC889 is connected directly to `hex` `ether1` (I15, roadmap step 8 executed
before step 7; `wan-migration.md`): the `xiaomi_01` routing and NAT layer has been removed from
the production WAN path. The ZTE operating mode, operator-side NAT and public IPv4 availability
are not verified. OpenWrt 25.12.6 has been installed on `xiaomi_01` (I16, 2026-12-06,
owner-reported). The device is not yet configured and sits on a temporary isolated
provisioning network through `hap` (see "Transitional topology"). The rest of the `xiaomi_01`
migration (M8d) and the Infrastructure services are pending. The temporary flat bootstrap
network `192.168.88.0/24` has been removed.

| `hex` port | Configuration (verified) | Connected to (reported) |
|---|---|---|
| `ether1` | WAN (list `WAN`), DHCP client with event script `wan-upstream-sync` (AD-33); not a bridge member | ZTE MC889 PoE injector LAN/Data port (since 2026-12-06, I15); before: `xiaomi_01` LAN |
| `ether2` | tagged trunk 10, 20, 30, 40, 99 | `xiaomi_01` WAN (AD-16, since 2026-12-07, I17); `xiaomi_02` is behind `xiaomi_01` `lan1`. Historical: `xiaomi_02` WAN as an interim uplink (2026-12-06) |
| `ether3` | tagged trunk 60, 99 | `hap` `ether1` (100 Mbps, Fast Ethernet); reconnected after the `xiaomi_01` provisioning (owner, 2026-12-07; temporarily disconnected 2026-12-06, I16) |
| `ether4` | access VLAN 50 | designated Infrastructure access port: `infra_node`; link 1 Gbps full duplex (observed on `hex`, owner, 2026-12-07) |
| `ether5` | access VLAN 70 | designated Compute access port: `compute_node`, powered on, link 1 Gbps full duplex, DHCP lease `10.69.70.199`, reported hostname `yt-worker` (observed on `hex`, owner, 2026-12-07); not configured, SSH access not confirmed. Historical: powered off with a 10 Mbps link (2026-12-06) |

### Transitional topology (historical, 2026-12-06, owner-reported; superseded 2026-12-07 by I17)

`xiaomi_02` is connected directly to `hex` `ether2` as an **interim** migration topology; since
the direct WAN migration (I15, 2026-12-06) `xiaomi_01` (then still on stock firmware; OpenWrt
since I16) is disconnected from the production Ethernet topology, and the status of household clients of its former network is not
reported. The AD-16 target (`xiaomi_01` on `ether2`,
`xiaomi_02` behind it over the inter-floor trunk) is unchanged. The temporary Lab isolation of
2026-12-05 has been reverted (`hap` `ether1` ↔ `hex` `ether3` reconnected, `dhcp60-lab`
re-enabled; actual sequence in `xiaomi-openwrt-migration.md` §8). `xiaomi_02` configuration: I14 and
`xiaomi-openwrt-migration.md` §15–§24. No sanitized OpenWrt snapshot exists. The `hap` SSID
rename is captured in the `hap-zeon-ready-7.24.7` export (§3.11, 2026-12-06); the Management
password change is not visible in exports. OpenWrt Failsafe access to `xiaomi_02` via a
temporary `hap` Recovery Gateway was tested on 2026-12-06 and fully reverted (AD-32, §3.11).

**Temporary isolated provisioning topology for `xiaomi_01`** (historical; 2026-12-06,
owner-reported, I16; `xiaomi-openwrt-migration.md` §27.6; replaced 2026-12-07 by the final
topology, I17; `hap` restoration completed and verified 2026-12-07 (owner): temporary recovery cable removed; `hex` `ether3` ↔ `hap` `ether1`; Management SSH to `hap` `10.69.99.2`; `dhcp60-lab` re-enabled on `vlan60-lab` with `pool60-lab`; a MacBook on `Zeon-Lab` obtained `10.69.60.199`):

- `hex` `ether3` ↔ `hap` `ether1` is disconnected again;
- `hap` `ether2` ↔ `xiaomi_01` LAN2;
- the `xiaomi_01` WAN port is disconnected;
- `dhcp60-lab` on `hap` is disabled;
- `xiaomi_01` (OpenWrt 25.12.6, not configured) is reachable at `192.168.1.1` from `Zeon-Lab`
  only.

While this topology is in place, `hap` and its Management SSID do not reach `hex`, and the
isolated topology gives no production connectivity (`hex`, Internet). The `hap` Lab DHCP
server is disabled, but the default DHCP/RA services of `xiaomi_01` may still be active on the
isolated segment (state not reported). It is not the desired state and is restored
manually by the owner. The LAN2 cable must be physically disconnected before `hap` is
reconnected to `hex`.

### hex (verified unless noted)

- Bridge with `vlan-filtering=yes`; bridge and trunk ports admit only tagged frames, access
  ports untagged and priority-tagged frames. Eight VLAN interfaces with gateways `.1`.
- DHCP for VLANs 10, 20, 30, 40, 50, 70 and 99; pools `.100–.199`; leases 1 h (Guest) or 1 d;
  gateway and DNS = the VLAN gateway. Resolver with `allow-remote-requests=yes`. Since
  2026-12-07 (I18, AD-39; verified in `hex-2026-12-09`, §3.13) the resolver forwards to AdGuard
  Home: `servers=10.69.50.11`; the ZTE `dynamic-servers` `192.168.254.1` is retained.
- IPv4 firewall: dispatch to `VLAN-INPUT`, `VLAN-ANTISPOOF` and `VLAN-FORWARD`; default deny
  for input and forward; per-zone internet policy (Management, Infrastructure and Compute:
  TCP 80/443, UDP 123 and ICMP only; outbound TCP 22 to the Internet is intentionally not
  permitted, §3.7); only Management → `infra_node` TCP 22 and
  ICMP between VLANs; since 2026-12-08 Management → ZTE Web UI (`192.168.254.1` TCP 80/443)
  as the only upstream-management exception (I19, AD-40; verified in `hex-2026-12-09`, §3.13); VLAN → WAN traffic to `UPSTREAM-NETWORKS` dropped (static legacy Xiaomi
  `192.168.31.0/24` and ZTE management `192.168.254.0/24`, plus the DHCP-assigned WAN subnet
  maintained by `wan-upstream-sync`; AD-33); masquerade to `WAN`;
  FastTrack disabled.
- SSH and WinBox only, `available-from` `10.69.99.0/24` and `10.69.50.11/32`; MAC server
  `none`; MAC-WinBox and neighbor discovery on list `MGMT` only.
- IPv6: `forward=no`, RA and redirects off; input allows ICMPv6 only, forward drops all.
- NTP client (`0/1.pl.pool.ntp.org`), `Europe/Warsaw`, update channel long-term.
- Remaining bootstrap artifact: static DNS entry `router.lan` → `192.168.88.1` (open cleanup).

### hap (verified unless noted)

- Layer 2 Lab access point with VLAN filtering: `ether1` trunk 60, 99 to `hex`;
  `ether2`–`ether5`, `wlan1` and `wlan2` Lab access (PVID 60); virtual AP `wlan-mgmt` on
  `wlan1` for Management (PVID 99).
- `10.69.60.2/24` (Lab DHCP service, pool `.100–.199`, gateway and DNS `10.69.60.1`) and
  `10.69.99.2/24` (Management); default route and DNS `10.69.99.1`.
- Not a router: IPv4 and IPv6 forwarding disabled, forward chain drops all, no NAT.
- Input: from the Lab, only DHCP and ICMP are accepted (rules match the incoming interface,
  not a destination address); SSH and WinBox only from `MGMT`, `available-from`
  `10.69.99.0/24`; established/related accepted before anti-spoofing (reason:
  `vlan-migration.md` §6).
- Wireless (legacy package): SSID `Lab` on both bands (`homelab-security`); SSID `Management`
  visible (AD-23, `management-security`, WPS disabled); 2.4 GHz fixed at 2437 MHz, 5 GHz
  automatic frequency. **Renamed 2026-12-06 (I14, AD-27):** `Zeon-Lab` (`wlan1`, `wlan2`) and
  `Zeon-Management` (`wlan-mgmt`), verified in `hap-zeon-ready-7.24.7` (§3.11); Management
  password changed to the 32-character password shared with `xiaomi_02` (owner-reported; not
  visible in exports); profiles and channels unchanged.
- MAC server, MAC-WinBox, neighbor discovery, IPv6 and NTP as on `hex`.
- **Temporary state (historical, 2026-12-06, owner-reported, not visible in any export):**
  `ether1` was disconnected from `hex`, `dhcp60-lab` disabled and `ether2` (Lab access)
  connected to `xiaomi_01` LAN2 for the isolated provisioning network (I16). Reverted:
  `hap` restoration completed and verified 2026-12-07 (owner): temporary recovery cable removed; `hex` `ether3` ↔ `hap` `ether1`; Management SSH to `hap` `10.69.99.2`; `dhcp60-lab` re-enabled on `vlan60-lab` with `pool60-lab`; a MacBook on `Zeon-Lab` obtained `10.69.60.199`. The restored state (`dhcp60-lab` enabled) is confirmed in the export `hap-2026-12-09` (§3.13).

### Network responsibilities today (2026-12-07)

| Function | Household and production VLANs (10, 20, 30, 40, 99) | Lab (60) |
|---|---|---|
| Internet uplink | ZTE MC889 directly on `hex` `ether1` (I15) | same |
| Routing / NAT | `hex` (ZTE and operator-side NAT not verified) | `hex` |
| DHCP / DNS | `hex` (DHCP for seven VLANs, DNS for all eight); the `hex` resolver forwards to AdGuard Home on `infra_node` (relay, AD-39, since 2026-12-07) | DHCP `hap` (VLAN 60 only; re-enabled and verified 2026-12-07), DNS `hex` (relayed to AdGuard Home) |
| Wi-Fi | `xiaomi_01` and `xiaomi_02` (OpenWrt Layer 2 APs: Zeon-Work, -Home, -IoT, -Guest, -Management); the Management SSID also on `hap` | `hap` (Zeon-Lab) |

DNS path (2026-12-07, AD-39): clients → `hex` resolver (VLAN gateway address) → AdGuard
Home `10.69.50.11:53` → Cloudflare DoH (`https://1.1.1.1/dns-query`, fallback
`https://1.0.0.1/dns-query`). AdGuard Home accepts queries from `10.69.50.1` only and sees
no individual clients.

Re-addressing of all household devices from the former `192.168.31.0/24` network is not
reported (U15); internet access over Zeon-Home, Zeon-Work and Zeon-Guest was verified with test
clients (I17).

### Bootstrap state (historical, until 2026-12-05)

Until the migration, the lab was a flat bootstrap network `192.168.88.0/24`: `hex`
`192.168.88.1/24` with DHCP, DNS and NAT, `hap` `192.168.88.2/24` as a bridged access point
(SSID `Homelab`), a forward rule isolating `192.168.31.0/24`, and `infra_node` on `ether4` with
a DHCP reservation (`192.168.88.254`, I10). Its observed configuration is recorded in §3.1,
§3.8 and §3.9 and in the historical snapshots (`bootstrap-history.md`).

The bootstrap-stage descriptions below are kept for reference; references to the bootstrap
state of §1 in §3 and in older records point here.

#### hex at the end of the bootstrap stage (verified unless noted)

- `ether1` WAN (interface list `WAN`), DHCP client. `ether2`–`ether5` in `bridge` (list `LAN`).
- `bridge` 192.168.88.1/24; DHCP server pool `.10–.254`, DNS and gateway `.1`.
- DNS resolver with `allow-remote-requests=yes`; input chain drops non-LAN traffic.
- Masquerade to `WAN`. IPv4 and IPv6 FastTrack rules present but disabled.
- Bootstrap rule (first in forward chain): drop `bridge → ether1` to `192.168.31.0/24`.
- Otherwise RouterOS default firewall (IPv4 and IPv6).
- IPv6: `forward=no`, `accept-router-advertisements=no`, `accept-redirects=no`.
- NTP client (`0/1.pl.pool.ntp.org`), `Europe/Warsaw`, update channel long-term.
- Neighbor discovery, MAC server and MAC-WinBox limited to list `LAN`.
- WAN and routing (read-only diagnostics, §3.4 V9): DHCP client on `ether1` bound, dynamic
  address `192.168.31.49/24`, DHCP server, gateway and peer DNS `192.168.31.1`,
  `use-peer-dns=yes`, `use-peer-ntp=yes`; default route via `192.168.31.1` (distance 1,
  `check-gateway=none`); connected networks `192.168.31.0/24` (`ether1`) and
  `192.168.88.0/24` (`bridge`). Consistent with the bootstrap architecture.
- Not visible in exports: NTP sync status (reported as synchronized). Services, users,
  RouterBOOT and disks: see §3.4.
- Since I10 (§3.6, verified in export): static DHCP lease `192.168.88.254` for `infra_node`
  (inside the dynamic pool range `.10–.254`; see §3.9). Isolation rule and disabled FastTrack
  unchanged.

#### hap at the end of the bootstrap stage (verified unless noted)

- `ether2`–`ether5`, `wlan1`, `wlan2` in `bridge` (list `LAN`); `ether1` unused (list `WAN`).
  Since I9 (§3.6, verified in export): `ether1` is the uplink to `hex` `ether3` and a bridge
  member (comment `Uplink to hex`); it is no longer in the `WAN` list, which is now empty.
  All five Ethernet ports, `wlan1` and `wlan2` are in `bridge`. VLAN filtering is not enabled.
- `bridge` 192.168.88.2/24, default route and DNS server `192.168.88.1`.
- Baseline export: DHCP server and DHCP client disabled; masquerade disabled; remote DNS
  requests not enabled.
- Since I8 (§3.6, verified through device output): pure Layer 2 access point. No DHCP server,
  DHCP network, DHCP client, IP pool, NAT rules or static DNS entries; IPv4 forwarding and
  ICMP redirects disabled; FastTrack rule disabled; IPv6 forwarding disabled; bridge FastPath
  active with `use-ip-firewall: no`; default route via `192.168.88.1` for management traffic
  only; NTP synchronized.
- Legacy `/interface wireless`: SSID `Homelab` on both bands, `ap-bridge`, country Poland,
  security profile `homelab-security` (WPA2-PSK).
- IPv6 settings and NTP as on `hex`.
- Services, users, RouterBOOT and disks: see §3.4 (read-only diagnostics).

## 2. Target architecture (approved, partly implemented)

The target network was approved by the owner on 2026-12-03 and is defined in
[`target-architecture.md`](target-architecture.md), the single authoritative source for
addressing (`10.69.0.0/16`, site ID 69), VLANs and zones, internet and firewall policy,
physical topology, wireless, the autonomous Lab, the management plane, DHCP, DNS, naming,
corporate VPN requirements, the migration roadmap and unresolved implementation details.
Decisions: §4.

Implemented (2026-12-05, I12): VLANs, DHCP, routing, internet policy and the default-deny
firewall on `hex`; the Lab VLAN, autonomous Lab DHCP and the Management Wi-Fi on `hap`; the
migration of `infra_node` to VLAN 50 (roadmap steps 2 and 3; step 4 partly). Implemented
2026-12-06 (I13, I14): `xiaomi_02` as an OpenWrt Layer 2 access point on the interim `ether2`
uplink (roadmap steps 5 and, largely, 6). Implemented 2026-12-06 (I15): the direct ZTE WAN
connection on `hex` `ether1` (roadmap step 8, executed before step 7; ZTE operating mode not
verified). Implemented 2026-12-07 (I17, manual deployment, AD-38): `xiaomi_01` as an OpenWrt
Layer 2 AP and the AD-16 target topology (roadmap step 7; step 9 partly). Implemented
2026-12-07 (I18, roadmap step 10 partly): Docker on `infra_node` and AdGuard Home behind the
`hex` DNS relay (AD-39). Not implemented: the service-specific firewall exceptions, the
automatic DNS fail-open of AD-14, the direct per-VLAN DNS design (AD-39), local DNS names,
monitoring and logging, IPv6 and WireGuard (deferred).

In short: `hex` is the central router and firewall for eight VLANs (10 Work, 20 Home,
30 IoT, 40 Guest, 50 Infrastructure, 60 Lab, 70 Compute, 99 Management); the Xiaomi devices
become OpenWrt Layer 2 access points; `hap` is an autonomous Lab access point with its own
VLAN 60 DHCP and default-allow internet in connected mode; management uses VLAN 99 with a
visible Management Wi-Fi as the primary access path (AD-23; WireGuard deferred); KISS is a
design principle.

### Constraints

- `hex` has 5 Gigabit ports including WAN and no switch: all four LAN ports are allocated in
  the target (`target-architecture.md` §6).
- `hap` has Fast Ethernet only (100 Mbps) and 16 MiB storage / 64 MiB RAM; it stays out of
  the production forwarding path.
- The target requires OpenWrt on both Xiaomi devices; on both, the VLAN trunk, six virtual
  APs and per-AP Guest isolation work (I14, I17, owner-reported); roaming and cross-AP Guest
  isolation are not verified.
- Owner's MacBook has no Ethernet adapter; physical recovery relies on `infra_node` on
  `ether4` (AD-22).
- Production household connectivity must not be disrupted by lab work.
- AI node must not become a dependency of DNS, DHCP or routing.

## 3. Findings from the baseline review (2026-12-03)

### 3.1 Confirmed configuration findings (from exports)

| # | Finding |
|---|---|
| C1 | Homelab Wi-Fi clients share one L2/L3 network (`192.168.88.0/24`) with the management addresses of `hex` and `hap`. The input chains accept all traffic from interface list `LAN`, which includes the wireless interfaces. |
| C2 | MAC server, MAC-WinBox and neighbor discovery are limited to list `LAN`, i.e. also available to Homelab Wi-Fi clients. |
| C3 | The bootstrap isolation rule matches only destination `192.168.31.0/24`. Other upstream destinations are not covered by this rule. |
| C4 | `hap` has the default IPv4 FastTrack rule **enabled** (`hex` has it disabled). `hap` does not route, so the practical effect is expected to be minimal. Baseline state; resolved by I8 (rule disabled, IPv4 forwarding off). |
| C5 | `/disk settings auto-media-sharing=yes auto-smb-sharing=yes` on both devices (baseline state; changed afterwards, see §3.6, I2). |
| C6 | Default IPv6 input rules accept IKE/IPsec from any interface. IPv6 forwarding is disabled. |
| C7 | `hap` keeps unused defconf objects: IP pool, DHCP server network, `router.lan` static DNS entry, disabled DHCP client, `ether1` in list `WAN`. Baseline state; objects removed by I8 (`ether1` remains in list `WAN`). |
| C8 | Wireless security uses WPA2-PSK; no management-frame protection configured. |

### 3.2 Inferred risks and items requiring read-only verification

Unless the status says otherwise, these are **not** confirmed and need read-only checks on the
devices or controlled tests.

| # | Item | How to verify | Status (2026-12-03) |
|---|---|---|---|
| R1 | Which RouterOS management services (WinBox, SSH, WebFig, API, Telnet, FTP, ...) are enabled and from which addresses. Exports omit `/ip service` when defaults are unchanged, so the export alone does not prove what is enabled or reachable. | `/ip service print` on both devices | Partly resolved: after I3 and I4 only SSH and WinBox are enabled among the static administrative services; no service-level source-address restrictions (V7). TCP reachability from the admin MacBook on Homelab verified through terminal output (§3.7): SSH (22) and WinBox (8291) open on both devices; FTP, Telnet, HTTP, 443, bandwidth test (2000), API and API-SSL refused. Not tested: other clients and network segments, unlisted TCP ports, UDP services, MAC-level access. |
| R2 | Given C1/C2, any Homelab client could reach enabled management services. Severity depends on R1 and on account/password hygiene. | R1 + `/user print` | Open, reduced. Current state: default `admin` disabled and `netadmin` enabled (I5, verified through device output); SSH accepts public keys only with strong crypto (I7, verified through device output); SSH positive and negative authentication tests owner-confirmed (I7); WinBox remains password-authenticated; FTP, Telnet, HTTP, API, API-SSL and reverse-proxy disabled (I3, I4). SSH and WinBox are reachable from the admin MacBook on Homelab (§3.7); reachability from other Homelab clients is inferred from C1 and the missing source-address restrictions (V7), not tested. MAC-level management access is unchanged (C2, V4). Management isolation is pending (H6, H7, VLAN design). |
| R3 | Whether upstream management interfaces (e.g. ZTE modem) are reachable from Homelab despite C3. Not tested. | Identify modem address; test reachability from a Homelab client without changing configuration | Open |
| R4 | Whether C5 has any effect (only relevant with attached storage). | `/disk print` | Resolved: no disks were attached (V5), and automatic SMB and media sharing have since been disabled on both devices — verified through owner-supplied device output (I2). |
| R5 | RouterBOOT versions are reported, not visible in exports. | `/system routerboard print` | Resolved: verified (V1). |
| R6 | Origin and reachability of the dynamic bandwidth-test service on `hap` (V6). | `/tool bandwidth-server print` on both devices | Resolved: the bandwidth server was enabled on both devices without address restrictions (V8); disabled on both (§3.6, I1). Why a dynamic service entry was listed only on `hap` was not determined. |

Upstream network isolation is recorded as a requirement for the firewall design. No filtering
changes are approved at this stage.

### 3.3 Discrepancies between context and exports

| # | Observation |
|---|---|
| D1 | `hex-pre-upgrade.rsc` (RouterOS 7.21.5) lacks the bootstrap isolation rule and the `/ipv6 settings` block that exist in the baseline. Consistent with the reported loss of settings during the `hex` update; root cause not confirmed. See `bootstrap-history.md`. |
| D2 | `hex-baseline.rsc` and `hex-baseline-7.24.7.rsc` are identical except the export timestamp. |
| D3 | Context lists only IPv6 FastTrack for `hap`; the IPv4 FastTrack rule is enabled (C4). |
| D4 | Export timestamps of `hap-initial`, `hap-bootstrap` (2026-02-11) and `hex-bootstrap` (2026-07-02) predate NTP configuration and are probably not reliable. |
| D5 | `/disk` sharing settings (C5) are not mentioned in the context. |

### 3.4 Read-only diagnostics (2026-12-03)

Read-only commands run by the owner on both devices; results reported by the owner. No
configuration was changed. Device identifiers, login timestamps and session details are not
recorded.

| # | Finding | Devices |
|---|---|---|
| V1 | RouterBOOT `current-firmware` and `upgrade-firmware` are both 7.24.7. | `hex`, `hap` |
| V2 | `/ip service`: FTP, SSH, Telnet, HTTP (WebFig), WinBox, API, API-SSL and reverse-proxy are listed as enabled; HTTPS (WebFig over TLS) is disabled. Source-address limits: see V7. Actual reachability has **not** been tested. Pre-hardening state; see I3, I4. | `hex`, `hap` |
| V3 | Only the default `admin` account exists, in group `full`. Pre-hardening state; see I5. | `hex`, `hap` |
| V4 | MAC server, MAC-WinBox and neighbor discovery are restricted to interface list `LAN` (consistent with C2; `LAN` includes the Homelab Wi-Fi on `hap`). | `hex`, `hap` |
| V5 | `/disk`: no disks listed; automatic SMB sharing enabled with SMB user `guest`; automatic media sharing enabled on `bridge` (consistent with C5). State before the change in §3.6 (I2). | `hex`, `hap` |
| V6 | A dynamic bandwidth-test service is listed (see V8, R6). | `hap` |
| V7 | All static administrative services have `available-from=""`, i.e. **no service-level source-address restriction**; `vrf=main`; maximum 20 sessions per service. At the time, actual TCP reachability from Homelab had not been tested. Pre-hardening observation; the missing source-address restrictions still apply after I3. TCP reachability from the admin MacBook was verified later (§3.7). | `hex`, `hap` |
| V8 | Bandwidth server before the change in §3.6: `enabled: yes`, `authenticate: yes`, `allocate-udp-ports-from: 2000`, `max-sessions: 100`, `allowed-addresses4` and `allowed-addresses6` empty. | `hex`, `hap` |
| V9 | Routing and WAN as described in §1 (`hex`): DHCP client bound, default route via the upstream router, connected upstream and Homelab networks. Matches the bootstrap architecture. | `hex` |

### 3.5 Hardening proposals and status

H1–H11 are completed (see §3.6); H6 and H7 were implemented with the VLAN migration (I12,
2026-12-05). Items not marked otherwise are proposals: not approved and not implemented. Each is a live change that needs owner approval and a plan with preconditions,
validation, rollback and recovery (`/README.md` workflow, `docs/recovery.md`). Items that
affect management access carry a risk of lockout.

| # | Proposal | Addresses | Lockout risk | Status |
|---|---|---|---|---|
| H1 | Confirm which services and protocols are actually used (WinBox, SSH, file transfer for exports and backups) before disabling anything. | V2 | none (read-only) | **completed** 2026-12-03: required management services are SSH and WinBox (both confirmed working on both devices); all others disabled (I3, I4) |
| H2 | Disable automatic SMB and media sharing on both devices. | V5, C5 | low | **implemented** 2026-12-03 on `hex` and `hap` (I2) |
| H3 | Disable the bandwidth-test server; enable it only temporarily for controlled performance tests. | V6, V8, R6 | low | **implemented** 2026-12-03 on `hex` and `hap` (I1) |
| H4 | Disable unused services: FTP, Telnet, HTTP (www), API and API-SSL. | V2, R2 | low–medium | **implemented** 2026-12-03 on `hex` and `hap` (I3) |
| H5 | Create a named administrator account with a strong password from the password manager, verify login over WinBox and SSH, then disable (not delete) the default `admin` account. | V3, R2 | medium | **implemented** 2026-12-03 on `hex` and `hap` (I5; verified through `/user print` device output) |
| H6 | Restrict the remaining management services to the approved admin source with a service-level source-address limit (shown as the `available-from` field in `/ip service print`; the writable configuration parameter and exact syntax must be verified against RouterOS 7.24.7 before implementation) and enforce interface reachability with input firewall rules (a service source filter is not interface binding, see `/docs/security.md`). | V2, V7, R1, R2 | high | **implemented** 2026-12-05 on `hex` and `hap` (I12): `available-from` limits for SSH and WinBox plus input firewall rules (verified in export); runtime negative tests partly done, remaining tests open (`vlan-migration.md` §8, §13) |
| H7 | Narrow MAC server, MAC-WinBox and neighbor discovery to a dedicated interface list (e.g. wired only). Trade-off: MAC-WinBox is part of recovery Procedure C; decide together with the management access strategy (open question 4). | V4, C2 | high | **implemented** 2026-12-05 on `hex` and `hap` (I12): MAC server `none`, MAC Ping disabled, MAC-WinBox and neighbor discovery on list `MGMT` only (verified in export); Management MAC-WinBox owner-confirmed; MAC Telnet runtime negative test and MAC-WinBox from `infra_node` open |
| H8 | Clean up unused defconf objects on `hap`, including the enabled IPv4 FastTrack rule. | C4, C7 | low | **implemented** 2026-12-03 on `hap`; IPv4 forwarding and redirects also disabled (I8; verified through device output) |
| H9 | Investigate the reverse-proxy service (purpose, listener on port 443, exposure) and decide whether to keep, restrict or disable it. | V2, I3 | low | **completed** 2026-12-03 on `hex` and `hap`: no rules configured, service disabled, verified (I4) |
| H10 | Configure SSH key-based authentication for `netadmin` (private key stays on the admin host, never in Git). | R2 | medium | **implemented** 2026-12-03 on `hex` and `hap` (I6; key inventory verified through device output, key-only login owner-confirmed) — completed |
| H11 | Evaluate disabling SSH password authentication once H10 works on both devices, including the impact on WinBox and recovery access. | R2 | medium–high | **implemented** 2026-12-03 on `hex` and `hap`: `password-authentication=no`, `strong-crypto=yes` (I7; verified through device output) |

Done: new exports and backups collected, exports sanitized (§3.8), hardening batch committed,
target addressing and VLAN architecture approved (§2, `target-architecture.md`). Next: the
migration roadmap (`target-architecture.md` §14). H6 and H7 were implemented during the
management-plane migration (I12, 2026-12-05). Configuration acceptance is complete; their
remaining runtime negative tests stay open (`../TODO.md`).

### 3.6 Implemented changes

#### I1 — Bandwidth Test Server disabled (H3)

| | |
|---|---|
| Date | 2026-12-03 |
| Devices | `hex`, `hap` |
| Approval | Explicitly approved by the owner; applied manually by the owner. |
| Command | `/tool bandwidth-server set enabled=no` (on both devices) |
| Rationale | Not required for normal infrastructure operation; reduces unnecessary service exposure (V8: enabled, no address restrictions) and potential CPU and network resource consumption. Enable it only temporarily for controlled performance tests. |
| Verification | `/tool bandwidth-server print` — expected `enabled: no` |
| Rollback | `/tool bandwidth-server set enabled=yes` |
| Status | Completed and **verified**: owner-supplied post-change output of `/tool bandwidth-server print` shows `enabled: no` on both devices. |

#### I2 — Automatic SMB and media sharing disabled (H2)

| | |
|---|---|
| Date | 2026-12-03 |
| Devices | `hex`, `hap` |
| Approval | Owner decision; applied manually by the owner. |
| Command | `/disk settings set auto-smb-sharing=no auto-media-sharing=no` (on both devices) |
| Previous configuration | `auto-smb-sharing: yes`, `auto-smb-user: guest`, `auto-media-sharing: yes`, `auto-media-interface: bridge` (V5). No disks were attached during the read-only diagnostics. |
| Expected configuration | `auto-smb-sharing: no`, `auto-media-sharing: no` (`auto-smb-user` and `auto-media-interface` not changed by the command) |
| Rationale | Neither router is intended to provide file or media storage services; reduces unnecessary service exposure; prevents automatic sharing of accidentally connected storage devices. |
| Verification | `/disk settings print` — expected `auto-smb-sharing: no` and `auto-media-sharing: no` |
| Rollback | `/disk settings set auto-smb-sharing=yes auto-media-sharing=yes` |
| Status | Completed and **verified**: owner-supplied post-change output of `/disk settings print` shows `auto-smb-sharing: no` and `auto-media-sharing: no` on both devices. |

#### I3 — Unused administrative services disabled (H4)

| | |
|---|---|
| Date | 2026-12-03 |
| Devices | `hex`, `hap` |
| Approval | Approved by the owner; executed manually by the owner. |
| Commands | See below (identical on both devices). |
| Rationale | FTP is unnecessary (file transfers via WinBox or SFTP); Telnet is unnecessary (SSH provides encrypted terminal access); HTTP WebFig is unnecessary (WinBox is the primary management interface); the unencrypted RouterOS API is not required; API-SSL is not currently required and may be enabled later with proper TLS authentication and management access restrictions. Overall: reduce the management-plane attack surface without changing transit traffic policies. |
| Verification | `/ip service print` — output supplied by the owner for both devices after the change (results below). Active IP WinBox connections were visible on both devices; connection addresses, source ports and session details are not recorded. |
| Scope | No firewall, routing, VLAN, DHCP, DNS, NTP or MAC-level management changes. Service-level source-address restrictions (`available-from`) remain unconfigured. |
| Follow-up | SSH connectivity verified after the change: authenticated SSH sessions from the admin MacBook on Homelab to `hex` (192.168.88.1) and `hap` (192.168.88.2), TCP 22 (owner-confirmed, 2026-12-03). These sessions used password authentication (see I6). |
| Rollback | See below. |
| Status | Completed and **verified** through owner-provided `/ip service print` output from both devices. |

Commands:

```routeros
/ip service disable [find where name=ftp]
/ip service disable [find where name=telnet]
/ip service disable [find where name=www]
/ip service disable [find where name=api]
/ip service disable [find where name=api-ssl]
```

Result on both `hex` and `hap`:

| Service | Port | Status |
|---|---|---|
| ftp | 21 | disabled |
| telnet | 23 | disabled |
| www | 80 | disabled |
| www-ssl | 443 | disabled (unchanged) |
| api | 8728 | disabled |
| api-ssl | 8729 | disabled |
| ssh | 22 | enabled |
| winbox | 8291 | enabled |
| reverse-proxy | 443 | enabled (unchanged by I3; disabled later by I4) |

Rollback (restores the previous service state):

```routeros
/ip service enable [find where name=ftp]
/ip service enable [find where name=telnet]
/ip service enable [find where name=www]
/ip service enable [find where name=api]
/ip service enable [find where name=api-ssl]
```

#### I4 — Reverse proxy service disabled (H9)

| | |
|---|---|
| Date | 2026-12-03 |
| Devices | `hex`, `hap` |
| Approval | Owner decision; executed manually by the owner. |
| Investigation | `/ip reverse-proxy print` returned an empty configuration on both devices (no reverse proxy rules). |
| Command | `/ip service disable [find where name=reverse-proxy]` (on both devices) |
| Rationale | No reverse proxy rules are configured; the service is not required by the current infrastructure; reduces unnecessary management-plane service exposure. Future application reverse proxying should preferably run on the infrastructure node (`infra_node`). |
| Verification | `/ip service print` — output supplied by the owner for both devices after the change: `reverse-proxy` disabled; only SSH and WinBox remain enabled among the static administrative services; existing dynamic infrastructure services unaffected. Active IP WinBox connections were visible; connection addresses, source ports and session details are not recorded. |
| Not tested | TCP port 443 reachability before the change. SSH connectivity was verified afterwards (owner-confirmed, see I3 follow-up). |
| Scope | No firewall, routing, VLAN, DHCP, DNS, NTP or MAC-level management changes. Service-level source-address restrictions (`available-from`) remain unconfigured. |
| Rollback | `/ip service enable [find where name=reverse-proxy]` |
| Status | Completed and **verified** through owner-provided `/ip service print` output from both devices. |

#### I5 — Named administrator account; default `admin` disabled (H5)

| | |
|---|---|
| Date | 2026-12-03 |
| Devices | `hex`, `hap` |
| Approval | Owner decision; executed manually by the owner. |
| Changes | Created administrative user `netadmin` in group `full`; verified authenticated SSH and WinBox access with it; then disabled (not deleted) the default `admin` account; confirmed management access with `netadmin` after the change. Credentials are held in the owner's password manager and are not recorded here. |
| Command | `/user disable [find where name=admin]` (on both devices; the user creation command is not recorded) |
| Rationale | Eliminate the active default administrative account; reduce exposure to attacks targeting the default username; keep a recovery option by disabling rather than deleting the original account. |
| Verification | `/user print` — expected: `netadmin` enabled in group `full`, `admin` disabled. |
| Rollback | `/user enable [find where name=admin]`, executed from an authenticated administrative session. |
| Not implemented | SSH key-based authentication (configured later by I6); disabling SSH password authentication (done later by I7); management source-address restrictions; MAC-level management restrictions; management VLAN and isolation (H6, H7, H10, H11). |
| Status | Completed. Initially owner-confirmed only; **verified through device output** later (I7 follow-up): `/user print` on both devices shows `admin` disabled (group `full`) and `netadmin` enabled (group `full`). Last-login timestamps are not recorded. |

#### I6 — SSH key-based authentication for `netadmin` (H10)

| | |
|---|---|
| Date | 2026-12-03 |
| Devices | `hex`, `hap` |
| Approval | Owner decision; configured manually by the owner. |
| Key | Dedicated Ed25519 key pair for site `wroclaw_01`, generated on the owner's MacBook with 100 KDF rounds; separate from personal and corporate SSH keys. The private key stays on the MacBook, outside the repository. The same administrative public key is used on both routers. Key contents and fingerprints are not recorded. |
| Key generation | `ssh-keygen -t ed25519 -a 100 -C "home-infra-wroclaw-01" -f ~/.ssh/home_infra_wroclaw_01` |
| Client aliases | SSH host aliases `hex` and `hap` in the owner's local `~/.ssh/config` (reference below; maintained outside the repository). |
| Initial verification (failed) | Key-only checks `ssh -o PreferredAuthentications=publickey -o BatchMode=yes hex` (and `hap`) returned `Permission denied (publickey,password).` on both devices; `/user ssh-keys print` returned an empty list on both. |
| Root cause | The key pair and client aliases existed on the MacBook, but the public key had not been imported into RouterOS. The earlier successful `ssh hex` / `ssh hap` sessions used password authentication. |
| Remediation | The public key file `home_infra_wroclaw_01.pub` was uploaded to both routers with WinBox and imported for `netadmin`: `/user ssh-keys import public-key-file=home_infra_wroclaw_01.pub user=netadmin`. The temporary uploaded file was scheduled for removal after verification with `/file remove [find where name="home_infra_wroclaw_01.pub"]`; removal later verified: `/file print where name~"home_infra_wroclaw_01"` returned empty results on both devices. |
| Verification | Key-only checks repeated after the import and succeeded on both devices (owner-confirmed). `/user ssh-keys print` device output (supplied later) shows on each device exactly one public key (at the time; two keys since I11): user `netadmin`, type Ed25519, 256 bits, comment `home-infra-wroclaw-01`; the fingerprints match between the devices. **Key inventory verified through device output.** Key contents and fingerprints are not recorded. |
| Not verified | SSH authentication logs have not been supplied. Passphrase protection of the key and macOS Keychain integration have not been independently verified. At the time, the RouterOS SSH password-authentication setting had not been captured (the server offered `password` during the failed checks). Follow-up: `/ip ssh print` before I7 showed `password-authentication: yes-if-no-key`, so password login was already blocked for `netadmin` once its key was imported; I7 then disabled SSH password authentication entirely. |
| Unchanged | No change to SSH password-authentication settings at the time (changed later by I7). No source-address, MAC-level or VLAN changes. |
| Rollback | From an authenticated WinBox session: `/user ssh-keys remove [find where user=netadmin]`. This removes **all** public keys of `netadmin`; whether SSH password login then works depends on the configured SSH authentication policy. **Superseded since I11:** `netadmin` now has two keys (administration and recovery), so this command would remove both SSH administration paths. Do not use it; revoke keys individually as described in I11. |
| Status | Completed. Key inventory and removal of the temporary key file verified through device output; key-only authentication confirmed by the owner (see also I7). |

Client configuration reference (owner's MacBook, not managed by this repository; update
`HostName` when management addresses change during the VLAN migration):

```sshconfig
# Home Infrastructure — Wroclaw 01
Host hex
    HostName 192.168.88.1
    User netadmin
    IdentityFile ~/.ssh/home_infra_wroclaw_01
    IdentitiesOnly yes
    AddKeysToAgent yes
    UseKeychain yes

Host hap
    HostName 192.168.88.2
    User netadmin
    IdentityFile ~/.ssh/home_infra_wroclaw_01
    IdentitiesOnly yes
    AddKeysToAgent yes
    UseKeychain yes
```

#### I7 — SSH policy: public-key only, strong crypto (H11)

| | |
|---|---|
| Date | 2026-12-03 |
| Devices | `hex`, `hap` |
| Approval | Owner decision; executed manually by the owner. |
| Pre-change configuration | `/ip ssh print` (device output supplied for both devices): `ciphers: auto`, `forwarding-enabled: no`, `password-authentication: yes-if-no-key`, `publickey-authentication-options: none`, `strong-crypto: no`, `host-key-size: 2048`, `host-key-type: rsa`. `yes-if-no-key` already blocked password login for users with an imported public key. |
| Command | `/ip ssh set strong-crypto=yes password-authentication=no` (on both devices) |
| Rationale | Enforce public-key authentication for all current and future SSH users; prevent password-based SSH login regardless of whether a user has an imported key; enable stronger SSH cryptographic settings; keep WinBox as an alternative management and recovery channel. |
| Configuration verification | `/ip ssh print` (device output supplied for both devices after the change): `ciphers: auto`, `forwarding-enabled: no`, `password-authentication: no`, `publickey-authentication-options: none`, `strong-crypto: yes`, `host-key-size: 2048`, `host-key-type: rsa`. **Verified through device output.** |
| Authentication tests | Positive: `ssh -o PreferredAuthentications=publickey -o BatchMode=yes hex` (and `hap`) succeeded. Negative: `ssh -o PubkeyAuthentication=no -o PreferredAuthentications=password hex` (and `hap`) gave the expected rejection. **Owner-confirmed** (test output not supplied). |
| Scope | No changes to SSH host keys, WinBox authentication, service source-address restrictions, MAC-level management access, firewall, VLANs, routing, DHCP, DNS or NTP. |
| Rollback | From an authenticated WinBox session: `/ip ssh set strong-crypto=no password-authentication=yes-if-no-key` (restores the previous SSH authentication and cryptographic policy). Not executed. |
| Status | Completed. Configuration verified through device output; authentication behavior confirmed by the owner. |

Current SSH policy on `hex` and `hap` (after I7): public-key authentication only
(`password-authentication: no`), `strong-crypto: yes`, forwarding disabled, RSA 2048 host
key unchanged; only user with an SSH key is `netadmin` (I6). WinBox remains the alternative
management and recovery channel.

#### I8 — `hap` cleanup: Layer 2 access point only (H8)

| | |
|---|---|
| Date | 2026-12-03 |
| Devices | `hap` only; no changes to `hex`. |
| Approval | Owner decision; executed manually by the owner. |
| Pre-change findings | Diagnostic output supplied by the owner: disabled DHCP server without leases; unused DHCP network and address pool; disabled DHCP client on `ether1`; disabled masquerade rule; unused static DNS entry `router.lan`; IPv4 FastTrack rule enabled with zero processed packets; IPv4 forwarding and ICMP redirects enabled; default route via `hex` active; bridge with RSTP and Ethernet hardware offload operational; DNS server `192.168.88.1`; remote DNS requests disabled. |
| Commands | See below. The DHCP network entry was not removed by the find selector; it was inspected and removed by its displayed index. That index was valid only for the configuration at execution time and must not be reused as an automation identifier. |
| Preserved | Management IP address, default gateway, DNS upstream, NTP, Wi-Fi, bridge and RSTP, Ethernet bridge ports, `LAN`/`WAN` interface lists, input firewall rules, forward firewall rules (except the now disabled FastTrack rule), SSH and WinBox configuration, IPv6 security settings. |
| Configuration verification | Post-change device output supplied by the owner: DHCP server, DHCP network, DHCP client, IP pool, NAT rules and static DNS entries empty; IPv4 FastTrack rule disabled and FastTrack not active; IPv4 forwarding `no`; ICMP send redirects `no`; IPv6 forwarding `no`, RA acceptance `no`, redirect acceptance `no`; bridge FastPath active; bridge `use-ip-firewall: no`; default route via `192.168.88.1` and connected management subnet route active; NTP synchronized. **Verified through device output.** |
| Connectivity verification | Terminal output supplied by the owner (results below): ping and HTTPS **verified through output**; DNS resolution works. New SSH key-based sessions `ssh -o BatchMode=yes hex` and `ssh -o BatchMode=yes hap` succeeded (**owner-confirmed**). |
| Rollback | Partial only (not executed): `/ip settings set ip-forward=yes`, `/ip settings set send-redirects=yes`, `/ip firewall filter enable [find where action=fasttrack-connection]`. Removed DHCP, NAT and DNS objects can be reconstructed selectively from the previous configuration export. A full restore of the previous binary backup would also revert I1–I7. |
| Status | Completed and **verified** (configuration through device output; connectivity as stated above). |

Commands (on `hap`):

```routeros
/ip dhcp-server remove [find where name=defconf]
/ip dhcp-client remove [find where interface=ether1]
/ip pool remove [find where name=default-dhcp]
/ip firewall nat remove [find where comment="defconf: masquerade"]
/ip dns static remove [find where name=router.lan]
/ip firewall filter disable [find where action=fasttrack-connection]
/ip settings set ip-forward=no
/ip settings set send-redirects=no
# DHCP network entry (index valid only at execution time):
/ip dhcp-server network print
/ip dhcp-server network remove 0
/ip dhcp-server network print
```

Connectivity results:

| Source | Destination | Average RTT | Packet loss |
|---|---|---:|---:|
| `hap` | `hex` | 0.576 ms | 0% |
| `hap` | google.com | 44.870 ms | 0% |
| admin MacBook (Homelab) | `hex` | 4.934 ms | 0% |
| admin MacBook (Homelab) | `hap` | 4.672 ms | 0% |
| admin MacBook (Homelab) | 1.1.1.1 | 30.406 ms | 0% |
| admin MacBook (Homelab) | home gateway `192.168.31.1` | n/a | 100% (expected, bootstrap isolation rule) |

An HTTPS request to www.google.com returned HTTP/2 200. The blocked ICMP to the home gateway
shows that the existing bootstrap isolation rule still works; it is **not** a comprehensive
isolation test. IPv6 stays enabled for local functionality; disabled IPv6 forwarding does not
imply complete IPv6 traffic isolation (see `/docs/security.md`).

Snapshot and backup state: the pre-hardening `*-baseline-7.24.7` exports and binary backups
predate I1–I8. Restoring those backups would re-enable the bandwidth server,
automatic SMB/media sharing, the five services disabled by I3 and the reverse-proxy service;
restore the previous administrative account and SSH configuration (active default `admin`, no
`netadmin`, no SSH public key, `password-authentication: yes-if-no-key`, `strong-crypto: no`);
and, on `hap`, restore the removed defconf DHCP, NAT and DNS objects, the enabled FastTrack
rule, IPv4 forwarding and ICMP redirects. After such a restore, SSH key login with the
`hex`/`hap` aliases would fail until `netadmin` and its key are recreated, and I1–I8 would
have to be reapplied. New `*-hardened-7.24.7` exports and backups were collected after I8
(§3.8). Existing observed snapshots are not modified.

#### I9 — `hap` uplink moved to `ether1` (bridge member)

| | |
|---|---|
| Date | 2026-12-05 |
| Devices | `hap`; physical recabling of the `hex`–`hap` link |
| Approval | Owner decision; executed manually by the owner using Safe Mode. |
| Change | `ether1` added to the existing `bridge`; `ether1` removed from the `WAN` interface list. Physical link moved to `hex` `ether3` ↔ `hap` `ether1` (previously `ether2` ↔ `ether2`). Commands below. |
| Export evidence | `hap-recovery-ready-7.24.7.rsc`: `/interface bridge port add bridge=bridge comment="Uplink to hex" interface=ether1`; no `ether1` entry in `/interface list member` (the `WAN` list exists but has no members). All five Ethernet ports, `wlan1` and `wlan2` are bridge members. **Verified in export.** |
| Configuration verification | Device output supplied by the owner confirmed `ether1` as a member of `bridge` and no longer a member of the `WAN` interface list. **Verified through device output** (and in export). |
| Connectivity verification | Wi-Fi and SSH connectivity to `hap` after reconnection (owner-confirmed). Link `hex` → `hap`: 100 Mbps full duplex (owner-observed; expected Fast Ethernet limitation). |
| Unchanged | VLAN filtering disabled; no DHCP server or client, NAT or IPv4 forwarding on `hap` (I8); management IP, gateway, DNS, wireless, services and SSH policy. |
| Target note | In the target, `hap` `ether1` becomes the tagged trunk for VLANs 60 and 99 (`target-architecture.md` §6, roadmap step 3). **Not implemented.** |
| Rollback | Not executed. Reverse change from a Safe Mode session: remove `ether1` from the bridge and re-add it to the `WAN` list, and move the uplink cable back to a remaining bridge port. |
| Status | Completed; configuration verified through device output and in export, connectivity owner-confirmed. |

Commands (on `hap`, executed in Safe Mode):

```routeros
/interface bridge port add bridge=bridge interface=ether1 comment="Uplink to hex"
/interface list member remove [find where list=WAN and interface=ether1]
```

#### I10 — Static DHCP reservation for `infra_node` on `hex`

| | |
|---|---|
| Date | 2026-12-05 |
| Devices | `hex` |
| Approval | Owner decision; executed manually by the owner. |
| Change | The existing dynamic DHCP lease of `infra_node` (address `192.168.88.254`, DHCP server `defconf`) was converted into a static lease. Command below; the `host-name` selector matched the lease at execution time only and is not part of the exported static lease. |
| Export evidence | `hex-recovery-ready-7.24.7.rsc`: `/ip dhcp-server lease add address=192.168.88.254 client-id=<REDACTED> mac-address=<REDACTED-MAC> server=defconf`. **Verified in export.** The client identifier and MAC address are redacted by the sanitizer and are not recorded in the repository. |
| Verification | Device output supplied by the owner confirmed a static lease for `192.168.88.254` in state `bound`. **Verified through device output** (and in export). `infra_node` uses gateway and DNS `192.168.88.1` (owner-reported). |
| Observation | `192.168.88.254` lies inside the dynamic pool `default-dhcp` (`.10–.254`). This is bootstrap-only; the target allocation (`/docs/addressing.md`) separates reservations (`.50–.99`) from the dynamic pool. |
| Unchanged | Bootstrap isolation rule (`bridge → ether1` to `192.168.31.0/24` dropped); IPv4 and IPv6 FastTrack disabled; DHCP pool, network and DNS settings. |
| Rollback | Not executed. Remove the static lease; `infra_node` then obtains a dynamic lease. |
| Status | Completed; verified through device output and in export. |

Command (on `hex`):

```routeros
/ip dhcp-server lease make-static [find where host-name="infra"]
```

#### I11 — Recovery SSH key for `netadmin` (U1 preparation)

| | |
|---|---|
| Date | 2026-12-05 |
| Devices | `hex`, `hap` |
| Approval | Owner decision; executed manually by the owner. |
| Key | Dedicated Ed25519 recovery key pair, generated on `infra_node`; the private key stays on `infra_node` and was not copied from the MacBook. Its public key was imported for the existing `netadmin` account on both devices. The MacBook administration key (I6) was kept. Key contents, file paths and fingerprints are not recorded. |
| Cleanup | Temporary public key files removed from both routers and from the MacBook. |
| Verification (device and command output) | Device output supplied by the owner shows two Ed25519 keys for `netadmin` on each router, with matching key inventories on `hex` and `hap`. Command output confirmed the permissions of the recovery key and the SSH client configuration on `infra_node`, ICMP connectivity from `infra_node` to both routers and TCP 8291 (WinBox port) reachability on both. **Verified through device and command output.** Key contents and fingerprints are not recorded. |
| Verification (owner-confirmed) | SSH aliases `hex` and `hap` on `infra_node` work, both from a remote session and directly from the `infra_node` physical console; removal of the temporary public key files. |
| Not independently verified | Passphrase protection of the recovery private key (owner-reported). Host keys were recorded in `infra_node`'s `known_hosts`; whether their fingerprints were compared with the fingerprints shown on the devices was not reported, so out-of-band host-key verification is not established. |
| Scope | Bootstrap LAN only. No change to SSH policy (I7), services, WinBox, MAC server or firewall. It does **not** prove recovery after VLAN, bridge, DHCP or IP failures (U1 stays open). |
| Rollback | Not executed. Revoke the recovery key individually (below). |
| Status | Completed for the bootstrap network; key inventory verified through device output. |

**Revoking one `netadmin` key without losing the other path** (documented only; not
executed):

1. Work on one device at a time. Before revoking, confirm that the key that stays works
   key-only from its own client (the MacBook for the administration key, `infra_node` for the
   recovery key), and keep a separate authenticated WinBox session open as a fallback. Select
   the intended identity explicitly so that no other key from the SSH agent or configuration
   is offered:

   ```sh
   ssh -o IdentitiesOnly=yes -i <private-key-file> -o PreferredAuthentications=publickey \
       -o PasswordAuthentication=no -o KbdInteractiveAuthentication=no netadmin@<device-ip>
   ```

   The keys are passphrase-protected: either enter the passphrase interactively, or load
   exactly that key into the SSH agent first (`ssh-add <private-key-file>`, check with
   `ssh-add -l`) and only then add `-o BatchMode=yes`. `BatchMode=yes` without the key loaded
   in the agent fails even for a valid key, which is not evidence of revocation. `ssh -v`
   shows which key was accepted.
2. List the keys: `/user ssh-keys print detail`. Identify the key to revoke by the attributes
   shown (e.g. comment or key information); do not rely on the order of entries.
3. Remove only that entry: `/user ssh-keys remove <number>`, using the number from the print in
   the same session (valid only at that moment, as in I8). A `[find where ...]` selector may be
   used instead only after the attribute name and value have been checked on RouterOS 7.24.7.
   **Never** use `remove [find where user=netadmin]`: it removes both keys.
4. Verify: `/user ssh-keys print` shows exactly one key; a login with the revoked key fails
   and a login with the remaining key succeeds, each tested with the explicit identity
   selection of step 1 (`IdentitiesOnly=yes`, `-i`), so that a failure is not caused by a
   missing agent passphrase and a success is not caused by the other key. Then repeat on the
   other device.
5. If the private key was compromised or lost, also remove it from the client device and
   record the revocation as a new change record.

#### I12 — VLAN segmentation and network migration (roadmap steps 2 and 3)

| Item | Value |
|---|---|
| Date | 2026-12-05 |
| Devices | `hex`, `hap`, `infra_node` |
| Change | Migration from the flat bootstrap network `192.168.88.0/24` to the approved VLAN architecture: VLAN filtering on both bridges; eight VLAN interfaces, DHCP and the IPv4 firewall (`VLAN-INPUT`, `VLAN-ANTISPOOF`, `VLAN-FORWARD`, default deny) on `hex`; Lab VLAN 60 with autonomous DHCP and the Management virtual AP on `hap`; `infra_node` static `10.69.50.11/24` on access VLAN 50; IP service source restrictions and MAC/neighbor restrictions (H6, H7); bootstrap network removed |
| Method | Staged via a temporary untagged bootstrap VLAN 1 that kept access until the last step; RouterOS Safe Mode; `infra_node` Netplan applied from its local console (owner) |
| Verification | Configuration verified in the `*-vlan-ready-7.24.7` exports (§3.10); runtime acceptance tests owner-reported (`vlan-migration.md` §12–§14) |
| Rollback | No simple rollback. The `*-vlan-ready-7.24.7` backups restore the current VLAN architecture; the `*-recovery-ready-7.24.7` backups restore the previous bootstrap architecture, which also requires coordinated changes to the `infra_node` Netplan, UFW rules and administrative addressing (`recovery.md`). No backup restore has been tested |
| Status | **Implemented**, with the verification limits in `vlan-migration.md` §15 |

The full record (topology, addressing, firewall rule order, the `hap` rule-order decision,
IPv6, management access, wireless, `infra_node` migration, recovery and acceptance tests,
final observations) is [`vlan-migration.md`](vlan-migration.md).

#### I13 — `xiaomi_02` OpenWrt installation (roadmap step 5, in progress)

| Item | Value |
|---|---|
| Date | 2026-12-05 |
| Devices | `xiaomi_02`; temporarily `hap` (Lab isolation) |
| Change | Stock firmware 3.0.22 SSH-unlocked (XMiR-Patcher smartcontroller method, no downgrade, no bootloader replacement); stock backup of all 16 physical MTD partitions and the logical UBI volumes; OpenWrt 25.12.6 (r33311-981c978eff) installed via initramfs on the inactive slot, then clean sysupgrade to SquashFS + UBIFS overlay; original bootloader retained. Temporary: `hap` uplink disconnected and `dhcp60-lab` disabled |
| Method | XMiR-Patcher in a Docker container (AD-26); official images verified against the release manifest; physically isolated Lab on `hap` |
| Verification | Owner-reported (`xiaomi-openwrt-migration.md` §3–§9); stock backup manifests (20/20) and both OpenWrt images verified locally by checksum. No OpenWrt configuration snapshot yet |
| Rollback | None tested. Stock backup local only, not pristine; TFTP recovery and vendor recovery image not prepared; the stock boot slot is not assumed recoverable after the sysupgrade (`recovery.md`) |
| Status | **Implemented** (installation; roadmap step 5). Configuration followed in I14. `xiaomi_02` is not recovery-ready |

The checkpoint record (device, tooling, backup, images, temporary topology, agreed wireless
design, pending work, risks) is [`xiaomi-openwrt-migration.md`](xiaomi-openwrt-migration.md).

#### I14 — `xiaomi_02` Layer 2 AP configuration and hardening; `hap` restoration (roadmap step 6, partial)

| Item | Value |
|---|---|
| Date | 2026-12-05/06 (final backup 2026-12-06 00:44:46 CET) |
| Devices | `xiaomi_02`; `hap` |
| Change | `xiaomi_02`: VLAN-aware bridge `br-trunk` with tagged-only `wan` trunk (10, 20, 30, 40, 99; no PVID, no VLAN 1), Management `10.69.99.4/24` on `br-trunk.99`, `wan`/`wan6` and the temporary recovery LAN removed, LAN1–LAN3 administratively down; three radios and six virtual APs with `Zeon-` SSIDs, WPA2-PSK CCMP, WPS off; Guest `isolate` and `bridge_isolate`; Dropbear key-only, bound to `management`; `uhttpd` disabled; fw4 input/forward reject with Management TCP 22 and ICMP echo-request; IP forwarding off via `99-l2-ap.conf`; `dnsmasq` and `odhcpd` disabled; `ip-bridge` installed. Connected to `hex` `ether2` (interim). `hap`: temporary isolation reverted (actual sequence differs from the planned order, `xiaomi-openwrt-migration.md` §8), `dhcp60-lab` re-enabled, SSIDs renamed `Zeon-Lab` / `Zeon-Management`, Management password shared with `xiaomi_02` |
| Method | Changes over SSH; recovery LAN removal and Dropbear binding under a 180-second automatic rollback safeguard, disarmed after a new Management SSH session (owner) |
| Verification | Owner-reported runtime checks (`bridge vlan show`, `ip link show`, nftables, `fw4 check`, listeners, sysctl), six-network client tests (serving AP of the shared `Zeon-Management` SSID not recorded for every test) and two reboots (`xiaomi-openwrt-migration.md` §16–§22); configuration backup checksums verified locally (§23). No sanitized snapshot; no new `hap` export |
| Rollback | No tested rollback. Local sysupgrade archives exist (sensitive, outside Git); restore not tested; service states and packages need explicit restoration steps (`recovery.md`) |
| Status | **Implemented on `xiaomi_02`** (AD-27 to AD-31); Milestone 8 in progress: `xiaomi_01`, AD-16 target topology, cross-AP Guest isolation, full isolation matrix, restore validation and roaming open |

The configuration and validation record is `xiaomi-openwrt-migration.md` §15–§25.

#### I15 — Direct ZTE → `hex` WAN and upstream isolation automation (roadmap step 8, executed before step 7)

| Item | Value |
|---|---|
| Date | 2026-12-06 (blocks 84.1–86.5) |
| Devices | `hex`; ZTE MC889 (now connected to `hex`; PoE injector and outdoor-unit connection not modified); `xiaomi_01` (disconnected) |
| Change | ZTE PoE injector LAN/Data port connected directly to `hex` `ether1`; `xiaomi_01` disconnected from the production Ethernet topology. No change to NAT, routing or the DHCP client addressing policy. `UPSTREAM-NETWORKS`: static `192.168.254.0/24` "ZTE upstream management network" added (`192.168.31.0/24` retained); system script `wan-upstream-sync` (owner `netadmin`, policy `read,write,test`) installed and attached to the `ether1` DHCP client; the managed entry for the DHCP-assigned WAN subnet created by it (AD-33). Firewall rules, VLANs and NAT unchanged |
| Method | Pre-change export and backup (`hex-pre-wan-isolation-7.24.7`); read-only preflight and a CIDR normalization test with a temporary list (removed); manual and event-driven script runs |
| Verification | Configuration verified in the sanitized `hex-wan-ready-7.24.7.rsc` (§3.12); script body verified identical to the tested source; automation acceptance (nine checks, incl. reboot) and post-reboot VLAN acceptance owner-reported (`wan-migration.md` §9, §10) |
| Rollback | **Not tested.** Procedure and conditional expectations: `recovery.md` Procedure G; local backups `hex-pre-wan-isolation-7.24.7` and `hex-wan-ready-7.24.7` (restore not tested) |
| Status | **Implemented**, with limits: real WAN subnet change, error branches and DHCP-transition races not tested; ZTE operating mode, operator-side NAT and public IPv4 not verified (U10); Compute runtime acceptance pending; Milestone 8 in progress (M8d next) |

The full record is [`wan-migration.md`](wan-migration.md).

#### I16 — `xiaomi_01` OpenWrt installation (roadmap step 7, M8d I0; configuration pending)

| Item | Value |
|---|---|
| Date | 2026-12-06 |
| Devices | `xiaomi_01`; temporarily `hap` (isolated provisioning network) |
| Change | Stock firmware 3.0.22 (region PL, U-Boot 1.0.2, active slot 0) SSH-unlocked with the XMiR-Patcher smartcontroller method (no downgrade, no bootloader replacement). Stock backup: 16 physical MTD dumps, 2 exported logical UBI volumes, empty `mtd18_data.bin` placeholder, separately exported `ubi1_0_data.bin`. OpenWrt 25.12.6 (r33311-981c978eff) installed: initramfs-factory image via method 200 on the inactive `rootfs_1` (stock `mtd13`), then a clean `sysupgrade -n`. Original bootloader retained. Initial root password set. Temporary: `hap` uplink disconnected, `dhcp60-lab` disabled, `hap` `ether2` ↔ `xiaomi_01` LAN2 |
| Method | XMiR-Patcher commit `16a46e3` in the existing Docker image `xmir-patcher:local` (AD-26); official images with the same SHA-256 values as for `xiaomi_02`; device-side SHA-256 check and `sysupgrade -T` before installation |
| Verification | Owner-reported only (`xiaomi-openwrt-migration.md` §27): 20/20 SHA-256 checks in both backup directories (file names and sizes of the first 19 match `xiaomi_02`), image hashes verified after copying, limited UBI1 health values, initramfs boot, reboot, persistent overlay. Not verified locally. Root password authentication not independently verified |
| Rollback | None tested. Stock backup: two copies on the same disk, not pristine, restore untested; TFTP and Failsafe untested on `xiaomi_01`. The stock home-router configuration is gone, so the `recovery.md` Procedure G rollback to a stock `xiaomi_01` upstream no longer applies |
| Status | **Firmware installed**; `xiaomi_01` not configured and **not recovery-ready**. M8d, M8e and Milestone 8 in progress. Temporary topology still active |

The checkpoint record is [`xiaomi-openwrt-migration.md`](xiaomi-openwrt-migration.md) §27.

#### I17 — `xiaomi_01` Layer 2 AP deployment and AD-16 cutover (roadmap step 7, M8d/M8e)

| Item | Value |
|---|---|
| Date | 2026-12-07 |
| Devices | `xiaomi_01`; `xiaomi_02` (re-cabled behind `xiaomi_01` `lan1`); `hap` (reconnected to `hex` `ether3`); `hex` (`ether2` now `xiaomi_01`; no configuration change reported) |
| Change | `xiaomi_01` provisioned through S0–S5 by **manual deployment** of the reviewed stage configuration (AD-38): hardening (S1); `br-trunk` (`wan`, `lan1`) with tagged VLANs 10, 20, 30, 40, 99, Management `10.69.99.3/24` on `br-trunk.99`, firewall, forwarding off, `dnsmasq`/`odhcpd`/`uhttpd` disabled, `lan2`/`lan3` disabled (S2); six VAPs with the radios disabled (S3); temporary recovery access removed (S4) and Wi-Fi activated (S5), S4 and S5 applied together; `ip-bridge 6.18.0-r2` installed from a verified offline index. Physical cutover to the AD-16 topology |
| Method | Provisioning tool (I1/I2) for bootstrap, observation, S0 approval and binding, structural validation of S0–S3 and backups S0–S3 over the recovery endpoint; manual application of each stage; S2 under a temporary detached shell rollback (300 s, `setsid`, `flock`, manual confirmation); final backup over SSH (`sysupgrade -b -`) |
| Verification | Owner-reported (`xiaomi-openwrt-migration.md` §28.6): Management IP and SSH after the final reboot; `xiaomi_02` Management SSH through the trunk; six active APs with correct runtime VLAN membership; both Guest bridge ports isolated; internet on Home, Work and Guest; IoT without internet as intended. Not verified: final S5 structural CLI validation, per-SSID client BSSID and DHCP subnet, full firewall matrix, inter-AP Guest isolation |
| Rollback | S2 rollback armed and cancelled after success; actual restoration **not tested**. No configuration restore tested; Failsafe on `xiaomi_01` intentionally skipped (AD-37 deferred) |
| Status | **Implemented and operational**; Milestone 8 closed. `xiaomi_01` not recovery-ready (`recovery.md`). Dropbear binding finding corrected in the provisioning model afterwards (`/docs/openwrt-ap-provisioning.md` §21) |

#### I18 — `infra_node` container runtime and AdGuard Home; `hex` DNS relay (roadmap step 10, partly; Milestone 9)

| Item | Value |
|---|---|
| Date | 2026-12-07 |
| Devices | `infra_node` (Docker, AdGuard Home); `hex` (resolver upstream) |
| Change | `infra_node`: Docker Engine 29.10.1 from the official Docker APT repository, `/etc/docker/daemon.json` (`local` log driver, 10 MB × 3); AdGuard Home in Docker Compose (`/opt/home-infra/adguardhome`), DNS published on `10.69.50.11:53`, Web UI on `127.0.0.1:3000` only, upstream Cloudflare DoH by IP, allowed client `10.69.50.1` only (`infra-node.md` §13, §14; desired files `servers/infra_node/desired/`). `hex`: `/ip dns set servers=10.69.50.11` and `/ip dns cache flush`; no DHCP, VLAN or firewall change |
| Observed on `hex` afterwards | `servers: 10.69.50.11`, `dynamic-servers: 192.168.254.1` (ZTE, retained), `allow-remote-requests: yes` (owner-reported) |
| Finding | Hostname-based DoH upstream failed because bootstrap DNS (UDP 53 to `1.1.1.1`/`1.0.0.1`) is not permitted by the Infrastructure egress policy; resolved with IP-addressed DoH endpoints, no firewall change (`infra-node.md` §14) |
| Verification | Owner, from `hex`: `google.com` resolved and `doubleclick.net` → `0.0.0.0`, directly against AdGuard Home and through the `hex` resolver; dashboard shows `10.69.50.1` as the only client; Web UI over an SSH tunnel. Not tested: DNS fallback through the ZTE server, startup after a host reboot, corporate VPN compatibility, AdGuard Home backup and restore |
| Rollback | `/ip dns set servers=""` and `/ip dns cache flush` on `hex` (`recovery.md` Procedure H); not executed |
| Snapshot | No new `hex` export was taken at the time: the running `hex` configuration differed from `hex-wan-ready-7.24.7` (§3.12) in `/ip dns servers`. Resolved 2026-12-09: captured in `hex-2026-12-09` (§3.13) |
| Status | **Implemented and operational** (relay architecture, AD-39); Milestone 9 in progress |

#### I19 — Permanent Management access to the ZTE Web UI; temporary Speedtest rules (2026-12-08)

| Item | Value |
|---|---|
| Date | 2026-12-08 |
| Device | `hex` (`infra_node`: Ookla Speedtest CLI installed, `infra-node.md` §15) |
| Change | New `VLAN-FORWARD` rule `Management: ZTE Web UI` (accept TCP 80/443, `10.69.99.0/24` on `vlan99-management` → `192.168.254.1`, `out-interface-list=WAN`), placed after `FORWARD: validate source network` and before `FORWARD: isolate upstream networks` (AD-40). Temporary TCP and UDP 8080 accept rules for Speedtest from `infra_node` were added for testing and **removed** afterwards (absence verified by the owner); they are not part of any desired state |
| Verification | Owner: Management HTTP Web UI and administrator login; `curl` HTTP 302 to `/index.html`; Home TCP 80 timed out; rule counters matched; upstream isolation rule still active. Not tested: HTTPS, ICMP to the ZTE, other VLANs, complete inter-VLAN matrix |
| Commands | Owner-executed `add` commands (ZTE rule; temporary Speedtest TCP rule) and the Speedtest cleanup and absence check recorded verbatim in `wan-migration.md` §13 and `infra-node.md` §15. Repository procedures for re-adding with a duplicate check, ordering check and rollback are documented there and **not tested** |
| Snapshot | No new `hex` export or backup at the time: the running configuration differed from `hex-wan-ready-7.24.7` in `/ip dns servers` (I18) and in this rule (I19). Resolved 2026-12-09: both captured in `hex-2026-12-09`; the temporary Speedtest rules are absent (§3.13) |
| Diagnostics | Initial Internet performance investigation recorded in `wan-migration.md` §14 (no configuration change; FastTrack stays disabled) |
| Status | **Implemented** |

#### I20 — `xiaomi_02` `lan1` and `lan2` as wired Home access ports (2026-12-08)

| Item | Value |
|---|---|
| Date | 2026-12-08 |
| Device | `xiaomi_02` only (no change on `hex`, DHCP, DNS or firewall; `xiaomi_01` unchanged) |
| Reason | Television and PlayStation 5 Pro, wired to `xiaomi_02`, had no connectivity: its LAN ports were not members of the production bridge (§16 of `xiaomi-openwrt-migration.md`: LAN1–LAN3 unused) |
| Change | Owner-executed: `uci add_list network.trunk.ports='lan1'`, `uci add_list network.trunk.ports='lan2'`, `uci add_list network.vlan20.ports='lan1:u*'`, `uci add_list network.vlan20.ports='lan2:u*'`, `uci commit network`, `/etc/init.d/network reload`. Result: `wan` tagged trunk 10, 20, 30, 40, 99; `lan1` and `lan2` untagged VLAN 20 with PVID (Home access); `lan3` unused (AD-41) |
| Verification | Owner: `bridge vlan show` — `lan1` and `lan2` only VLAN 20, PVID, egress untagged; `wan` kept all five tagged VLANs; Wi-Fi VLAN membership intact; Management SSH available after the reload; both ports administratively up and members of `br-trunk` (NO-CARRIER until the cables were moved to the intended ports); the connected devices then worked |
| Not tested | Reboot persistence; untagged-ingress negative test on `wan`; a new `xiaomi_02` configuration backup (the existing backups predate the change) |
| Status | **Implemented** |

### 3.7 Verification activities (no configuration changes)

#### TCP service reachability from the admin MacBook (R1), 2026-12-03

Run from the administrative MacBook on Homelab (results verified through owner-supplied
terminal output):

```sh
for host in 192.168.88.1 192.168.88.2; do
    echo
    echo "=== Testing $host ==="
    for port in 21 22 23 80 443 2000 8291 8728 8729; do
        nc -G 2 -zv "$host" "$port" 2>&1
    done
done
```

| Port | Service | `hex` | `hap` |
|---|---|---|---|
| 21 | FTP | refused | refused |
| 22 | SSH | open | open |
| 23 | Telnet | refused | refused |
| 80 | HTTP | refused | refused |
| 443 | HTTPS / reverse proxy | refused | refused |
| 2000 | Bandwidth test server | refused | refused |
| 8291 | WinBox | open | open |
| 8728 | API | refused | refused |
| 8729 | API-SSL | refused | refused |

18 checks, all as expected: 4 open (SSH and WinBox on both devices), 14 refused, no
timeouts, no unexpectedly open port. This is consistent with I1, I3 and I4.

Scope limitation: only the administrative MacBook on Homelab was tested. Other clients, other
network segments (e.g. the upstream `192.168.31.0/24` side of `hex`), unlisted TCP ports,
UDP services and MAC-level access were not tested.

#### Outbound SSH from Management to GitHub (2026-12-06, owner-reported)

Documentation-only follow-up to the M8c checkpoint; no configuration change. During the M8c
commit and push, GitHub SSH over TCP 22 timed out from `Zeon-Management` (VLAN 99). Tests from
the MacBook on `Zeon-Management` (client `10.69.99.101`):

| Test | Result |
|---|---|
| GitHub DNS resolution | PASS |
| GitHub ICMP | PASS (3/3) |
| `github.com` TCP 22 | **TIMEOUT** |
| `github.com` TCP 443 | PASS |
| `ssh.github.com` TCP 443 | PASS |
| SSH authentication over TCP 443 (`ssh -T -p 443 git@ssh.github.com`) | PASS (existing key accepted) |

Cause: the intended Management Internet policy. The owner's inspection of the live `hex`
`VLAN-FORWARD` chain confirmed that Management may reach the Internet only via TCP 80/443,
UDP 123 (NTP) and ICMP, and that all other traffic is denied unless explicitly permitted;
the same rules, followed by `FORWARD: default deny`, are present in the sanitized
`hex-vlan-ready-7.24.7.rsc` (verified). The internal Management → `infra_node` SSH exception
is unaffected. Outbound TCP 22 to the Internet is intentionally not permitted: this is
expected behaviour, not a defect.

Owner decision (2026-12-06): the firewall policy is preserved; no outbound SSH exception is
added; the global MacBook SSH configuration and the Git remotes are not changed. Regular
development and Git operations use `Zeon-Work`; the Management VLAN remains dedicated to
infrastructure administration. No architecture decision changes and no open issue results.

Notes:

- Tested: SSH authentication to GitHub over TCP 443. **Not tested:** the one-time Git push
  command for exceptional use from Management (`recovery.md`, "Troubleshooting — GitHub SSH
  from the Management VLAN").
- Git and OpenSSH do not fall back from TCP 22 to TCP 443 automatically.
- SSH over TCP 443 is not HTTPS. The firewall filters by transport protocol and destination
  port, not by application-layer protocol; permitting TCP 443 is not HTTPS enforcement.
- The same outbound port restriction applies to Infrastructure and Compute according to their
  current firewall rules. Infrastructure, tested later on 2026-12-06 directly on `infra_node`
  with Bash `/dev/tcp` (`wan-migration.md` §10): `github.com` TCP 22 **TIMEOUT**, TCP 443
  **CONNECTED** — TCP connectivity only; SSH authentication over TCP 443 was **not** tested
  from Infrastructure. Compute GitHub connectivity remains untested.

### 3.8 Hardened baseline (2026-12-03)

New exports and binary backups were collected by the owner after I1–I8:

| Device | Sanitized snapshot (tracked) | Local only (ignored) |
|---|---|---|
| `hex` | `network/hex/observed/hex-hardened-7.24.7.rsc` | `hex-hardened-7.24.7.rsc` (raw), `hex-hardened-7.24.7.backup` |
| `hap` | `network/hap/observed/hap-hardened-7.24.7.rsc` | `hap-hardened-7.24.7.rsc` (raw), `hap-hardened-7.24.7.backup` |

These snapshots were the observed baseline until 2026-12-05 (superseded by §3.9);
`*-baseline-7.24.7.rsc` is the pre-hardening baseline. The backups were created with encryption requested by the owner;
encryption and recoverability have **not** been verified, and no restore has been tested.

Export comparison with the pre-hardening baselines (sanitized files). Every difference matches
I1–I8; no unexpected differences were found.

| Item | Export evidence (`*-hardened-7.24.7.rsc`) | Other evidence |
|---|---|---|
| RouterOS version | header `by RouterOS 7.24.7` (both) | — |
| Auto SMB/media sharing off (I2) | `auto-smb-sharing=yes` and `auto-media-sharing=yes` no longer exported (default values are omitted); `auto-media-interface=bridge` remains (both) | device output (I2) |
| Bandwidth server off (I1) | `/tool bandwidth-server set enabled=no` (both) | device output (I1), TCP 2000 refused (§3.7) |
| Unused services off (I3, I4) | `/ip service set <ftp, telnet, www, reverse-proxy, api, api-ssl> disabled=yes` (both); SSH and WinBox not listed, i.e. at their enabled default | device output (I3, I4), TCP results (§3.7) |
| SSH policy (I7) | `/ip ssh set password-authentication=no strong-crypto=yes` (both); forwarding not exported (default, `no` per device output) | device output and owner-confirmed tests (I7) |
| Users, SSH keys (I5, I6) | not contained in text exports | device output (I5, I6) |
| NTP, time zone, IPv6 settings | unchanged (`*.pl.pool.ntp.org`, `Europe/Warsaw`, `forward=no`, RA and redirects off) (both) | NTP synchronized on `hap` (I8) |
| `hex` WAN, DHCP, NAT, DNS | DHCP client on `ether1`, DHCP server, pool and network, masquerade, `allow-remote-requests=yes`, static DNS entry unchanged | routing and WAN (V9) |
| `hex` bootstrap isolation and FastTrack | isolation rule unchanged; IPv4 and IPv6 FastTrack rules still disabled | ICMP to `192.168.31.1` blocked (I8) |
| `hap` cleanup (I8) | DHCP server, network, client, pool, masquerade and `router.lan` removed; FastTrack rule `disabled=yes`; `/ip settings set ip-forward=no send-redirects=no` | device output (I8) |
| `hap` preserved items | `192.168.88.2/24` on `bridge`, default route via `192.168.88.1`, DNS server `192.168.88.1`, wireless `Homelab` (`ap-bridge`, `homelab-security`), bridge ports unchanged | connectivity tests (I8) |

Export limits: RouterOS exports omit default values, users, passwords, SSH keys and runtime
state, so they cannot replace device output for those items, and they are not sufficient on
their own to recover credentials, users or SSH keys.

### 3.9 Recovery-ready baseline (2026-12-05) — superseded by §3.10

New exports and binary backups were collected by the owner after I9–I11:

| Device | Sanitized snapshot (tracked) | Local only (ignored) |
|---|---|---|
| `hex` | `network/hex/observed/hex-recovery-ready-7.24.7.rsc` | `hex-recovery-ready-7.24.7.rsc` (raw), `hex-recovery-ready-7.24.7.backup` |
| `hap` | `network/hap/observed/hap-recovery-ready-7.24.7.rsc` | `hap-recovery-ready-7.24.7.rsc` (raw), `hap-recovery-ready-7.24.7.backup` |

These snapshots were the observed baseline until the VLAN migration (now superseded by
§3.10). The backups were created with
AES-SHA256 encryption requested by the owner; encryption effectiveness and recoverability have
**not** been verified, and no restore has been tested (checksums: `recovery.md`).

Export comparison with the hardened baselines (§3.8, sanitized files). Every difference
matches I9 or I10; no unexpected differences were found.

| Device | Differences | Change |
|---|---|---|
| `hex` | export timestamp; new `/ip dhcp-server lease` entry for `192.168.88.254` (client identifier and MAC redacted) | I10 |
| `hap` | export timestamp; `ether1` added to `bridge` (comment `Uplink to hex`); `ether1` removed from the `WAN` list | I9 |

Everything else is identical, including the bootstrap isolation rule, disabled FastTrack
rules, services, SSH policy, NTP, IPv6 settings and wireless. I11 (SSH keys) is not visible in
text exports.

Connectivity from `infra_node` (owner-supplied results, 2026-12-05; the ICMP results to `hex`
and `hap` were confirmed through command output, the other results are owner-reported):

| Test | Result |
|---|---|
| SSH from the admin MacBook (Homelab) to `infra_node` | succeeded |
| HTTPS from `infra_node` to `archive.ubuntu.com` | HTTP 200 |
| ICMP `infra_node` → `hex` | 0% loss, mean RTT 0.337 ms |
| ICMP `infra_node` → `hap` | 0% loss, mean RTT 0.598 ms |
| ICMP `infra_node` → Xiaomi gateway `192.168.31.1` | blocked; the bootstrap isolation rule counted 3 dropped packets (252 bytes) |

This is a **limited** check that the bootstrap isolation rule still applies to `infra_node`;
it is not a comprehensive isolation validation (other protocols, IPv6 and other segments
were not tested).

### 3.10 VLAN-ready baseline (2026-12-05)

New exports and binary backups were collected by the owner after I12:

| Device | Sanitized snapshot (tracked) | Local only (ignored) |
|---|---|---|
| `hex` | `network/hex/observed/hex-vlan-ready-7.24.7.rsc` | `hex-vlan-ready-7.24.7.rsc` (raw), `hex-vlan-ready-7.24.7.backup` |
| `hap` | `network/hap/observed/hap-vlan-ready-7.24.7.rsc` | `hap-vlan-ready-7.24.7.rsc` (raw), `hap-vlan-ready-7.24.7.backup` |

These snapshots are the **current observed baseline** (for `hap` superseded on 2026-12-06 by
`hap-zeon-ready-7.24.7`, §3.11; for `hex` superseded on 2026-12-06 by `hex-wan-ready-7.24.7`,
§3.12). The backups were created with
AES-SHA256 encryption requested by the owner; encryption has **not** been inspected and no
restore has been tested (checksums and sizes: `vlan-migration.md` §2 and `recovery.md`).

Structural comparison with the recovery-ready baselines (§3.9):

| Area | Change (verified in export) |
|---|---|
| Bridges | `vlan-filtering=yes`; frame types per port; PVIDs 50/70 (`hex`) and 60/99 (`hap`); bridge VLAN tables for 10–99 |
| Addressing | `192.168.88.0/24` addresses, DHCP server, pool, network, the `infra_node` lease and the `hap` bootstrap default route removed; VLAN gateways on `hex`; `10.69.60.2`/`10.69.99.2` on `hap`; `hap` default route via `10.69.99.1` |
| DHCP | seven servers on `hex` (not VLAN 60), one on `hap` (VLAN 60) |
| Firewall | bootstrap isolation rule replaced by the VLAN chains, default deny and the upstream block (`UPSTREAM-NETWORKS`); new address lists; the previously active defconf IPv4 and IPv6 filter rules are now disabled and replaced by explicit rules (IPv6: input allows ICMPv6 only, forward drops all) |
| Management | `available-from` on SSH and WinBox (previously unrestricted); MAC server and MAC-WinBox previously on `LAN`, now MAC server `none` and MAC-WinBox on `MGMT`; neighbor discovery `LAN` → `MGMT`; MAC Ping disabled |
| Wireless (`hap`) | SSID `Homelab` → `Lab`; `management-security` profile and `wlan-mgmt` virtual AP; `wlan1` fixed at 2437 MHz, its explicit `20/40mhz-XX` channel width no longer exported (default) |
| Unchanged | identity, NTP, time zone, update channel, SSH policy, disabled services, masquerade, `router.lan` static DNS entry on `hex` |

### 3.11 Zeon-ready baseline for `hap` and Failsafe recovery test (2026-12-06, M8c)

New export and binary backup of `hap` after the SSID rename (I14, AD-27):

| Device | Sanitized snapshot (tracked) | Local only (ignored, mode 600) |
|---|---|---|
| `hap` | `network/hap/observed/hap-zeon-ready-7.24.7.rsc` | `hap-zeon-ready-7.24.7.rsc` (raw), `hap-zeon-ready-7.24.7.backup` |

`hap-zeon-ready-7.24.7.rsc` is the **current observed baseline for `hap`**;
`hex-vlan-ready-7.24.7.rsc` remains current for `hex`. Compared with `hap-vlan-ready-7.24.7`
(§3.10) the sanitized export differs only in the timestamp and the SSIDs (`wlan1`, `wlan2` `Lab` →
`Zeon-Lab`; `wlan-mgmt` `Management` → `Zeon-Management`); verified locally. The Management
password change of I14 is not visible in exports. Backup encryption (AES-SHA256, requested)
has not been inspected; no restore has been tested (checksums: `recovery.md`).

The same day the owner tested OpenWrt Failsafe access to `xiaomi_02` through a temporary
`hap` Recovery Gateway (AD-32, `recovery.md` Procedure F). All temporary `hap` changes were
removed (the `ether5` changes by Safe Mode rollback, the SSID manually); the sanitized
post-test export differs from `hap-zeon-ready-7.24.7` only in its timestamp (the raw export is
kept locally only). No unexpected configuration changes were detected in the sanitized `hap`
export or in the post-Failsafe configuration and runtime checks of `xiaomi_02`; post-test
acceptance: `xiaomi-openwrt-migration.md` §26.

### 3.12 WAN-ready baseline for `hex` (2026-12-06)

New export and binary backup collected by the owner after I15:

| Device | Sanitized snapshot | Local only (ignored) |
|---|---|---|
| `hex` | `network/hex/observed/hex-wan-ready-7.24.7.rsc` | `hex-wan-ready-7.24.7.rsc` (raw), `hex-wan-ready-7.24.7.backup` |

`hex-wan-ready-7.24.7.rsc` is the **current observed baseline for `hex`**; `hap-zeon-ready`
remains current for `hap` (§3.11). The snapshot equals the sanitizer output of the raw export
(verified locally). Checksums: `recovery.md`. AES-SHA256 encryption was specified in the
owner-facing backup procedure; actual execution parameters and encryption were not
independently verified. Decryption and restore were not tested.

Comparison with `hex-vlan-ready-7.24.7.rsc` (§3.10, sanitized files, verified):

| Area | Change |
|---|---|
| Header | export timestamp |
| Scripts | `/system script` `wan-upstream-sync` (body: `network/hex/desired/wan-upstream-sync.rsc`) |
| DHCP client | `script="/system script run wan-upstream-sync"` on `client1` (`ether1`) |
| Address lists | `UPSTREAM-NETWORKS`: `192.168.254.0/24` (static, ZTE management) and `10.186.49.200/29` (comment `AUTO: WAN DHCP network (ether1)`, maintained by the script) |
| Unchanged | firewall rules, VLANs, NAT and everything else |

The WAN subnet in the snapshot is an observation of the DHCP-assigned value at export time, not
a desired-state setting.

**Drift since 2026-12-07 (I18, I19):** the running `hex` configuration differs from this
snapshot in `/ip dns servers` (`10.69.50.11`, AdGuard Home relay; the snapshot has no static
servers) and, since 2026-12-08, in the `VLAN-FORWARD` rule `Management: ZTE Web UI` (AD-40).
No new export or backup was taken at the time; this snapshot stays unchanged as historical
evidence. Resolved 2026-12-09 by the new baseline `hex-2026-12-09` (§3.13). A pre-change export (`hex-pre-wan-isolation-7.24.7`, local only) is
identical to `hex-vlan-ready` in sanitized form except the timestamp; no separate snapshot is
kept.

### 3.13 Baselines of 2026-12-09 (`hex`, `hap`)

New exports and binary backups collected by the owner on 2026-12-09 (RouterOS 7.24.7
long-term). Backup records: `recovery.md` "Recovery points".

| Device | Sanitized snapshot | Local only (outside the repository) |
|---|---|---|
| `hex` | `network/hex/observed/hex-2026-12-09.rsc` | `~/Downloads/hex/config-backups/2026-12-09/`: `hex-2026-12-09.backup`, `hex-2026-12-09.rsc` (raw), `SHA256SUMS` |
| `hap` | `network/hap/observed/hap-2026-12-09.rsc` | `~/Downloads/hap/config-backups/2026-12-09/`: `hap-2026-12-09.backup`, `hap-2026-12-09.rsc` (raw), `SHA256SUMS` |

These are the **current observed baselines** for `hex` and `hap`; `hex-wan-ready-7.24.7` and
`hap-zeon-ready-7.24.7` become previous baselines and stay unchanged. Both snapshots pass
`sanitize_rsc.py --check` (verified in the repository); the owner generated them with
`scripts/sanitize_rsc.py`.

Comparison with the previous baselines (sanitized files, verified):

| Device | Area | Change | Expected? |
|---|---|---|---|
| `hex` | Header | export timestamp | yes |
| `hex` | `/ip dns` | `servers=10.69.50.11` added (AdGuard Home relay) | yes, I18 |
| `hex` | `/ip firewall filter` | `Management: ZTE Web UI` accept rule, directly after `FORWARD: validate source network` and before `FORWARD: isolate upstream networks` | yes, I19 (position as required by AD-40) |
| `hex` | `/ip firewall address-list` | managed `UPSTREAM-NETWORKS` entry `AUTO: WAN DHCP network (ether1)` changed from `10.186.49.200/29` to `10.214.0.160/28`; still exactly one managed entry | yes — previously observed 2026-12-08 (see below) |
| `hex` | everything else | unchanged; no temporary Speedtest rules (no `TEMP`, `Speedtest` or `8080` entries) | yes |
| `hap` | Header | export timestamp | yes |
| `hap` | `/ip dhcp-server` | `dhcp60-lab` (pool `pool60-lab`, interface `vlan60-lab`, lease 1d) present and not disabled; identical content, listed later in the export than before | yes (restored Lab DHCP, I17); the changed position is an export-order effect of the disable/re-enable, not a configuration difference |
| `hap` | everything else | unchanged | yes |

**WAN subnet change — previously observed (owner, 2026-12-08).** The `hex` WAN DHCP subnet
changed between 2026-12-06 and 2026-12-08 (`/29` → `/28`). During the WAN diagnostics of
2026-12-08 RouterOS showed the managed entry `AUTO: WAN DHCP network (ether1)`,
`list=UPSTREAM-NETWORKS`, `address=10.214.0.160/28`, `creation-time=2026-12-08 03:12:50`, and
the ZTE dashboard reported the WAN IP `10.214.0.168`, inside that subnet. The static
`192.168.254.0/24` and `192.168.31.0/24` entries are unchanged and exactly one managed entry
exists. This is additional evidence consistent with `wan-upstream-sync` replacing the managed
entry after a real lease change (AD-33). The transition itself, the script execution
(`run-count`, log) and the removal of the old entry were **not directly observed**; it is
supporting evidence, not a completed controlled validation (open, `../TODO.md`). The value is
a DHCP observation, not a desired-state setting.

## 4. Architectural decisions

| ID | Decision | Status |
|---|---|---|
| AD-1 | `hex` and `hap` used as identifiers everywhere | approved |
| AD-2 | Lab runs behind Xiaomi with NAT during bootstrap | implemented (temporary). Historical: from the bootstrap until 2026-12-06 the network (from 2026-12-05 the VLAN network) ran behind the production Xiaomi router with double NAT, pending the ZTE cutover (roadmap step 8). Current status (since 2026-12-06, I15): the `xiaomi_01` routing and NAT layer was removed from the production WAN path; ZTE operating mode, operator-side NAT and public IPv4 availability are not verified |
| AD-3 | DHCP and DNS for the lab centralized on `hex`; `hap` is a bridged AP | superseded (2026-12-05, I12): `hex` provides DNS for all eight VLANs (the Lab DHCP advertises the `hex` resolver `10.69.60.1`) and DHCP for seven VLANs (10, 20, 30, 40, 50, 70, 99); `hap` provides DHCP exclusively for Lab VLAN 60 (AD-12) |
| AD-4 | IPv6 forwarding disabled until an IPv6 policy exists | implemented (both devices; IPv6 input allows ICMPv6 only, forward drops all) |
| AD-5 | Keep Xiaomi stock firmware until OpenWrt is justified | superseded by AD-10 (2026-12-03); stock firmware replaced by OpenWrt on `xiaomi_02` 2026-12-05 (I13); historical (until 2026-12-06): `xiaomi_01` remained on stock firmware until roadmap step 7. Status update 2026-12-06: stock firmware replaced by OpenWrt on `xiaomi_01` (I16; configuration pending) |
| AD-6 | Raw exports local only; sanitized snapshots in `observed/` | approved |
| AD-7 | `hex` as central router and firewall in the target design (`target-architecture.md` §3, §6) | implemented 2026-12-05 (I12) |
| AD-8 | Multi-site addressing `10.SITE.VLAN.HOST`; `wroclaw_01` = site ID 69, `10.69.0.0/16` (`/docs/addressing.md`) | implemented on `hex` and `hap` 2026-12-05 (I12) |
| AD-9 | Separate Compute VLAN 70 for the AI node | implemented as configuration 2026-12-05 (VLAN 70 on `hex` `ether5`); `compute_node` not provisioned; physically connected to `ether5` and powered off (owner, 2026-12-06); VLAN 70 configuration validated, runtime acceptance pending (`wan-migration.md` §10). 2026-12-07 (owner, observed on `hex`): powered on, 1 Gbps full duplex, DHCP lease `10.69.70.199` in VLAN 70; not configured, SSH not confirmed |
| AD-10 | OpenWrt on both Xiaomi AX3600 as managed Layer 2 APs with identical SSID-to-VLAN mapping (`target-architecture.md` §7) | **implemented**: `xiaomi_02` 2026-12-06 (I13, I14) and `xiaomi_01` 2026-12-07 (I17; AD-25, AD-27 to AD-31) |
| AD-11 | VLAN plan, internet access policy and directional firewall matrix (§3–§5) | approved; Lab internet policy amended by AD-20 (2026-12-04); **partly implemented** 2026-12-05 (I12): VLAN plan, internet policy and default-deny inter-VLAN forwarding implemented; of the P exceptions only Management → `infra_node` TCP 22 and ICMP |
| AD-12 | Autonomous Lab on `hap` with DHCP for VLAN 60 only, as an intentional exception to AD-3 (§8) | implemented 2026-12-05 (I12) |
| AD-13 | Management VLAN 99, WireGuard on `hex` as primary access, emergency Management SSID on `hap`, mandatory physical recovery mechanism (§9) | superseded in part by AD-18 and AD-19 (2026-12-04); VLAN 99 and the mandatory physical recovery mechanism remain approved |
| AD-14 | AdGuard Home on `infra_node` for Home and Guest with automatic DNS fail-open; other zones independent of AdGuard (§11) | approved; **superseded in part by AD-39** (2026-12-07): AdGuard Home is deployed behind the `hex` relay, so currently all zones using the `hex` resolver are filtered; the agreed future zone allocation differs (IoT and Lab filtered). The automatic fail-open mechanism is not implemented; how it applies to the direct design is open (U9) |
| AD-15 | Local DNS names `<hostname>.wroclaw-01.home.arpa` (§12) | approved |
| AD-16 | `hex` port allocation and inter-Xiaomi trunk (VLANs 10, 20, 30, 40, 99) (§6) | implemented on `hex` 2026-12-05 (I12). `ether2` was configured but disconnected on 2026-12-05 (historical). Current state (since 2026-12-06): `xiaomi_02` remains connected directly to `ether2` (1000 Mbps) as an **interim only** topology; `xiaomi_01` remains on stock firmware but is disconnected from the production Ethernet topology; the ZTE MC889 is connected directly to `ether1` (I15). The AD-16 target topology is unchanged (`xiaomi-openwrt-migration.md` §10, `wan-migration.md` §2). **Implemented 2026-12-07 (I17):** `xiaomi_01` WAN on `ether2`, `xiaomi_02` WAN on `xiaomi_01` `lan1` (inter-AP trunk 10, 20, 30, 40, 99), `hap` on `ether3` |
| AD-17 | Final server roles: `infra_node` (M715q) Infrastructure Node, 24/7, and local Recovery Workstation; `compute_node` (M710q) Compute Node, on-demand (§6, §9; 2026-12-04) | approved; `infra_node` services partly implemented 2026-12-07 (I18: Docker, AdGuard Home); `compute_node` not provisioned |
| AD-18 | Hidden Management Wi-Fi on VLAN 99 as the primary administrative access path: both Xiaomi APs (5 GHz) and `hap` (2.4 GHz); independent random 32-character password (never in Git); WPA2-AES baseline, WPA3 evaluated; WPS disabled; SSH key authentication mandatory (§7, §9; 2026-12-04) | approved; **superseded in part** by AD-23 (2026-12-05): the Management SSID is broadcast, not hidden. Password, WPA2-AES baseline, WPA3 evaluation, WPS disabled and mandatory SSH keys remain; implemented on `hap` (I12), `xiaomi_02` (I14; WPA2 CCMP, WPS off, SSH keys) and `xiaomi_01` (I17); WPA3 evaluation open |
| AD-19 | WireGuard deferred: removed from the initial scope (server, clients, tunnel addressing, firewall rules, key lifecycle, roadmap step); kept as a potential future solution for secure remote administration (§9; 2026-12-04) | deferred |
| AD-20 | Lab internet default-allow in connected mode (WAN egress only); no per-device or time-limited exceptions; standard DNS on `hex`; offline sandbox by physical disconnection (§4, §8; 2026-12-04) | implemented 2026-12-05 (I12, connected mode and physical-disconnection test). Lab DNS: currently relayed through `hex` to AdGuard Home; the agreed future design gives the Lab direct AdGuard DNS (AD-39, not implemented) — the "standard DNS on `hex`" part is superseded in part |
| AD-21 | KISS design principle: additions address demonstrated requirements; never weakens established isolation or security requirements (§1; 2026-12-04) | approved |
| AD-22 | Physical recovery via `infra_node` (local monitor and keyboard) on `hex` `ether4`, no dedicated recovery port, no VLAN-wide admin access; SSH, authorized MAC-based management, Safe Mode, Netinstall and backup restore (§9; 2026-12-04) | approved; **partly implemented** 2026-12-05 (I12): `ether4` access VLAN 50, `hex` recovery exception for `INFRA-NODE` (TCP 22 and 8291); recovery from VLAN misconfiguration, MAC-based recovery from `infra_node` and Netinstall not validated (U1) |
| AD-23 | Management SSID broadcast (visible) on all Management access points (`hap` now; both Xiaomi APs in the target). A hidden SSID is not a security boundary; security relies on WPA2-AES with an independent random 32-character password, VLAN isolation, firewall enforcement and SSH keys. Reason: hiding the SSID on `hap` caused loss of wireless connectivity and SSH, reverted by Safe Mode automatic rollback; owner accepted the visible SSID (§7, §9; 2026-12-05) | approved; implemented on `hap` (I12) and `xiaomi_02` (I14, SSID `Zeon-Management`, AD-27) |
| AD-24 | Static server addresses: `infra_node` `10.69.50.11/24` (gateway and DNS `10.69.50.1`) and `compute_node` `10.69.70.11/24` (§10; 2026-12-05) | approved; `infra_node` implemented (I12); `compute_node` not provisioned |
| AD-25 | Xiaomi AX3600 radio allocation: `radio0` dedicated IoT (2.4 GHz, Wi-Fi 4, 1x1, HT20; IoT SSID only), `radio1` primary (5 GHz, Wi-Fi 6, 4x4, HE80; Work, Home, Guest, Management), `radio2` Guest (2.4 GHz, Wi-Fi 6, 2x2, HE20; Guest only); six SSID instances for five logical SSIDs. IoT: WPA2-PSK AES/CCMP, no WPA3, no 802.11r, 20 MHz. Refines §7 and AD-10 (`xiaomi-openwrt-migration.md` §11; 2026-12-05) | **implemented on `xiaomi_02`** 2026-12-06 (I14) and `xiaomi_01` 2026-12-07 (I17): channels 1 / 36 / 11, country PL on both (co-channel, AD-36); `radio0` coverage, stability and coexistence with `radio2`, the `phy0` regulatory display discrepancy, roaming, channel optimization and cross-AP Guest isolation open |
| AD-26 | Xiaomi firmware migration tooling: XMiR-Patcher run in an unprivileged Docker container (`linux/arm64`, `python:3.12-slim-bookworm`, bind-mounted working directory) as the preferred reproducible approach; no native macOS Python and no changes to global Python installations; tooling stays outside the repository (`xiaomi-openwrt-migration.md` §4; 2026-12-05) | approved; used for `xiaomi_02` (I13) and `xiaomi_01` (I16, 2026-12-06) |
| AD-27 | Wi-Fi naming convention: all operational SSIDs use the `Zeon-` prefix — `Zeon-Work`, `Zeon-Home`, `Zeon-IoT`, `Zeon-Guest`, `Zeon-Management`, `Zeon-Lab`; all visible (AD-23). Supersedes the earlier SSID names (`Lab`, `Management`; bootstrap `Homelab`); zone names in `target-architecture.md` §7 are generic (`xiaomi-openwrt-migration.md` §17; 2026-12-06) | approved; implemented on `xiaomi_02` and `hap` (I14) and `xiaomi_01` (I17) |
| AD-28 | Xiaomi Layer 2 AP data plane: no IP routing, NAT, DHCP, DNS or IPv6 RA on the access points; IPv4/IPv6 forwarding persistently disabled (`/etc/sysctl.d/99-l2-ap.conf`); VLAN-aware bridge with a tagged-only uplink trunk (10, 20, 30, 40, 99), no PVID, no native or untagged VLAN, no VLAN 1; only **unused** physical LAN ports are administratively down and outside any bridge — LAN ports needed for a tagged trunk, such as the inter-AP LAN trunk on `xiaomi_01` required by AD-16, are not covered by this rule (`xiaomi-openwrt-migration.md` §15, §16, §20; 2026-12-06) | approved; implemented on `xiaomi_02` (I14) and `xiaomi_01` (I17; `lan1` tagged inter-AP trunk, `lan2`/`lan3` disabled); untagged-ingress negative test and physical port test open |
| AD-29 | Xiaomi management plane: SSH only, public-key authentication only (password and root-password login off), Dropbear bound to the Management interface (`DirectInterface`); HTTP/HTTPS (`uhttpd`) disabled; local fw4 policy input and forward reject, Management zone allowing only TCP 22 and IPv4 ICMP echo-request (`xiaomi-openwrt-migration.md` §19; 2026-12-06) | approved; implemented on `xiaomi_02` (I14) and `xiaomi_01` (I17; both Dropbear instances must use `DirectInterface` — mixing `Interface` and `DirectInterface` failed with "Address in use", I17); root password rotation on `xiaomi_02` not confirmed |
| AD-30 | Guest isolation on each Xiaomi AP: client isolation within each Guest BSS (`isolate`) plus Linux bridge port isolation between the Guest radio interfaces (`bridge_isolate`); no custom workaround scripts. Cross-AP isolation remains U8 (`xiaomi-openwrt-migration.md` §18; 2026-12-06) | approved; implemented on `xiaomi_02` (I14) and `xiaomi_01` (I17; both Guest bridge ports `isolated=1` verified); validation limited (cross-radio test on `xiaomi_02` only); initial `isolated=0` root cause on `xiaomi_02` undetermined; cross-AP isolation deferred (U8) |
| AD-31 | OpenWrt configuration backup policy: sysupgrade archives and package inventories are sensitive (PSKs, password hashes, host and TLS private keys), stored locally only with mode 600, never in Git; SHA-256 recorded and source/destination hashes compared; `/etc/sysupgrade.conf` lists custom files such as `/etc/sysctl.d/99-l2-ap.conf`; restoration requires explicit service-state and package steps (`xiaomi-openwrt-migration.md` §23; 2026-12-06) | approved; implemented for `xiaomi_02` (I14) and `xiaomi_01` (I17; S0–S3 sets and the final archive, `xiaomi-openwrt-migration.md` §28.8); restore not tested |
| AD-32 | Temporary `hap`-based Recovery Gateway for `xiaomi_02` OpenWrt Failsafe: `hap` acts as an SSH jump host, not a router (no NAT, routing or firewall exception; forwarding stays disabled). Only for the duration of a recovery: `wlan-mgmt` temporarily renamed `Zeon-Recovery` outside Safe Mode, then — in Safe Mode — `hap` `ether5` removed from the bridge and VLAN 60 with the temporary address `192.168.1.100/24`, cabled to `xiaomi_02` LAN1, with the `xiaomi_02` WAN disconnected from `hex` `ether2`. No permanent recovery VLAN, SSID, port or routing exception; the cable is removed and all settings restored after use (`recovery.md` Procedure F; 2026-12-06) | approved; **tested** 2026-12-06 (Failsafe access); configuration repair and restore not tested |
| AD-33 | Upstream isolation targets for VLAN → WAN traffic: the existing drop rule (`VLAN-FORWARD`, `dst-address-list=UPSTREAM-NETWORKS`, VLAN-LAN → WAN) stays unchanged; `UPSTREAM-NETWORKS` holds static entries for known upstream management networks (ZTE `192.168.254.0/24`, conservative scope; legacy Xiaomi `192.168.31.0/24`, retained temporarily for rollback compatibility) and the DHCP-assigned connected WAN subnet, maintained event-driven by the `hex` system script `wan-upstream-sync` (DHCP client script on `ether1`; only entries with the ownership comment `AUTO: WAN DHCP network (ether1)` are managed; adds before removing; retains the last known subnet when DHCP is not bound; no scheduler). The mobile operator's network is not hardcoded (`wan-migration.md` §8) | implemented 2026-12-06 (I15); nine acceptance checks passed; a real WAN subnet change, error branches and DHCP-transition races not tested. Since 2026-12-08 one narrow exception precedes the drop rule: Management → ZTE Web UI (AD-40) |
| AD-34 | OpenWrt AP provisioning tool (`scripts/openwrt_ap`, `docs/openwrt-ap-provisioning.md`): Python standard library only; reviewed TOML desired state (site profile plus per-device final state); staged provisioning S0–S5 with lifecycle overlays; manual, owner-run, one device at a time; no unattended, CI or GitOps deployment; credentials entered interactively and never stored in Git, in persistent controller state, in logs or in review artifacts (they necessarily exist in the device's protected wireless configuration and in sensitive configuration backups under AD-31) (M8d review rounds 1–2, 2026-12-06) | approved 2026-12-06 (I1 final review); **I1 and I2 implemented**; I2 used live 2026-12-07 (bootstrap, observation, S0 approval `d6f19f2` and binding, structural validation S0–S3, backups). I3–I6 **superseded by manual deployment** (AD-38), not implemented |
| AD-35 | `xiaomi_01` port roles: `wan` tagged uplink trunk to `hex` `ether2` and `lan1` tagged inter-AP trunk to `xiaomi_02` (AD-16); `lan2` and `lan3` unused and disabled in the final state. Recovery path during provisioning: in S1 the original factory LAN (all LAN ports, `192.168.1.1/24`) is preserved unchanged as the temporary recovery path; in S2 and S3 `lan2` becomes the exclusive recovery port (`192.168.1.1/24`, key-only SSH); S4 and S5 require the recovery LAN, zone and listener to be removed and `lan2` disabled (M8d D2, 2026-12-06) | approved 2026-12-06 (I1 final review); **implemented** 2026-12-07 (I17): `wan` and `lan1` trunks, `lan2`/`lan3` disabled; the S2/S3 recovery path on `lan2` was used and removed in S4 |
| AD-36 | `xiaomi_01` radio baseline: the `xiaomi_02` values — 2.4 GHz IoT channel 1 HT20, 5 GHz channel 36 HE80, 2.4 GHz Guest channel 11 HE20, country PL — co-channel with `xiaomi_02`, deliberately unoptimized; no DFS, HE160, WPA3 or 802.11r; RF measurement and channel planning are future work (M8d D4, 2026-12-06) | approved 2026-12-06 (I1 final review); **implemented** 2026-12-07 (I17): channels 1 / 36 / 11, HT20 / HE80 / HE20, PL; radios activated in S5; channel optimization deferred |
| AD-37 | `xiaomi_01` Failsafe recovery path: extends the AD-32 pattern to `xiaomi_01` without changing AD-32; a practical, read-only Failsafe access test (no `firstboot`, `mount_root`, restore or writes) is mandatory while `xiaomi_01` is isolated and before the AD-16 cutover; Failsafe uses a separate temporary host identity (M8d D7, O2, R17; 2026-12-06) | approved 2026-12-06 (I1 final review); **intentionally skipped** on `xiaomi_01` before the cutover (owner decision; Failsafe was tested on `xiaomi_02`, AD-32); practical Failsafe test **deferred**, non-blocking |
| AD-38 | Manual deployment supersedes the automated I3–I6 plan of the provisioning tool: the owner applies the reviewed stage configuration by hand with per-stage backups, structural validation where the tool supports it, and a temporary detached rollback safeguard for disruptive network changes; no persistent transaction engine, watchdog or automated marker writing is built. The I1/I2 tooling (model, previews, S0 approval and binding, observation, comparisons, backups) is kept. A transaction engine or management-endpoint support is added only if a concrete future need justifies it (KISS, AD-21) (`xiaomi-openwrt-migration.md` §28; 2026-12-07) | approved and applied 2026-12-07 (I17) |
| AD-39 | DNS architecture (owner, 2026-12-07). **Current (relay):** clients keep their gateway DNS address; the `hex` resolver forwards to AdGuard Home on `infra_node` (`10.69.50.11:53`), which allows queries only from `10.69.50.1` and uses Cloudflare DoH by IP; no DHCP, VLAN or firewall change. The ZTE dynamic DNS server (`192.168.254.1`) is intentionally retained on `hex` as a potential availability fallback (not tested; filtering can be bypassed when it is used); this does **not** establish a verified automatic fail-open mechanism, and the AD-14 availability requirements remain unverified and unresolved (U9). `infra_node` itself resolves through `hex`, which forwards to AdGuard Home on the same node; the IP-addressed DoH upstreams avoid only the upstream-hostname bootstrap dependency. This is not strict or guaranteed DNS enforcement; there is no per-client attribution; every zone using the `hex` resolver — including Work, Infrastructure, Management and `infra_node` itself — is currently filtered. Rollback: `/ip dns set servers=""`, `/ip dns cache flush`. **Future (direct DNS, agreed, temporary relay until then):** Work 10 — existing MikroTik DNS, no AdGuard (corporate VPN and corporate DNS); Home 20, IoT 30, Guest 40, Lab 60 — direct AdGuard DNS; Infrastructure 50, Compute 70, Management 99 — independent MikroTik DNS (operational recovery). Supersedes in part AD-14 / `target-architecture.md` §11 (zone allocation) and the Lab DNS part of AD-20 | **relay implemented** 2026-12-07 (I18); **direct DNS agreed, not implemented**; fail-open for the direct design open (U9) |
| AD-40 | Permanent Management-only access to the ZTE Web UI (owner, 2026-12-08): one `VLAN-FORWARD` accept rule, `Management: ZTE Web UI` — TCP 80/443 from `10.69.99.0/24` on `vlan99-management` to `192.168.254.1` via `out-interface-list=WAN`; positioned after `FORWARD: validate source network` and before `FORWARD: isolate upstream networks`. A narrow exception to AD-33: ICMP, the rest of `192.168.254.0/24` and all other VLANs stay isolated from the ZTE (`wan-migration.md` §13) | implemented 2026-12-08 (I19); Management HTTP access and Home HTTP denial tested; HTTPS, ICMP and other VLANs not retested |
| AD-41 | `xiaomi_02` wired Home access (owner, 2026-12-08): `lan1` and `lan2` are untagged access ports in Home VLAN 20 (PVID, egress untagged) for wired household devices; `wan` stays the tagged trunk 10, 20, 30, 40, 99; `lan3` stays unused. Device-specific: `xiaomi_01` keeps `wan` and `lan1` as trunks and `lan2`/`lan3` disabled (AD-35). Consistent with AD-28 (only unused ports disabled); anyone plugging into these ports joins the Home VLAN | implemented 2026-12-08 (I20); reboot persistence not tested |

Status summary (2026-12-09): AD-41 (`xiaomi_02` wired Home access ports) is new and implemented
(I20); new `hex` and `hap` baselines resolve the snapshot drift of I18 and I19 (§3.13).

Status summary (2026-12-08): AD-40 (Management-only ZTE Web UI exception) is new and
implemented (I19); AD-33 is unchanged apart from this exception.

Status summary (2026-12-07, Milestone 9): AD-39 is new; its relay architecture is
implemented (I18) and its direct DNS design is agreed but not implemented. AD-14 is
superseded in part by AD-39; AD-17 is partly implemented (`infra_node` services started).

Status summary (2026-12-07): the `xiaomi_01` deployment and AD-16 cutover (I17) implemented
AD-10, AD-16, AD-35 and AD-36 and extended AD-18, AD-25 and AD-27 to AD-31 to `xiaomi_01`;
AD-34 is implemented for I1/I2, with I3–I6 superseded by AD-38; AD-37 was intentionally
skipped and is deferred. The summary below is the status of 2026-12-06.

Status summary (2026-12-06): implemented — AD-7, AD-8, AD-12, AD-20 and, as configuration,
AD-9 and AD-16 (`ether2` used by `xiaomi_02` as an interim topology); partly implemented —
AD-10, AD-11, AD-18 (`hap`, `xiaomi_02`), AD-22 and AD-25 (`xiaomi_02`); implemented on
`xiaomi_02` and/or `hap`, `xiaomi_01` pending — AD-27 to AD-31; approved and not implemented —
AD-14, AD-15 and AD-17 (roles assigned, services pending); AD-26 approved and used; AD-21 is
an approved design principle; AD-13 is **superseded in part** by AD-18 and AD-19, and AD-18 in
part by AD-23; AD-19 (WireGuard) is **deferred**; AD-27 to AD-31 are new (2026-12-06); AD-32
(temporary Recovery Gateway procedure) is approved and tested (M8c, 2026-12-06); AD-33
(upstream isolation targets) is new and implemented (I15, 2026-12-06), with untested subnet-change
behavior; AD-2 (temporary double NAT behind Xiaomi) no longer describes the WAN path — the
`xiaomi_01` NAT layer is removed, while ZTE and operator-side NAT are not verified. AD-34 to
AD-37 (M8d) are approved (I1 final review, 2026-12-06); of these only the AD-34 offline
foundation (I1) is implemented and reviewed, with no device capability; AD-35 to AD-37 are not implemented on the
device and their practical validation is pending.
Section references point to `target-architecture.md`.

## 5. Open questions

Status after the target architecture approval (2026-12-03), updated 2026-12-05. Remaining implementation details
are listed individually in `target-architecture.md` §15 (U1–U15).

1. Addressing scheme, network site ID, Home VLAN subnet — **resolved** (AD-8; Home
   `10.69.20.0/24`).
2. Compute VLAN for `compute_node` — **resolved** (AD-9, VLAN 70).
3. Physical port allocation on `hex` without a switch — **resolved** (AD-16).
4. Management access path and an independent recovery path — **partly resolved**. Current
   approved architecture: Management Wi-Fi on VLAN 99 as the primary management path
   (AD-18; visible SSID since AD-23, implemented on `hap`); physical recovery via `infra_node`
   on `ether4` (AD-17, AD-22; `hex` recovery exception implemented, I12); practical validation
   of recovery from VLAN misconfiguration, MAC-based recovery and Netinstall open (U1).
   History: the original design (AD-13, WireGuard on `hex` plus an emergency SSID on `hap`) is superseded in part;
   WireGuard is deferred (AD-19).
5. Can Xiaomi stock firmware map SSIDs to VLANs? — **superseded**: OpenWrt is required
   (AD-10); both Xiaomi devices configured as OpenWrt Layer 2 APs with six virtual APs (I14,
   I17; AD-25, AD-27); roaming still to be evaluated (U7).
6. DNS redundancy without silently bypassing filtering — **resolved as policy** (AD-14,
   fail-open); RouterOS implementation open (U9). Update 2026-12-07: AdGuard Home runs behind
   the `hex` relay (AD-39); the retained ZTE dynamic DNS server is an untested potential
   fallback that can bypass filtering. Fail-open for the agreed direct design is open (U9).
7. Firewall access matrix — **resolved as policy** (AD-11); default deny implemented (I12);
   exact rules for the remaining P exceptions open (U4).
8. IPv6 policy before enabling forwarding — open (U13); interim IPv6 firewall implemented on
   both devices (I12, `vlan-migration.md` §7).
9. Roaming (802.11k/v/r) requirements for production Wi-Fi — roaming without subnet change
   required; 802.11k/v/r to be evaluated during implementation (U7). Not implemented or
   validated as of 2026-12-07 (802.11r disabled on `xiaomi_01`); the Management SSID is
   broadcast by `hap`, `xiaomi_01` and `xiaomi_02`.
