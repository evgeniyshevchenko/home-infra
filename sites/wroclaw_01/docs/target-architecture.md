# wroclaw_01 — Target network architecture

> **Status: approved by the owner (2026-12-03), not implemented.** This document is the single
> authoritative definition of the target network for `wroclaw_01`. Nothing in it is deployed.
> The current deployed state is the bootstrap network in `architecture.md` §1, hardened by
> I1–I8 (§3.6) with the observed baseline in §3.8.
>
> Every implementation step is a live change that needs explicit owner approval and follows
> the `/README.md` workflow (preconditions, validation, rollback, recovery). This document
> contains no deployable RouterOS or OpenWrt configuration. Values marked **proposed** are not
> final; open items are listed in §15.

## 1. Scope

- Defines addressing, security zones, internet and firewall policy, physical topology,
  wireless, the autonomous Lab, the management plane, DHCP, DNS, naming, corporate VPN
  requirements and the migration roadmap.
- Generic, site-independent rules live in `/docs/addressing.md` (addressing and naming
  convention) and `/docs/security.md` (firewall and DNS principles); this document applies
  them to `wroclaw_01`.
- Architectural decision records: `architecture.md` §4 (AD-7 to AD-16).

## 2. Addressing

Convention `10.SITE.VLAN.HOST` with the standard host allocation, both defined in
`/docs/addressing.md`.

| Parameter | Value |
|---|---|
| Site identifier | `wroclaw_01` |
| Network site ID | `69` |
| Site network | `10.69.0.0/16` |
| VLAN subnet size | `/24` |
| Default gateway | `.1` of each VLAN subnet, on `hex` |

No explicit overlap with the currently observed corporate VPN or Docker routes has been
identified. This is **not** a guarantee of compatibility: corporate VPN compatibility must be
verified during migration (§13). Corporate network details are not recorded here.

## 3. VLANs and security zones

| VLAN ID | Zone | Subnet | Gateway |
|---|---|---|---|
| 10 | Work | `10.69.10.0/24` | `10.69.10.1` |
| 20 | Home | `10.69.20.0/24` | `10.69.20.1` |
| 30 | IoT | `10.69.30.0/24` | `10.69.30.1` |
| 40 | Guest | `10.69.40.0/24` | `10.69.40.1` |
| 50 | Infrastructure | `10.69.50.0/24` | `10.69.50.1` |
| 60 | Lab | `10.69.60.0/24` | `10.69.60.1` |
| 70 | Compute | `10.69.70.0/24` | `10.69.70.1` |
| 99 | Management | `10.69.99.0/24` | `10.69.99.1` |

- `hex` is responsible for inter-VLAN routing, firewall enforcement, WAN connectivity and NAT.
- All inter-VLAN routing passes through `hex`.
- IPv6 routing stays disabled until a dedicated IPv6 architecture and security policy exist.

## 4. Internet access policy

| Zone | Internet policy |
|---|---|
| Work | Allowed; preserve corporate VPN compatibility |
| Home | Allowed |
| IoT | Restricted to explicitly required connectivity |
| Guest | Allowed, with client isolation |
| Infrastructure | Restricted to required external services and updates |
| Lab | Denied by default; temporary exceptions only |
| Compute | Restricted to required model downloads, updates, APIs and other explicitly approved services |
| Management | Restricted to required infrastructure services, updates and time synchronization |

DNS filtering and internet access authorization are separate concerns. An unfiltered DNS
policy never implies unrestricted internet access.

## 5. Firewall policy matrix

Directional policy for **new** connections between zones (rows: source, columns: destination).

- **D** — deny new connections by default.
- **P** — permit only explicitly approved services when required. A P entry is a potential
  service-specific exception, **not** an enabled subnet-wide rule.
- **—** — same VLAN; Layer 2 communication is governed separately.

| Source / Destination | Work | Home | IoT | Guest | Infra | Lab | Compute | Mgmt |
|---|---|---|---|---|---|---|---|---|
| Work | — | D | D | D | P | D | D | D |
| Home | D | — | P | D | P | D | P | D |
| IoT | D | D | — | D | P | D | D | D |
| Guest | D | D | D | — | P | D | D | D |
| Infra | D | D | P | D | — | P | P | P |
| Lab | D | D | D | D | P | — | D | D |
| Compute | D | D | D | D | P | D | — | D |
| Mgmt | P | P | P | D | P | P | P | — |

Permitted service categories (examples; each needs its own approved exception):

