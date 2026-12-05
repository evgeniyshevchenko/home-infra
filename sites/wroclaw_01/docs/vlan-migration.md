# wroclaw_01 — VLAN segmentation and network migration (Milestone 7, 2026-12-05)

Record of the migration from the flat bootstrap network (`192.168.88.0/24`) to the VLAN
architecture of `target-architecture.md` on `hex`, `hap` and `infra_node` (hostname `infra`).
Change record: `architecture.md` §3.6 I12; baseline: §3.10; decisions: §4 (AD-23, AD-24).

Evidence labels used in this document:

- **export** — verified in the sanitized `*-vlan-ready-7.24.7.rsc` snapshots;
- **output** — confirmed through device or command output supplied by the owner;
- **owner** — owner-reported or owner-confirmed, output not supplied.

RouterOS exports omit default values, users, passwords, SSH keys and runtime state; items in
those categories are owner-reported unless stated otherwise.

## 1. Summary

**Status: implementation complete for `hex`, `hap` and the `infra_node` migration**, subject
to the verification limits in §15. Roadmap steps 2 and 3 are done; step 4 (validation) is
partial: Lab and Management were validated, Work, Home, IoT, Guest and Compute have no clients
yet. The deployment still runs behind the production Xiaomi router (double NAT); the Xiaomi
OpenWrt conversion, the direct ZTE WAN cutover and the Infrastructure services are pending.

## 2. Snapshots and backups

| File | Location | Size (bytes) | SHA-256 |
|---|---|---|---|
| `hex-vlan-ready-7.24.7.rsc` (raw) | local only, ignored | 19483 | `68c99a4d9b1995efd8ab4e292111dd2397ae00b1e2c7e8e97a8c304588b99ded` |
| `hex-vlan-ready-7.24.7.backup` | local only, ignored | 47624 | `56622e486e49c90797462e237108c14a7c409ac7c7dd4d934fd073a74f872d3b` |
| `observed/hex-vlan-ready-7.24.7.rsc` (sanitized) | tracked | 19480 | `1d9fc6c8a4b3d86c99fcef138b4a2b41aaeea1e50daa03e80556eb64f853f3e4` |
| `hap-vlan-ready-7.24.7.rsc` (raw) | local only, ignored | 11487 | `e5d43eb7743ce5938e950f3435ccef896bb5111aebb13417f071a25cc26e4768` |
| `hap-vlan-ready-7.24.7.backup` | local only, ignored | 41272 | `92565d19b4b36f2b4e621d60df91f4d84598f9838a83993357b5a0ced32a3058` |
| `observed/hap-vlan-ready-7.24.7.rsc` (sanitized) | tracked | 11480 | `06386c8809b852841baddade21f217134aa8d50a458e6777bfced5373e4edb21` |

Paths are relative to `network/<device>/`. The binary backups were created with AES-SHA256
encryption explicitly requested (owner); encryption was **not** independently inspected and
**no restore has been tested**. Recovery-point semantics: `recovery.md`.

Sanitizer review: the existing sanitizer redacted the header serial numbers and software IDs,
both bridge `admin-mac` values and the `wlan-mgmt` MAC address. The exports contain no Wi-Fi
pre-shared keys (exported without `show-sensitive`), no DHCP leases, no `client-id` values,
no passwords, users or SSH keys; `supplicant-identity` is the RouterOS default `MikroTik`.
No sanitizer change was required.

## 3. Topology and VLANs

Site network `10.69.0.0/16`, site ID 69. Every VLAN gateway is `.1` on `hex` (export).

| VLAN | Zone | Subnet | Gateway | `hex` interface |
|---|---|---|---|---|
| 10 | Work | `10.69.10.0/24` | `10.69.10.1` | `vlan10-work` |
| 20 | Home | `10.69.20.0/24` | `10.69.20.1` | `vlan20-home` |
| 30 | IoT | `10.69.30.0/24` | `10.69.30.1` | `vlan30-iot` |
| 40 | Guest | `10.69.40.0/24` | `10.69.40.1` | `vlan40-guest` |
| 50 | Infrastructure | `10.69.50.0/24` | `10.69.50.1` | `vlan50-infrastructure` |
| 60 | Lab | `10.69.60.0/24` | `10.69.60.1` | `vlan60-lab` |
| 70 | Compute | `10.69.70.0/24` | `10.69.70.1` | `vlan70-compute` |
| 99 | Management | `10.69.99.0/24` | `10.69.99.1` | `vlan99-management` |

