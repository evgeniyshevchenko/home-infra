# wroclaw_01 — Target network architecture

> **Status: approved by the owner (2026-12-03), partly implemented (2026-12-05).** This
> document is the single authoritative definition of the target network for `wroclaw_01`.
> Roadmap steps 2 and 3 are implemented on `hex`, `hap` and `infra_node`, step 4 is partly
> done (§14; change record I12). The current deployed state is `architecture.md` §1 with the
> observed baseline in §3.10; details and verification limits: `vlan-migration.md`. Everything
> not listed there as implemented is still target only.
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
- Architectural decision records: `architecture.md` §4 (AD-7 to AD-24).

**Design principle: KISS (Keep It Simple).** Additional services, scripts, automation and
security mechanisms are introduced only to address demonstrated requirements, not
speculatively, so that operational complexity stays proportionate (AD-21). KISS never
weakens the established network isolation or security requirements of this document.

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
| Lab | Allowed (default-allow) in connected mode; none in offline sandbox mode (§8) |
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
- Lab internet access (default-allow in connected mode, AD-20) is egress to the WAN only:
  it never permits access to other VLANs, upstream local networks or modem management.
- Firewall policies are never weakened automatically when infrastructure services fail.
- Upstream management (status 2026-12-08, AD-40): the only implemented exception to upstream
  isolation is Management → ZTE Web UI (`192.168.254.1`, TCP 80/443); it is a "Management →
  approved" administrative path. Modem management stays unreachable from every other zone,
  including the Lab.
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
| Lenovo M715q (`infra_node`) | Infrastructure Node, 24/7: infrastructure services, monitoring, centralized logging, AdGuard Home; local Recovery Workstation (§9) |
| Lenovo M710q (`compute_node`) | Compute Node, on-demand: local AI workloads, experimental services, compute-intensive tasks |

Server role assignments are final (owner, 2026-12-04); hardware details: `../inventory.yaml`.

Status (2026-12-07): this topology is **implemented** (I17, `architecture.md` §3.6): `xiaomi_01`
on `ether2`, `xiaomi_02` behind `xiaomi_01` `lan1`, `hap` on `ether3`; `ether4` and `ether5`
are the designated Infrastructure and Compute access ports (no Infrastructure services or
Compute workloads deployed).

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
  detail. Since 2026-12-08 `xiaomi_02` also provides two wired Home access ports (`lan1`,
  `lan2`, untagged VLAN 20; AD-41) for household devices; `xiaomi_01` has none.
- `hap` is not in the forwarding path of production Home or Work traffic: its Ethernet ports
  are limited to 100 Mbps.
- Both Xiaomi devices and their wired backhaul keep gigabit connectivity.
- No additional managed switch is required for the initial implementation; one may be added
  later when justified.

## 7. Wireless architecture

OpenWrt is required on both Xiaomi AX3600 devices. Status 2026-12-06: `xiaomi_02` runs
OpenWrt 25.12.6 as a configured Layer 2 access point with all six virtual access points
(owner-reported; `xiaomi-openwrt-migration.md` §15–§22). `xiaomi_01` runs OpenWrt 25.12.6
but is not yet configured as an access point (owner-reported; installation only,
`xiaomi-openwrt-migration.md` §27). Roaming, cross-AP Guest isolation and the `xiaomi_01` configuration have **not**
been verified.

Both Xiaomi devices broadcast the same SSIDs with identical VLAN mappings and compatible
security settings:

| SSID | VLAN | 2.4 GHz | 5 GHz |
|---|---|---|---|
| Work | 10 | No | Yes |
| Home | 20 | No | Yes |
| IoT | 30 | Yes | No |
| Guest | 40 | Yes | Yes |
| Management | 99 | No | Yes |

Five logical SSIDs and six virtual access points per Xiaomi device across three radios in
two bands (2.4 GHz: IoT on `radio0`, Guest on `radio2`; 5 GHz on `radio1`: Work, Home, Guest,
Management; AD-25). The Xiaomi devices do not broadcast the Lab SSID. The SSID column uses
generic zone names; the operational SSID names carry the `Zeon-` prefix (`Zeon-Work`,
`Zeon-Home`, `Zeon-IoT`, `Zeon-Guest`, `Zeon-Management`, and `Zeon-Lab` on `hap`; AD-27).