| Flow | Service categories |
|---|---|
| Work → Infrastructure | Explicitly required services only, subject to corporate policy; no AdGuard dependency |
| Home → IoT | Approved device control and integrations |
| Home → Infrastructure | Approved home services and DNS |
| Home → Compute | Approved local AI services |
| IoT → Infrastructure | Explicitly approved MQTT, telemetry, Home Assistant integrations and other required services |
| Guest → Infrastructure | Filtered DNS only |
| Infrastructure → IoT, Lab, Compute, Management | Explicitly approved monitoring and integration traffic |
| Lab → Infrastructure | Explicitly approved local test services only |
| Compute → Infrastructure | Monitoring, logging and required internal services |
| Management → approved zones | Administrative access and diagnostics, subject to device ownership and corporate security policies |
| Management → Infrastructure | Explicitly approved logging and management-related services |

Site-specific requirements (generic requirements: `/docs/security.md`, firewall design):

- Default-deny inter-VLAN forwarding; established and related return traffic accepted;
  invalid connections dropped; unsolicited inbound WAN connections denied; UPnP disabled.
- Router-local services are restricted independently with the input firewall. SSH, WinBox,
  MAC management and neighbor discovery are restricted to approved management paths (§9).
- Guest client isolation across **both** access points, not only within one radio interface.
- Additional Lab client isolation where compatible with testing requirements.
- Selective, rate-limited firewall logging.
- Lab internet access only through time-limited, device-specific exceptions.
- Firewall policies are never weakened automatically when infrastructure services fail.
- Traffic between devices in the same VLAN does not normally pass through the inter-VLAN
  firewall on `hex`; it is bridged at Layer 2 by the access point or port it shares.

## 6. Physical topology

```mermaid
flowchart TD
    internet((Internet / 5G)) --- zte[ZTE MC889<br/>bridge mode]
    zte --- |ether1 WAN| hex[hex<br/>router, firewall, NAT,<br/>inter-VLAN routing]
    hex --- |"ether2 trunk<br/>10, 20, 30, 40, 99"| x1[xiaomi_01<br/>OpenWrt L2 AP]
    x1 --- |"gigabit inter-floor link<br/>trunk 10, 20, 30, 40, 99"| x2[xiaomi_02<br/>OpenWrt L2 AP]
    hex --- |"ether3 trunk 60, 99<br/>(100 Mbps)"| hap[hap<br/>Lab AP]
    hex --- |"ether4 access 50"| infra[infra_node<br/>Lenovo M715q]
    hex --- |"ether5 access 70"| compute[compute_node<br/>Lenovo M710q]
```

| Device | Target role |
|---|---|
| ZTE MC889 (`zte_mc889`) | WAN connectivity, bridge mode |
| MikroTik hEX E50UG (`hex`) | Central router and firewall |
| Xiaomi AX3600 (`xiaomi_01`, `xiaomi_02`) | Managed Layer 2 wireless access points |
| MikroTik hAP ac lite TC (`hap`) | Dedicated laboratory access point |
| Lenovo M715q (`infra_node`) | Infrastructure Node |
| Lenovo M710q (`compute_node`) | Compute Node |

| `hex` port | Connected device | Configuration |
|---|---|---|
| `ether1` | ZTE MC889 | WAN |
| `ether2` | `xiaomi_01` | Tagged VLAN trunk: 10, 20, 30, 40, 99 |
| `ether3` | `hap` | Tagged VLAN trunk: 60, 99 |
| `ether4` | Lenovo M715q (`infra_node`) | Access VLAN 50 |
| `ether5` | Lenovo M710q (`compute_node`) | Access VLAN 70 |

- `xiaomi_02` connects to `xiaomi_01` through the existing gigabit Ethernet cable between
  floors. This inter-access-point link carries a tagged trunk with VLANs **10, 20, 30, 40
  and 99**. The exact OpenWrt bridge, tagging and port configuration is an implementation
  detail.
- `hap` is not in the forwarding path of production Home or Work traffic: its Ethernet ports
  are limited to 100 Mbps.
- Both Xiaomi devices and their wired backhaul keep gigabit connectivity.
- No additional managed switch is required for the initial implementation; one may be added
  later when justified.

## 7. Wireless architecture

OpenWrt is required on both Xiaomi AX3600 devices. It is **not installed**, and the required
device-specific functionality has **not** been verified.

Both Xiaomi devices broadcast the same SSIDs with identical VLAN mappings and compatible
security settings:

| SSID | VLAN | 2.4 GHz | 5 GHz |
|---|---|---|---|
| Work | 10 | No | Yes |
| Home | 20 | No | Yes |
| IoT | 30 | Yes | No |
| Guest | 40 | Yes | Yes |