`hex` ports (export; connections owner-reported):

| Port | Bridge configuration | Connected to |
|---|---|---|
| `ether1` | not a bridge member; list `WAN`, DHCP client | production Xiaomi LAN |
| `ether2` | tagged 10, 20, 30, 40, 99; `admit-only-vlan-tagged` | disconnected (future Xiaomi trunk) |
| `ether3` | tagged 60, 99; `admit-only-vlan-tagged` | `hap` `ether1` |
| `ether4` | untagged, PVID 50; `admit-only-untagged-and-priority-tagged` | `infra_node` |
| `ether5` | untagged, PVID 70; `admit-only-untagged-and-priority-tagged` | `compute_node` (not provisioned) |

`hap` ports (export):

| Port | Bridge configuration |
|---|---|
| `ether1` | uplink to `hex` `ether3`; tagged 60, 99; `admit-only-vlan-tagged` |
| `ether2`–`ether5` | Lab access, PVID 60; `admit-only-untagged-and-priority-tagged` |
| `wlan1` | Lab 2.4 GHz, PVID 60 |
| `wlan2` | Lab 5 GHz, PVID 60 |
| `wlan-mgmt` | Management virtual AP on `wlan1`, PVID 99 |

- Both bridges: `vlan-filtering=yes` and `frame-types=admit-only-vlan-tagged` for the bridge
  (CPU) port (export).
- Ingress filtering on access ports: owner-reported (the RouterOS default is not exported).
- Hardware offload remains active on `hex` bridge ports; the hardware offload flags were
  absent on `hap` after enabling VLAN filtering (owner). Forwarding performance was **not**
  measured.

## 4. Addressing and DHCP

- `hex` serves DHCP for VLANs 10, 20, 30, 40, 50, 70 and 99; `hap` exclusively serves VLAN 60
  (export). No DHCP server for VLAN 60 exists on `hex`.
- All dynamic pools are `.100`–`.199`. Lease time: Guest 1 hour, all others 1 day (export).
- DHCP advertises the VLAN's `hex` gateway as gateway **and** DNS server; on `hap` the Lab
  network advertises `10.69.60.1` (export).
- `hap`: `10.69.60.2/24` (Lab DHCP service) and `10.69.99.2/24` (Management); default route
  and DNS `10.69.99.1` (export).
- Static server addresses (AD-24): `infra_node` `10.69.50.11/24` — implemented;
  `compute_node` `10.69.70.11/24` — approved, not provisioned. Address lists `INFRA-NODE` and
  `COMPUTE-NODE` exist on `hex` (export).
- Planned Xiaomi management addresses unchanged: `xiaomi_01` `10.69.99.3`, `xiaomi_02`
  `10.69.99.4` (not configured).

Bootstrap removal (owner; consistent with the exports): the `192.168.88.0/24` DHCP server,
network, pool, the static `infra_node` reservation, the bootstrap VLAN table entries, IP
addresses, routes and the temporary firewall rule were removed. The defconf interface list
`LAN` remains empty on both devices because disabled historical firewall rules reference it
(export).

Remaining bootstrap artifacts:

- `hex` still has the defconf static DNS entry `router.lan` → `192.168.88.1` (export). It is
  an open cleanup item (`../TODO.md`); no live change was made in this milestone.
- Some stale SSH sessions referencing bootstrap addresses were still visible during the final
  diagnostics (owner). They were **not** confirmed to be explicitly terminated.

## 5. IPv4 firewall on `hex`

Connection tracking is enabled; IPv4 and IPv6 FastTrack rules are present but disabled; the
existing WAN masquerade is kept (export). UPnP disabled (owner; no UPnP configuration in the
export). The defconf filter rules remain in the export as **disabled** entries.

Rule order (export; disabled defconf rules omitted):

**`input`**

1. Jump to `VLAN-INPUT` for `in-interface-list=VLAN-LAN`.
2. Drop invalid.
3. Accept established, related.
4. Accept WAN DHCP client replies (UDP 67 → 68, `in-interface-list=WAN`).
5. Accept ICMP (no interface restriction; this includes ICMP arriving on WAN).
6. Drop everything else ("default deny non-VLAN").

**`VLAN-INPUT`**