Radio allocation (AD-25, agreed 2026-12-05; implemented on `xiaomi_02` 2026-12-06 with
channels 1 / 36 / 11, country PL, and on `xiaomi_01` 2026-12-07, I17): `radio0` dedicated IoT
(2.4 GHz, HT20), `radio1` Work, Home, Guest and Management (5 GHz, HE80), `radio2` Guest
(2.4 GHz, HE20); IoT uses WPA2-PSK AES/CCMP without WPA3 or 802.11r. Details:
`xiaomi-openwrt-migration.md` §11.

Requirements:

- Independent credentials for each security zone (held by the owner, never in the repository).
- Identical SSID-to-VLAN mapping on both Xiaomi devices; wired gigabit backhaul.
- Appropriate radio channel planning.
- Roaming between floors without changing IP subnet.
- Evaluate 802.11k/v/r support and compatibility during implementation.
- Validate 5 GHz coverage throughout the house.
- Validate the supported virtual interface combinations (six virtual access points) on the
  installed OpenWrt release.
- Verify guest isolation across radios and access points.

`hap` broadcasts:

| SSID | VLAN | 2.4 GHz | 5 GHz |
|---|---|---|---|
| Lab | 60 | Yes | Yes |
| Management | 99 | Yes | No |

**Management SSID** (all three access points, AD-18 as amended by AD-23):

- SSID broadcast (visible, AD-23, 2026-12-05). Hiding it on `hap` caused loss of wireless
  connectivity and SSH (reverted by Safe Mode); the owner accepted the visible SSID.
- Independent, randomly generated 32-character Wi-Fi password, held by the owner; never
  stored in Git.
- WPA2-AES as the compatibility baseline; WPA3 support is evaluated during implementation
  (on `hap`, support in the legacy wireless package is not verified).
- WPS disabled.
- A hidden SSID would **not** be a security boundary: the name is still discoverable from
  client probes and association traffic. Security relies on encryption, strong credentials, VLAN
  isolation and firewall enforcement.

Exact radio and security settings per access point are implementation details (§15: U3 for
`hap`, U7 for the Xiaomi devices).

## 8. Autonomous Lab

The Lab supports two operating modes without client reconfiguration.

**Connected mode**

- `hap` is connected to `hex` through its VLAN trunk (60, 99); Lab devices use VLAN 60.
- `hex` enforces inter-VLAN and internet access policies. Lab internet access is
  **default-allow** (AD-20): egress to the WAN only, with the inter-VLAN matrix (§5),
  protection against unsolicited inbound WAN connections and isolation from upstream local
  networks and modem management unchanged.
- Lab clients use the standard DNS resolver on `hex`, without AdGuard filtering (§11).

**Offline sandbox mode**

- The owner physically disconnects the Ethernet uplink of `hap`.
- Lab Wi-Fi stays operational, clients keep obtaining addresses automatically, and local
  communication remains available.
- Devices cannot reach `hex`, other VLANs or the internet through the disconnected uplink;
  external DNS resolution and internet connectivity are unavailable.
- Use cases: Bitaxe devices, ESP32 projects, firmware tests, local Stratum servers.

**Bitaxe lifecycle (owner, 2026-12-07).** Lab and IoT are complementary stages, not
alternatives: the Lab (VLAN 60) is for firmware experiments, initial evaluation and testing
of potentially untrusted devices; after firmware verification a Bitaxe moves to IoT
(VLAN 30) as its permanent operational network, with narrowly scoped network permissions
(the IoT internet policy in §4: explicitly required connectivity only). The IoT permissions
are not defined or configured yet.

The isolation guarantee assumes that connected test devices do not provide alternate network
connectivity, bridging, tethering or internet sharing.

**Why default-allow internet in connected mode.** Bitaxe devices need continuous connectivity
to mining pools; the owner can physically disconnect the `hap` uplink whenever an isolated
offline sandbox is required; per-device, time-limited internet exceptions would add
operational complexity without a demonstrated need (KISS, AD-21). Accepted consequence: in
connected mode, Lab devices can open outbound internet connections. Not part of the
architecture: per-device temporary exceptions, expiring address lists, expiration timers and
the related connection-tracking cleanup.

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
client reconfiguration in both connected and offline sandbox mode. It is scoped to VLAN 60
and must **not** be re-enabled on the current flat bootstrap network.

**Lab security requirements**

- Lab and Management stay isolated from each other on `hap`, also when its Ethernet uplink
  is physically disconnected.
- Management services on `hap` are not accessible from the Lab, even though `hap` holds an
  address in VLAN 60 (`10.69.60.2`) for DHCP. From the Lab, `hap` accepts only DHCP and
  diagnostic ICMP (owner decision, 2026-12-05); administrative services are denied. The
  implemented rules match the incoming Lab interface, not the destination address
  (`vlan-migration.md` §6).