Four logical SSIDs, five virtual access points per Xiaomi device. The Xiaomi devices do not
broadcast Lab or Management SSIDs.

Requirements:

- Independent credentials for each security zone (held by the owner, never in the repository).
- Identical SSID-to-VLAN mapping on both Xiaomi devices; wired gigabit backhaul.
- Appropriate radio channel planning.
- Roaming between floors without changing IP subnet.
- Evaluate 802.11k/v/r support and compatibility during implementation.
- Validate 5 GHz coverage throughout the house.
- Validate the supported virtual interface combinations on the installed OpenWrt release.
- Verify guest isolation across radios and access points.

`hap` provides the Lab SSID on 2.4 GHz and 5 GHz and a separate, protected emergency
Management SSID. The exact radio configuration of the Management SSID is an implementation
detail (§15).

## 8. Autonomous Lab

The Lab supports two operating modes without client reconfiguration.

**Connected mode**

- `hap` is connected to `hex` through its VLAN trunk (60, 99); Lab devices use VLAN 60.
- `hex` enforces inter-VLAN and internet access policies; Lab internet access is denied by
  default.
- Temporary, explicitly authorized access may be enabled for individual devices.

**Offline sandbox mode**

- The owner physically disconnects the Ethernet uplink of `hap`.
- Lab Wi-Fi stays operational, clients keep obtaining addresses automatically, and local
  communication remains available.
- Devices cannot reach `hex`, other VLANs or the internet through the disconnected uplink.
- Use cases: Bitaxe devices, ESP32 projects, firmware tests, local Stratum servers.

The isolation guarantee assumes that connected test devices do not provide alternate network
connectivity, bridging, tethering or internet sharing.

**Lab DHCP on `hap`** (VLAN 60 only):

| Parameter | Value |
|---|---|
| Subnet | `10.69.60.0/24` |
| Gateway | `10.69.60.1` (`hex`) |
| DHCP server IP | `10.69.60.2` (`hap`) |
| Dynamic pool | `10.69.60.100`–`10.69.60.199` |
| `hap` management IP | `10.69.99.2` (VLAN 99) |

- No competing DHCP server for VLAN 60 on `hex`.
- No NAT on `hap`; IPv4 and IPv6 forwarding stay disabled on `hap`.
- DHCP is bound exclusively to the Lab network.
- DHCP reservations for test services that need stable addresses.
- Lab devices can communicate locally when the gateway and central DNS are unavailable.

**Why DHCP returns on `hap`.** During bootstrap hardening (I8, `architecture.md` §3.6) the
defconf DHCP server, pool and network were removed from `hap`: on the flat bootstrap network
they were unused objects on a pure Layer 2 access point, and DHCP is centralized on `hex`
(AD-3). In the target, a dedicated DHCP server for VLAN 60 is an **intentional architectural
exception** (AD-12): it is the selected solution for automatic client addressing without
client reconfiguration in both connected and offline sandbox mode. It is scoped to VLAN 60 and must **not** be re-enabled on the current flat
bootstrap network.

**Lab security requirements**

- Lab and Management stay isolated from each other on `hap`, also when its Ethernet uplink
  is physically disconnected.
- Management services on `hap` are not accessible from the Lab, even though `hap` holds an
  address in VLAN 60 (`10.69.60.2`) for DHCP.
- The autonomous DHCP server must not introduce routing or unintended access between security
  zones.
- External DNS resolution must not become an alternative communication channel for isolated
  Lab devices.
- AdGuard fail-open (§11) never weakens firewall or network isolation policies, including
  those of the Lab.

## 9. Management plane

- VLAN 99 is dedicated to network infrastructure management.
- Ordinary Home, Work, IoT, Guest and Lab clients cannot access management services.
- WireGuard on `hex` is the primary administrative access mechanism; the owner's personal
  MacBook establishes a management tunnel from Home.
- Administrative access requires cryptographic authentication and explicit firewall
  authorization.
- The WireGuard endpoint is not exposed to the public internet by default.
- The emergency Management SSID is broadcast only by `hap`.
- A physical wired recovery mechanism is also provided.

**Limit of the emergency SSID.** It reaches VLAN 99 only through the `hap` uplink. When that
uplink is physically disconnected (offline sandbox mode) or `hap` itself has failed, the
emergency SSID gives access to `hap` at most, not to `hex` or any other infrastructure. It is
therefore **not** an independent recovery path for `hex`; the physical wired recovery
mechanism is.

| Device | Management IP |
|---|---|
| `hex` | `10.69.99.1` |
| `hap` | `10.69.99.2` |
| `xiaomi_01` | `10.69.99.3` |
| `xiaomi_02` | `10.69.99.4` |