1. Drop invalid.
2. Accept initial DHCP requests (`0.0.0.0:68` → `255.255.255.255:67`, UDP).
3. Jump to `VLAN-ANTISPOOF`.
4. Accept established, related.
5. Accept DHCP renewal (UDP 68 → 67), DNS (UDP and TCP 53) and ICMP from any VLAN.
6. Accept TCP 22 and 8291 from list `MGMT` with source `NET-MANAGEMENT`.
7. Accept TCP 22 and 8291 on `vlan50-infrastructure` from `INFRA-NODE` (recovery exception).
8. Drop (default deny).

**`VLAN-ANTISPOOF`** — for each VLAN interface: drop if the source is not in that VLAN's
`NET-*` address list; then return.

**`forward`**

1. Jump to `VLAN-FORWARD` for `in-interface-list=VLAN-LAN`.
2. Jump to `VLAN-FORWARD` for `out-interface-list=VLAN-LAN`.
3. Drop everything else ("default deny non-VLAN").

**`VLAN-FORWARD`**

1. Drop invalid.
2. Jump to `VLAN-ANTISPOOF` for `in-interface-list=VLAN-LAN`.
3. Drop VLAN → WAN traffic to `UPSTREAM-NETWORKS` (`192.168.31.0/24`).
4. Accept established, related.
5. Internet rules (below).
6. Management → `infra_node`: TCP 22, and ICMP.
7. Drop (default deny).

`output` has no rules (default allow).

Anti-spoofing precedes established/related acceptance on `hex`, with the initial DHCP
exception placed before it. This is safe on `hex` because replies from the Internet arrive on
`ether1`, which is not in `VLAN-LAN`, so they never pass through `VLAN-ANTISPOOF`. Compare
`hap` in §6.

Internet policy (new connections to `out-interface-list=WAN`):

| Zone | Allowed |
|---|---|
| Work, Home, Guest, Lab | all IPv4 (subject to upstream isolation) |
| IoT | UDP 123 only |
| Infrastructure, Compute, Management | TCP 80/443, UDP 123, ICMP |
| everything else | denied |

- Direct external DNS (port 53) is **not** permitted from the restricted zones; they use the
  `hex` resolver. DNS-over-HTTPS is **not** separately blocked (TCP 443 is allowed).
- Inter-VLAN: default deny for new connections. The only implemented inter-VLAN permissions
  are Management → `infra_node` TCP 22 and ICMP. The approved firewall matrix
  (`target-architecture.md` §5) is **not** fully implemented: its other P exceptions remain
  pending until the relevant services exist (U4).
- Upstream isolation: `192.168.31.0/24` is blocked for forwarded VLAN traffic toward WAN. The
  deployment remains behind the production Xiaomi router with double NAT; the direct ZTE WAN
  migration is not complete, and isolation of the ZTE management address remains to be
  verified and finalized during that migration.
- WAN-side ICMP: `input` rule 5 accepts ICMP from any interface, including WAN (today the
  Xiaomi LAN). This is the observed policy, not automatically a defect; the necessary ICMP
  types and rate limiting are to be reviewed before the direct ZTE WAN cutover
  (`../TODO.md`).
- WAN DHCP renewal was tested successfully after the final firewall configuration (owner).
- DNS policy lists `DNS-FILTERED` (Home, Guest) and `DNS-STANDARD` (all other VLANs) exist
  (export), but AdGuard Home and DNS fail-open are **not** implemented; no rule uses these
  lists yet.

## 6. `hap` firewall and the rule-order decision

`hap` is not an IP router (export): `ip-forward=no`, `send-redirects=no`, IPv6 `forward=no`,
the IPv4 `forward` chain drops everything, and there is no NAT.

Rule order (export; disabled defconf rules omitted):

**`input`**: jump to `VLAN-INPUT` for `VLAN-LAN`; drop invalid; accept established, related;
drop everything else.

**`VLAN-INPUT`**

1. Drop invalid.
2. Accept initial Lab DHCP requests on `vlan60-lab`.
3. **Accept established, related.**
4. Anti-spoof: drop on `vlan60-lab` if the source is not `10.69.60.0/24`.
5. Anti-spoof: drop on `vlan99-management` if the source is not `10.69.99.0/24`.
6. Accept Lab DHCP renewal (UDP 68 → 67) on `vlan60-lab`.
7. Accept ICMP from `VLAN-LAN`.
8. Accept TCP 22 and 8291 from list `MGMT`.
9. Drop (default deny).