- The autonomous DHCP server must not introduce routing or unintended access between security
  zones.
- In offline sandbox mode, external DNS resolution must not become an alternative
  communication channel for isolated Lab devices (no DNS path exists through the
  disconnected uplink; see U6).
- AdGuard fail-open (§11) never weakens firewall or network isolation policies, including
  those of the Lab.

## 9. Management plane

- VLAN 99 (`10.69.99.0/24`) is dedicated to network infrastructure management.
- Ordinary Home, Work, IoT, Guest and Lab clients cannot access management services.
- **Primary administrative access:** the Management Wi-Fi on VLAN 99 (§7, AD-18, AD-23),
  broadcast by both Xiaomi access points (5 GHz) and `hap` (2.4 GHz). Management clients
  receive addresses from `hex` DHCP for Management (§10).
- SSH key-based authentication remains mandatory; management services stay restricted to
  authorized management paths by explicit firewall authorization.
- No remote administration from outside the site in the initial scope. WireGuard is
  **deferred** (AD-19) and kept as a potential future solution for secure remote
  administration; no WireGuard server, client, tunnel addressing, firewall rules or key
  lifecycle are part of the initial implementation.

| Device | Management IP |
|---|---|
| `hex` | `10.69.99.1` |
| `hap` | `10.69.99.2` |
| `xiaomi_01` | `10.69.99.3` |
| `xiaomi_02` | `10.69.99.4` |

**Limit of the Management SSIDs.** Each access point reaches VLAN 99 on `hex` only through
its own uplink and trunk (`hap` via `ether3`; `xiaomi_02` via `xiaomi_01`; `xiaomi_01` via
`ether2`).

- **Uplink disconnected, access point operational** (e.g. `hap` in offline sandbox mode): its
  Management SSID may still give local access to that access point, but not to `hex` or
  other infrastructure.
- **Access point failed:** its Management SSID cannot provide any management connectivity.
- **Failure on `hex`** (bridge, VLAN or firewall): can make all Management SSIDs unusable for
  reaching `hex`.

The Management SSIDs are therefore **not** an independent recovery path for `hex`.

**Physical recovery (U1, AD-22).** The approved Recovery Workstation is `infra_node`
(Lenovo M715q), operated locally with a directly connected monitor and keyboard:

- Normal Ethernet connection through `hex` `ether4` (access VLAN 50). No permanently
  dedicated recovery port, no change to the approved port allocation (§6), and no additional
  hardware purchase currently required. The owner's MacBook has no Ethernet adapter.
- Intended recovery mechanisms:
  - SSH when IP connectivity remains available;
  - MAC-based management where explicitly authorized;
  - RouterOS Safe Mode during potentially disruptive changes;
  - Netinstall and backup restoration as the last resort.
- Recovery access is granted to `infra_node` as an explicitly authorized source, **not** to
  the entire Infrastructure VLAN.
- The IP address of `infra_node` alone is **not** sufficient authentication for recovery
  access: a source address can be spoofed or reused by another host in VLAN 50. Recovery
  access additionally requires cryptographic authentication (SSH keys) or equivalent device
  credentials; the exact recovery authorization mechanism is an open implementation detail
  (U1).
- `ether4` is **not** inherently independent of bridge, VLAN or firewall configuration
  failures on `hex`: a misconfiguration there can cut this path as well, which is why Safe
  Mode, MAC-based access and Netinstall are part of the mechanism. `ether4` does not
  guarantee recovery from every configuration failure.
- Netinstall may require physically reconnecting the Recovery Workstation to the
  appropriate RouterBOOT boot port of the target device (which differs per model); this is a
  temporary recabling during recovery, not a change to the port allocation. The exact
  device-specific procedure is part of U1.
- Unresolved (U1): the exact recovery access policy and authorization mechanism, the recovery
  procedure and its practical validation. U1 stays open, and the mechanism is not in place,
  until it has been practically validated.

The physical recovery mechanism is a **mandatory prerequisite** before enabling potentially
lockout-inducing VLAN filtering or management restrictions (including H6 and H7,
`architecture.md` §3.5).

## 10. DHCP

| Provider | Zones |
|---|---|
| `hex` | Work, Home, IoT, Guest, Infrastructure, Compute, Management |
| `hap` | Lab only (§8) |

`hex` DHCP for Management also serves clients of the Management Wi-Fi (§9).