The physical wired recovery mechanism is a **mandatory prerequisite** before enabling
potentially lockout-inducing VLAN filtering or management restrictions (including H6 and H7,
`architecture.md` §3.5).

Operational constraint: the owner's MacBook has no Ethernet adapter. The design does not
assume a hardware purchase; the recovery mechanism must be defined with the existing
equipment (e.g. a Lenovo mini PC, see `recovery.md`) or a purchase must be justified
separately.

WireGuard addressing, key lifecycle, exact firewall rules and the physical recovery mechanism
are implementation details (§15).

## 10. DHCP

| Provider | Zones |
|---|---|
| `hex` | Work, Home, IoT, Guest, Infrastructure, Compute, Management |
| `hap` | Lab only (§8) |

The standard host allocation applies (`/docs/addressing.md`). Critical infrastructure keeps
deterministic static addressing.

| Node | Device | Primary IP | Status |
|---|---|---|---|
| Infrastructure Node | Lenovo M715q (`infra_node`) | `10.69.50.11` | **proposed**, not final |
| Compute Node | Lenovo M710q (`compute_node`) | `10.69.70.11` | **proposed**, not final |

## 11. DNS

AdGuard Home runs on the Infrastructure Node. It is a non-critical convenience service, not a
mandatory dependency for internet access.

| Zone | AdGuard filtering | DNS policy |
|---|---|---|
| Work | No | Standard DNS with corporate VPN compatibility |
| Home | Yes | Filtered DNS with automatic fail-open |
| IoT | No | Standard resolver on `hex` |
| Guest | Yes | Filtered DNS with automatic fail-open |
| Infrastructure | No | Standard resolver on `hex` |
| Lab | No | Local resolution only when required; no unrestricted external DNS |
| Compute | No | Standard resolver on `hex` |
| Management | No | Standard resolver on `hex` |

**Fail-open behavior**

- AdGuard healthy: Home and Guest DNS requests use AdGuard Home; other zones stay independent
  of AdGuard.
- AdGuard unavailable: Home and Guest resolution automatically falls back to an unfiltered
  resolver; internet access remains as the firewall policy allows; other zones are
  unaffected; inter-VLAN restrictions are unchanged; the Lab gains no internet or external
  DNS access.
- AdGuard recovered: filtered DNS is restored automatically.

**Design requirements**

- Clients need no DHCP renewal or manual reconfiguration during failover.
- No public secondary DNS server is advertised that could bypass filtering in normal
  operation.
- Health checks verify actual DNS resolution, not only ICMP reachability.
- Failover and recovery events are recorded.
- Hysteresis prevents repeated switching. Initial **proposed** values: check interval
  10 seconds; three consecutive failures to fail over, three consecutive successes to recover.
- A single global RouterOS DNS upstream configuration is insufficient for distinct filtered
  and unfiltered policies. Selective DNS forwarding or redirection must be evaluated,
  including TCP and UDP DNS, firewall and connection-tracking interactions, DNS caching,
  IPv6 and encrypted-DNS bypass, and preservation of corporate VPN behavior.
- The exact RouterOS implementation must be researched and validated separately; the
  failover mechanism is not implemented.

This design does not provide universal ad blocking or complete prevention of DNS bypass.

## 12. Local DNS naming

RFC 8375 `home.arpa` namespace; convention in `/docs/addressing.md`. Site label for
`wroclaw_01`: `wroclaw-01`.

| Hostname | IP |
|---|---|
| `hex.wroclaw-01.home.arpa` | `10.69.99.1` |
| `hap.wroclaw-01.home.arpa` | `10.69.99.2` |
| `infra.wroclaw-01.home.arpa` | `10.69.50.11` (proposed) |
| `compute.wroclaw-01.home.arpa` | `10.69.70.11` (proposed) |
| `adguard.wroclaw-01.home.arpa` | `10.69.50.11` (proposed) |
| `grafana.wroclaw-01.home.arpa` | `10.69.50.11` (proposed) |
| `mqtt.wroclaw-01.home.arpa` | `10.69.50.11` (proposed) |
| `ollama.wroclaw-01.home.arpa` | `10.69.70.11` (proposed) |

- Service names represent planned services, not deployed services.
- Critical infrastructure names stay resolvable independently of AdGuard where appropriate.
- DNS name resolution does not grant network access.

## 13. Corporate VPN compatibility

The Work zone preserves Palo Alto GlobalProtect operation:

- GlobalProtect uses Connect with SSL.
- No TLS interception.
- No interference with corporate DNS or VPN routing.
- The ZTE MC889 bridge-mode configuration is preserved during WAN migration.
- Corporate VPN connectivity is verified before and after the migration, during roaming and
  during normal internet use.