Lab clients reach DHCP and diagnostic ICMP on `hap`, but no administrative services; Lab ICMP
is intentional (owner, 2026-12-05). Management clients may use SSH and IP WinBox.

Scope of the Lab rules (export): the ICMP rule matches the incoming interface list `VLAN-LAN`
and the DHCP renewal rule the incoming interface `vlan60-lab`; neither restricts the
destination address. They are **not** limited to `10.69.60.2`: for example, the ICMP rule
would also accept ICMP sent from the Lab to `hap`'s Management address `10.69.99.2` (not
tested). Only ICMP and DHCP are accepted this way; SSH and WinBox from the Lab are
dropped (default deny, tested, §13). Verification of the resulting exposure stays under U5.

**Why the order differs from `hex`.** `hap`'s own management traffic (DNS, NTP, connectivity
checks) leaves through its default route `10.69.99.1`, so replies from external servers arrive
on `vlan99-management` with source addresses outside `10.69.99.0/24`. Initially, `hap`'s
anti-spoof rules preceded established/related acceptance and dropped these replies (owner):

- the Management gateway was reachable;
- DNS resolution succeeded (the resolver is `hex` at `10.69.99.1`, inside the subnet);
- external ICMP failed.

Moving established/related acceptance before anti-spoofing in `hap`'s `VLAN-INPUT` resolved
it: external ICMP then passed with zero packet loss (owner). Anti-spoofing still applies to
all new connections. On `hex`, external replies arrive on WAN and never enter `VLAN-INPUT`
anti-spoofing, so the stricter order is kept there (§5).

## 7. IPv6 policy

On both devices (export unless noted):

- IPv6 routing disabled (`forward=no`); router advertisements and redirects not accepted.
- IPv6 FastTrack rule present but disabled.
- `input`: drop invalid, accept ICMPv6, drop everything else.
- `forward`: drop all.
- The standard defconf IPv6 firewall rules are retained in a disabled state.
- IPv6 link-local addresses are retained (owner); the IPv6 stack is **not** completely
  disabled.

This does not provide comprehensive IPv6 isolation **within** an individual Layer 2 segment
(link-local traffic between clients of the same VLAN is not filtered by the routers). The
IPv6 negative tests (e.g. Lab → `hap` via link-local) were not performed. A full IPv6
architecture remains a future task (U13).

## 8. Management and administrative access

On both devices:

| Item | State | Evidence |
|---|---|---|
| MAC Telnet | disabled (`/tool mac-server allowed-interface-list=none`) | export |
| MAC Ping | disabled | export |
| MAC-WinBox | only via interface list `MGMT` | export |
| Neighbor discovery | list `MGMT` only | export |
| RoMON | disabled | owner (default, not exported) |
| SSH | key-only (`password-authentication=no`, `strong-crypto=yes`) | export (keys: owner) |
| Accounts | named administrator `netadmin` retained; default `admin` disabled | owner (users are not exported) |

IP service source restrictions (export; SSH and WinBox are the only enabled IP services):

| Device | SSH and WinBox `available-from` |
|---|---|
| `hex` | `10.69.99.0/24`, `10.69.50.11/32` |
| `hap` | `10.69.99.0/24` |

The `hex` recovery exception for `infra_node` additionally requires the Infrastructure
ingress VLAN (`in-interface=vlan50-infrastructure`) and the specific source address
(`INFRA-NODE`) in the firewall (§5). IP restrictions are **not** a substitute for
authentication: SSH keys remain required.

H6 and H7 (`architecture.md` §3.5) are implemented by this configuration. Their **runtime**
negative tests are only partly done (§13); the remaining tests stay open.

## 9. Wireless (`hap`)

- **Lab:** SSID `Lab` on `wlan1` (2.4 GHz) and `wlan2` (5 GHz) with the existing
  `homelab-security` profile and the existing Homelab password (owner), WPA2-PSK (export).
- **Management:** virtual AP `wlan-mgmt` on the 2.4 GHz master interface `wlan1`, SSID
  `Management`, separate profile `management-security` (WPA2-PSK in the export; AES ciphers
  owner-reported as defaults), randomly generated 32-character password (owner; never in Git),
  `wps-mode=disabled` (export). Passwords are not recorded and must not be recovered from the
  backups.