The standard host allocation applies (`/docs/addressing.md`). Critical infrastructure keeps
deterministic static addressing.

| Node | Device | Primary IP | Status |
|---|---|---|---|
| Infrastructure Node | Lenovo M715q (`infra_node`) | `10.69.50.11` | **approved** (AD-24); implemented 2026-12-05 |
| Compute Node | Lenovo M710q (`compute_node`) | `10.69.70.11` | **approved** (AD-24); not provisioned |

## 11. DNS

> **Status (2026-12-07, `architecture.md` AD-39, I18).** AdGuard Home is deployed on
> `infra_node` behind a **DNS relay**: clients keep their gateway DNS address, the `hex`
> resolver forwards to AdGuard Home (`10.69.50.11`), and AdGuard Home accepts queries only from
> `hex`. Every zone using the `hex` resolver is currently filtered, including Work; there is no
> per-client attribution; the retained ZTE dynamic DNS server is an untested potential
> fallback that can bypass filtering. The relay is intentionally temporary. The owner agreed a
> **future direct DNS design** (not implemented), which replaces the filtering allocation of
> the zone table below:
>
> | VLAN | Future DNS policy |
> |---|---|
> | Work — 10 | Existing MikroTik DNS, no AdGuard (corporate VPN and corporate DNS) |
> | Home — 20 | Direct AdGuard DNS |
> | IoT — 30 | Direct AdGuard DNS |
> | Guest — 40 | Direct AdGuard DNS |
> | Infrastructure — 50 | Independent MikroTik DNS |
> | Lab — 60 | Direct AdGuard DNS |
> | Compute — 70 | Independent MikroTik DNS |
> | Management — 99 | Independent MikroTik DNS |
>
> How the fail-open requirements below apply to the direct design is open (U9). The table and
> requirements below are the original approved design (2026-12-03), superseded in part.

AdGuard Home runs on the Infrastructure Node. It is a non-critical convenience service, not a
mandatory dependency for internet access.

| Zone | AdGuard filtering | DNS policy |
|---|---|---|
| Work | No | Standard DNS with corporate VPN compatibility |
| Home | Yes | Filtered DNS with automatic fail-open |
| IoT | No | Standard resolver on `hex` |
| Guest | Yes | Filtered DNS with automatic fail-open |
| Infrastructure | No | Standard resolver on `hex` |
| Lab | No | Standard resolver on `hex` in connected mode; unavailable in offline sandbox mode |
| Compute | No | Standard resolver on `hex` |
| Management | No | Standard resolver on `hex` |

**Fail-open behavior**

- AdGuard healthy: Home and Guest DNS requests use AdGuard Home; other zones stay independent
  of AdGuard.
- AdGuard unavailable: Home and Guest resolution automatically falls back to an unfiltered
  resolver; internet access remains as the firewall policy allows; other zones are
  unaffected (the Lab does not use AdGuard); inter-VLAN restrictions are unchanged.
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
| `infra.wroclaw-01.home.arpa` | `10.69.50.11` (address approved, AD-24) |
| `compute.wroclaw-01.home.arpa` | `10.69.70.11` (address approved, AD-24) |
| `adguard.wroclaw-01.home.arpa` | `10.69.50.11` (proposed) |
| `grafana.wroclaw-01.home.arpa` | `10.69.50.11` (proposed) |
| `mqtt.wroclaw-01.home.arpa` | `10.69.50.11` (proposed) |
| `ollama.wroclaw-01.home.arpa` | `10.69.70.11` (proposed) |

- Service names represent planned services, not deployed services. No local DNS names are
  deployed yet (AdGuard Home itself runs since 2026-12-07; its name stays proposed).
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

Status 2026-12-07: Work DNS currently passes through the AdGuard Home relay (AD-39);
corporate VPN compatibility with the relay is not tested. In the agreed future design, Work
stays outside AdGuard filtering.

## 14. Implementation and migration roadmap

Step 1 is documentation only. Steps 2–10 are **live infrastructure changes**: each needs
explicit owner approval, a backup, acceptance criteria, rollback and a recovery path.

1. Document the approved architecture in Git (this document; documentation only, no device
   changes).
2. Configure VLANs, DHCP, routing and firewall on `hex`. — **implemented** 2026-12-05 (I12).
3. Configure the Lab VLAN, autonomous DHCP and the Management Wi-Fi on `hap`. —
   **implemented** 2026-12-05 (I12; visible Management SSID, AD-23).