Earlier observations of modem instability with non-SSL VPN operation are historical
observations, not a confirmed root cause.

## 14. Implementation and migration roadmap

Step 1 is documentation only. Steps 2–11 are **live infrastructure changes**: each needs
explicit owner approval, a backup, acceptance criteria, rollback and a recovery path.

1. Document the approved architecture in Git (this document; documentation only, no device
   changes).
2. Configure VLANs, DHCP, routing and firewall on `hex`.
3. Configure the Lab VLAN, autonomous DHCP and the emergency Management Wi-Fi on `hap`.
4. Configure WireGuard administrative access.
5. Validate VLAN isolation, management access and recovery procedures.
6. Install OpenWrt on `xiaomi_02` first, keeping `xiaomi_01` as the existing production router.
7. Configure and validate multi-SSID, VLAN trunking, gigabit connectivity and wireless
   operation on `xiaomi_02`.
8. Install OpenWrt on `xiaomi_01` after successful validation of `xiaomi_02`.
9. Migrate the ZTE MC889 WAN connectivity directly to `hex`.
10. Validate internet connectivity, GlobalProtect, roaming, coverage, firewall behavior and
    network performance.
11. Deploy the Infrastructure Node and AdGuard Home with automatic DNS fail-open.

The sequence defines the roadmap; exact command ordering must account for dependencies and
lockout prevention (the physical recovery mechanism of §9 comes before VLAN filtering or
restrictive management rules).

Migration safety requirements:

- Preserve the existing production home network as long as possible.
- Keep the bootstrap network operational until its replacement has been validated.
- Back up each device before significant changes.
- Define rollback procedures and acceptance criteria for every migration stage.
- Establish and verify a recovery access path before enabling VLAN filtering or restrictive
  management rules.
- Collect sanitized configuration snapshots after successful implementation stages; raw
  exports and binary backups stay outside Git (`/docs/conventions.md`).
- Do not purchase additional hardware unless a concrete requirement is identified.

## 15. Unresolved implementation details

Each item is tracked individually in `../TODO.md` (Design) and must be resolved before the
roadmap step that depends on it.

| # | Item | Needed before step |
|---|---|---|
| U1 | Physical wired recovery mechanism (device, port, procedure) without a MacBook Ethernet adapter | 2 |
| U2 | WireGuard: tunnel addressing (VPN/transit reservation, `/docs/addressing.md` decision 5), key lifecycle, peer policy, firewall rules | 4 |
| U3 | Emergency Management SSID on `hap`: radio configuration, coexistence with the Lab SSID, security settings | 3 |
| U4 | Exact firewall rule sets for each P exception; logging policy; mechanism for time-limited Lab exceptions | 2 |
| U5 | Input filtering on `hap` so that its VLAN 60 address exposes DHCP only, and Lab/Management isolation on `hap` with and without uplink. Acceptance requires verifying that Lab clients cannot access management services on `hap` via IPv4, via IPv6 link-local connectivity, via MAC-based management protocols (MAC-Telnet, MAC-WinBox, neighbor discovery), or through unintended Layer 2 access to the Management VLAN | 3 |
| U6 | Lab DNS: what `hap` DHCP advertises, local name resolution in offline mode, prevention of external DNS as a side channel; Lab DHCP reservations | 3 |
| U7 | OpenWrt: release and hardware-variant support, virtual interface combinations, bridge/tagging/port configuration incl. the inter-AP trunk, 802.11k/v/r, channel plan, 5 GHz coverage, gigabit backhaul | 6 |
| U8 | Guest client isolation across radios and both access points (OpenWrt and/or `hex`) | 7 |
| U9 | DNS fail-open mechanism on RouterOS: selective forwarding or redirection, TCP/UDP, connection tracking, caching, IPv6 and encrypted-DNS bypass, event logging, final interval and thresholds | 11 |
| U10 | `hex` WAN addressing behind the ZTE MC889 in bridge mode; preservation of the modem configuration | 9 |
| U11 | DHCP reservation lists per zone; final primary IPs of `infra_node` and `compute_node` | 2, 11 |
| U12 | Address range reserved for Docker networks on servers (`/docs/addressing.md` decision 6) | 11 |
| U13 | IPv6 architecture and security policy (IPv6 routing stays disabled until then) | — |
| U14 | Acceptance criteria and rollback procedure for each roadmap stage | each step |
| U15 | Re-addressing of household devices and static reservations when Home moves from `192.168.31.0/24` to `10.69.20.0/24` | 9 |