- **2.4 GHz radio:** with automatic frequency selection it initially failed to initialize
  reliably (owner). Working configuration (export): country `poland`, 2437 MHz (channel 6);
  the regulatory-domain frequency mode and the 20 MHz channel width are owner-reported
  (defaults, not exported).
- **5 GHz radio:** observed running with automatic frequency selection (export:
  `frequency=auto`, `channel-width=20/40/80mhz-XXXX`). No additional radio settings are
  claimed, and regulatory compliance was not independently validated.

**Hidden Management SSID attempt.** Hiding the Management SSID caused loss of wireless
connectivity and SSH (owner). Safe Mode automatically rolled the change back: the SSID became
visible again, the MacBook reconnected automatically, and the final configuration confirmed
`hide-ssid=no` (output; the default is not exported). The owner accepted keeping the
Management SSID visible (AD-23). A hidden SSID is not a security boundary.

## 10. `infra_node` migration

Server (owner): Lenovo ThinkCentre M715q, Ubuntu Server 24.04.5 LTS, kernel
`6.8.0-151-generic`, hostname `infra`, Ethernet interface `enp2s0f0`.

Netplan (`/etc/netplan/50-cloud-init.yaml`, as supplied by the owner):

```yaml
network:
  version: 2
  ethernets:
    enp2s0f0:
      dhcp4: false
      accept-ra: false
      addresses:
        - 10.69.50.11/24
      routes:
        - to: default
          via: 10.69.50.1
      nameservers:
        addresses:
          - 10.69.50.1
```

The previous bootstrap configuration is backed up locally on `infra` as
`/root/50-cloud-init.yaml.bootstrap` (owner).

Migration procedure (owner):

1. Prepare the Netplan file over SSH.
2. Validate with `netplan generate`.
3. Change `hex` `ether4` to access VLAN 50.
4. Apply Netplan from `infra`'s local console.
5. Verify SSH from Management.
6. Verify recovery SSH from `infra` to `hex`.
7. Commit the router Safe Mode changes.

UFW (owner): active; default deny incoming, allow outgoing; SSH allowed only from
`10.69.99.0/24`; the old bootstrap SSH permission removed. The final status reported routed
firewalling as **disabled** (recorded as observed). The 2026-12-05 bootstrap hardening had
recorded "deny routed" (`infra-node.md` §10); this discrepancy stays open (`../TODO.md`). It
is **not** equated with enabled IP forwarding (IP forwarding was recorded as disabled during
hardening and has not been reported as changed), and no security regression is claimed.

Final observations (owner): IPv4 static configuration confirmed; only link-local IPv6 on
Ethernet; Wi-Fi interface down; DNS through `10.69.50.1`; system clock synchronized; no
failed systemd units.

SSH aliases (owner):

| Host | Alias | Target |
|---|---|---|
| admin MacBook | `hex` | `10.69.99.1` |
| admin MacBook | `hap` | `10.69.99.2` |
| admin MacBook | `infra` | `10.69.50.11` |
| `infra` | `hex` | `10.69.50.1` |

The old `hap` alias on `infra` has not been migrated. Direct recovery administration of `hap`
from the Infrastructure VLAN is currently **not** permitted (`hap` accepts SSH and WinBox
only from `10.69.99.0/24` via `MGMT`).

## 11. Staged migration via a temporary bootstrap VLAN 1

The migration used a temporary untagged bootstrap VLAN 1 (owner), which retained access
while:

1. enabling VLAN filtering on `hex`;
2. enabling VLAN filtering on `hap`;
3. activating Management DHCP and the Management Wi-Fi;
4. migrating `infra_node`;
5. migrating the Lab;
6. removing the bootstrap access.

The temporary VLAN 1 entries and bootstrap addressing are absent from the final exports
(export). Exact command sequences were not supplied and are not reconstructed here.

## 12. Recovery tests completed

| Test | Evidence |
|---|---|
| Local `infra` console access | owner |
| SSH from the local `infra` console to `hex` with the recovery key | owner |
| TCP connectivity from `infra` to `hex` port 8291 | owner |
| Management SSH to `hex` and `hap` | owner |
| Management MAC-WinBox to `hex` and `hap` | owner |
| Safe Mode explicit rollback test | owner |
| Actual automatic Safe Mode rollback after wireless connectivity loss (§9) | owner |

Limits:

- Only TCP 8291 reachability from `infra` was confirmed, **not** an actual WinBox login.
- Recovery through `infra` depends on a functional `ether4`, VLAN 50, router CPU access and
  the relevant IP and firewall configuration. There is no independent dedicated recovery
  port.
- MAC-WinBox from `infra` was not tested (and `infra` is not in `MGMT`).
- Complete recovery from arbitrary bridge or VLAN misconfiguration remains **unverified**.
- Offline Management access to `hap` without `hex` DHCP (e.g. `hap` uplink disconnected)
  remains **unverified**. A static Management client address is a potential recovery option,
  not a tested procedure.
- Netinstall remains an untested last-resort procedure; no binary backup restore was tested.
- Persistence of the final configuration after a normal reboot of `hex`, `hap` and
  `infra_node` following the completed migration has **not** yet been tested.

## 13. Lab acceptance tests

**Connected mode** (owner): the MacBook received a DHCP address in VLAN 60; `hex` and `hap`
answered ICMP; DNS through `hex` worked; HTTPS returned HTTP 200.

**Negative IPv4 tests from the Lab** (owner) — all blocked as expected:

- ICMP to `infra_node`;
- ICMP to the production Xiaomi gateway;
- SSH and IP WinBox to the Lab addresses of `hex` and `hap`;
- SSH to the Management addresses of both routers;
- SSH to `infra_node`.

**Negative Layer 2 tests** (owner): no MikroTik devices appeared in WinBox Neighbors; direct
MAC-WinBox connections to both router MAC addresses failed.

**Autonomous Lab test** (owner):

1. `hap` uplink physically disconnected from `hex`.
2. `hap` remained reachable; `hex` became unreachable; DNS and Internet became unavailable.
3. DHCP lease explicitly renewed in the macOS network settings: the DHCP ACK identified
   `10.69.60.2` as the DHCP server; gateway and DNS remained `10.69.60.1`; lease duration
   24 hours.
4. Reconnecting the uplink restored Internet automatically, without a DHCP renewal.

Not demonstrated:

- peer-to-peer communication between two separate Lab client devices;
- offline Management access (§12);
- comprehensive IPv6 negative tests;
- MAC Telnet runtime negative tests.

## 14. Final acceptance observations (point in time)

These are point-in-time observations (owner), not load or performance benchmarks.

| Device | Observation |
|---|---|
| `hex` | RouterOS and RouterBOOT 7.24.7, long-term channel; 512 MiB RAM total, 429.3 MiB free; CPU load 0%; 104.2 MiB free storage; 0% bad blocks; NTP synchronized; `Europe/Warsaw`; bridge Fast Path active; all eight connected VLAN routes present; WAN DHCP renewal tested after the final firewall configuration |
| `hap` | RouterOS, RouterBOOT and wireless package 7.24.7; 64 MiB RAM total, 22.5 MiB free; CPU load 7%; 3016 KiB free storage; both radios running; bridge Fast Path active; Management default route correct; `Europe/Warsaw`; NTP initially waiting, synchronized after restarting the NTP client; final NTP offset −3.785 ms |
| `infra_node` | 7.5 GiB usable RAM, 503 MiB used, 7.0 GiB available; 4 GiB swap, unused; root filesystem 233 GiB, 6.7 GiB used, 215 GiB available; load averages 0.11, 0.06, 0.01; no failed systemd units; NTP synchronized |

## 15. Limits and pending work

Tracked in `../TODO.md` (not duplicated here):

- client-side VLAN acceptance for Work, Home, IoT and Guest; additional Infrastructure DHCP
  clients;
- `compute_node` provisioning and VLAN 70 acceptance;
- Xiaomi OpenWrt conversion and trunk integration; Guest cross-AP Layer 2 isolation (U8);
- direct ZTE WAN cutover (incl. ZTE management isolation and the WAN ICMP review);
- corporate VPN compatibility acceptance;
- DNS filtering and automatic fail-open; local DNS naming and service deployment;
- network throughput and load testing;
- full IPv6 design and the remaining IPv6 negative tests; MAC Telnet runtime negative test;
- comprehensive recovery from VLAN misconfiguration; offline Management access to `hap`;
  MAC-WinBox from `infra`; `hap` recovery administration from `infra`;
- backup restoration testing (root `/TODO.md`);
- persistence after a normal reboot following the completed migration;
- cleanup of the `router.lan` static DNS entry and of stale sessions, if necessary;
- the `infra_node` UFW routed-policy discrepancy.