4. Validate VLAN isolation, management access and recovery procedures. — **partly done**:
   Lab and Management validated; Work, Home, IoT, Guest and Compute client acceptance and
   parts of the recovery validation pending (`vlan-migration.md` §15).
5. Install OpenWrt on `xiaomi_02` first, keeping `xiaomi_01` as the existing production router.
   — **done** (I13, 2026-12-05). `xiaomi_02` connects directly to `hex` `ether2` as an
   **interim** topology only (the §6 target is unchanged).
6. Configure and validate multi-SSID (incl. the Management SSID), VLAN trunking,
   gigabit connectivity and wireless operation on `xiaomi_02`. — **largely done** 2026-12-06
   (I14): trunk, Management, six virtual APs, hardening, 1000 Mbps link and reboot persistence;
   roaming, a complete isolation matrix and restore validation open.
7. Install and configure OpenWrt on `xiaomi_01` after successful validation of `xiaomi_02`.
   — **done** 2026-12-07 (I16, I17) by manual deployment (AD-38), together with the §6 target
   topology (AD-16 cutover); `xiaomi-openwrt-migration.md` §27–§28.
8. Migrate the ZTE MC889 WAN connectivity directly to `hex`. — **done** 2026-12-06 (I15,
   `wan-migration.md`), **executed before step 7** by owner decision (execution order only;
   the §6 target topology and AD-16 are unchanged). The ZTE operating mode (bridge mode per
   §6, §13) is not verified (U10); upstream isolation extended by AD-33.
9. Validate internet connectivity, GlobalProtect, roaming, coverage, firewall behavior and
   network performance. — **partly done** 2026-12-07 (I17): internet on Home, Work and Guest
   and IoT without internet verified; speed tests recorded, high latency under load observed
   (possible bufferbloat). GlobalProtect, roaming, coverage, the complete firewall matrix and
   inter-AP Guest isolation are not validated; tracked as non-blocking follow-ups
   (`../TODO.md`). Progress 2026-12-08: initial Internet performance investigation (wired
   and Wi-Fi throughput, `hex` CPU and link, latency, ZTE radio baseline;
   `wan-migration.md` §14); root cause of the reduced throughput and of the loaded latency
   not established.
10. Deploy the Infrastructure Node services and AdGuard Home with automatic DNS fail-open. —
    **partly done** 2026-12-07 (Milestone 9, I18): Docker container runtime on `infra_node`
    and AdGuard Home behind the `hex` DNS relay (AD-39). Open: automatic fail-open (U9), the
    agreed direct DNS design, monitoring, logging and the other services (`../TODO.md`).

The sequence defines the roadmap; exact command ordering must account for dependencies and
lockout prevention (the physical recovery mechanism of §9 comes before VLAN filtering or
restrictive management rules). The Recovery Workstation needs `infra_node` delivered, with
its base operating system installed and connected to `ether4`, before step 2; its
infrastructure services follow in step 10.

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
| U1 | Physical recovery (AD-22): `infra_node` as Recovery Workstation via `hex` `ether4`, no dedicated port. Open: exact recovery access policy and authorization mechanism (the `infra_node` IP address alone is not sufficient authentication; authorized source, MAC-based access scope), recovery procedure (SSH, MAC-based management, Safe Mode, Netinstall and backup restore) and its practical validation (U1 stays open until practically validated); tooling on `infra_node` for these mechanisms. Prerequisite: `infra_node` delivered, base OS installed, connected to `ether4` | 2 |
| U2 | **Deferred** (AD-19): WireGuard implementation — tunnel addressing (VPN/transit reservation, `/docs/addressing.md` decision 5), key lifecycle, peer policy, firewall rules, server and client configuration. Not part of the initial implementation | — (deferred) |
| U3 | Management Wi-Fi on `hap` (AD-18, AD-23): Management SSID (2.4 GHz) alongside the Lab SSID (2.4 and 5 GHz); WPA2-AES baseline and WPA3 evaluation in the legacy wireless package; WPS disabled; client admission and restriction of management services to authorized paths. Shared with U7: the independent random 32-character password, generated and stored outside Git. Status: implemented on `hap` 2026-12-05 (visible SSID, WPA2-AES, WPS disabled); WPA3 evaluation open | 3 |
| U4 | Exact firewall rule sets for each P exception; logging policy; Lab internet egress rule (WAN only, never other VLANs, upstream local networks or modem management) | 2 |
| U5 | Input filtering on `hap` so that Lab clients reach only DHCP and diagnostic ICMP (no administrative services; rules match the incoming interface, not the destination address), and Lab/Management isolation on `hap` with and without uplink. Acceptance requires verifying that Lab clients cannot access management services on `hap` via IPv4, via IPv6 link-local connectivity, via MAC-based management protocols (MAC-Telnet, MAC-WinBox, neighbor discovery), or through unintended Layer 2 access to the Management VLAN. Status: input filtering implemented 2026-12-05; IPv4 and MAC-WinBox/neighbor negative tests done; IPv6 link-local and MAC Telnet runtime negative tests, Lab ICMP toward `hap`'s Management address and offline Management access open | 3 |
| U6 | Lab DNS: DNS server advertised by `hap` DHCP (`hex` resolver in connected mode), client behavior in offline mode (no external DNS path), optional local name resolution; Lab DHCP reservations | 3 |
| U7 | OpenWrt: release and hardware-variant support, virtual interface combinations (six virtual access points), bridge/tagging/port configuration incl. the inter-AP trunk, 802.11k/v/r, channel plan, 5 GHz coverage, gigabit backhaul; Management Wi-Fi on both Xiaomi devices (AD-18, AD-23): visible Management SSID (5 GHz), WPA2-AES baseline and WPA3 evaluation, WPS disabled, client admission and restriction of management services to authorized paths, same password as U3 (outside Git). Status 2026-12-06: `xiaomi_02` configured (OpenWrt 25.12.6, trunk, six virtual APs, visible `Zeon-Management` with the shared password, WPA2 CCMP, WPS off, SSH-only management restricted to Management; AD-25, AD-27 to AD-29); open: `xiaomi_01`, inter-AP trunk, 802.11k/v/r and roaming, WPA3 evaluation, 5 GHz coverage. Status 2026-12-07: `xiaomi_01` configured (I17) and the inter-AP trunk `xiaomi_01` `lan1` → `xiaomi_02` WAN in operation; open: 802.11k/v/r and roaming, WPA3 evaluation, 5 GHz coverage, channel optimization between the two APs | 5 |
| U8 | Guest client isolation across radios and both access points (OpenWrt and/or `hex`); Guest on `radio1` and `radio2` (AD-25). Status 2026-12-06: per-AP isolation (`isolate`, `bridge_isolate`) implemented on `xiaomi_02` with a limited cross-radio test (AD-30); cross-AP isolation open. Status 2026-12-07: per-AP isolation also on `xiaomi_01` (both Guest bridge ports `isolated=1`); inter-AP isolation deferred (non-blocking) | 6 |
| U9 | DNS fail-open mechanism on RouterOS: selective forwarding or redirection, TCP/UDP, connection tracking, caching, IPv6 and encrypted-DNS bypass, event logging, final interval and thresholds. Status 2026-12-07: relay architecture deployed (AD-39), no fail-open mechanism; open: fail-open for the agreed direct DNS design and whether it is still required | 10 |
| U10 | `hex` WAN addressing behind the ZTE MC889 in bridge mode; preservation of the modem configuration. Status 2026-12-06: `hex` `ether1` connected directly to the ZTE (I15); DHCP-assigned private `/29` observed (an observation, not a parameter); the ZTE appears to operate in IP Passthrough mode, not confirmed — ZTE operating mode, management subnet mask, operator-side NAT and public IPv4 availability not verified; the ZTE PoE injector and its connection to the outdoor unit were not modified. Status 2026-12-08: ZTE firmware `BD_LIVEWIREUKMC889V1.0.0B07`, operator Play, 5G n78 observed (radio baseline `wan-migration.md` §14.4); Web UI reachable from Management only (AD-40); operating mode still not verified | 8 |
| U11 | DHCP reservation lists per zone (final primary IPs of `infra_node` and `compute_node` decided by AD-24, 2026-12-05) | 2, 10 |
| U12 | Address range reserved for Docker networks on servers (`/docs/addressing.md` decision 6). Status 2026-12-07: Docker installed on `infra_node` without `default-address-pools` (Docker default pools; per `/docs/addressing.md` the default bridge pools do not overlap `10.69.0.0/16`); explicit pools and the reserved range still open | 10 |
| U13 | IPv6 architecture and security policy (IPv6 routing stays disabled until then) | — |
| U14 | Acceptance criteria and rollback procedure for each roadmap stage | each step |
| U15 | Re-addressing of household devices and static reservations when Home moves from `192.168.31.0/24` to `10.69.20.0/24`. Status 2026-12-06: `xiaomi_01` disconnected from the production Ethernet topology (I15); the status of household clients is not reported | 8 |
