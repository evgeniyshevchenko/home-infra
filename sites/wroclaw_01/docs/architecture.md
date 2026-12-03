# wroclaw_01 — Architecture

Sources: owner-reported context and the sanitized baselines
`network/{hex,hap}/observed/*-baseline-7.24.7.rsc` (exported 2026-12-03).
Labels: **verified** (seen in exports), **reported** (owner), **proposal** (not approved).

## 1. Current architecture (bootstrap)

Temporary. The existing Xiaomi network serves the household; the MikroTik lab runs behind it.

```mermaid
flowchart TD
    internet((Internet / 5G)) --- zte[ZTE MC889<br/>roof modem]
    zte --- x1[xiaomi_01<br/>home router<br/>192.168.31.0/24]
    x1 -.- x2[xiaomi_02<br/>wired AP]
    x1 --- |"ether1, DHCP client<br/>(e.g. 192.168.31.49, dynamic)"| hex[hex<br/>192.168.88.1/24<br/>DHCP, DNS, NAT]
    hex --- |"ether2 &lt;-&gt; ether2<br/>100 Mbps full duplex"| hap[hap<br/>192.168.88.2/24<br/>bridged AP]
    hap -.- clients[Homelab Wi-Fi clients<br/>192.168.88.10-254]
```

### hex (verified unless noted)

- `ether1` WAN (interface list `WAN`), DHCP client. `ether2`–`ether5` in `bridge` (list `LAN`).
- `bridge` 192.168.88.1/24; DHCP server pool `.10–.254`, DNS and gateway `.1`.
- DNS resolver with `allow-remote-requests=yes`; input chain drops non-LAN traffic.
- Masquerade to `WAN`. IPv4 and IPv6 FastTrack rules present but disabled.
- Bootstrap rule (first in forward chain): drop `bridge → ether1` to `192.168.31.0/24`.
- Otherwise RouterOS default firewall (IPv4 and IPv6).
- IPv6: `forward=no`, `accept-router-advertisements=no`, `accept-redirects=no`.
- NTP client (`0/1.pl.pool.ntp.org`), `Europe/Warsaw`, update channel long-term.
- Neighbor discovery, MAC server and MAC-WinBox limited to list `LAN`.
- Not visible in exports: WAN lease, NTP sync status (reported as synchronized). Services,
  users, RouterBOOT and disks: see §3.4 (read-only diagnostics).

### hap (verified unless noted)

- `ether2`–`ether5`, `wlan1`, `wlan2` in `bridge` (list `LAN`); `ether1` unused (list `WAN`).
- `bridge` 192.168.88.2/24, default route and DNS server `192.168.88.1`.
- DHCP server and DHCP client disabled; masquerade disabled; remote DNS requests not enabled.
- Legacy `/interface wireless`: SSID `Homelab` on both bands, `ap-bridge`, country Poland,
  security profile `homelab-security` (WPA2-PSK).
- IPv6 settings and NTP as on `hex`.
- Services, users, RouterBOOT and disks: see §3.4 (read-only diagnostics).

### Network responsibilities today

| Function | Household | Homelab |
|---|---|---|
| Internet uplink | ZTE MC889 | via xiaomi_01 |
| Routing / NAT | xiaomi_01 | hex (double NAT) |
| DHCP / DNS | xiaomi_01 | hex |
| Wi-Fi | xiaomi_01, xiaomi_02 | hap |

## 2. Target architecture (proposal)

`hex` becomes the central router: routing, DHCP, firewall, inter-VLAN routing, VLAN management,
WAN and access policies.

The diagram shows a **logical** topology. It is not an approved physical port allocation or
cabling plan: links may end up as dedicated ports, VLAN trunks or ports on a future switch
(open question 3). None of the target security controls (VLANs, default-deny firewall,
management isolation) is implemented at this site; the current state is section 1.

```mermaid
flowchart TD
    internet((Internet / 5G)) --- zte[ZTE MC889]
    zte --- hex[hex<br/>router, firewall, DHCP,<br/>inter-VLAN routing]
    hex --- wifi[Production Wi-Fi APs<br/>xiaomi_01 / xiaomi_02]
    hex --- infra[infra_node<br/>DNS filtering, monitoring]
    hex --- compute[compute_node<br/>AI, non-critical]
    hex --- hap[hap<br/>Lab Wi-Fi]
    hex -.- switch[future managed switch]
```

Preliminary VLANs (not approved; see `/docs/addressing.md` for the multi-site alternative):

| VLAN | Name | Preliminary subnet |
|---|---|---|
| 10 | Work | 192.168.10.0/24 |
| 20 | Home | 192.168.31.0/24 |
| 30 | IoT | 192.168.30.0/24 |
| 40 | Guest | 192.168.40.0/24 |
| 50 | Servers | 192.168.50.0/24 |
| 60 | Lab | 192.168.60.0/24 |
| 99 | Management | 192.168.99.0/24 |

### Constraints

- `hex` has 5 Gigabit ports including WAN; no managed switch yet → trunks to APs and/or
  device-per-port allocation must fit 4 LAN ports.
- `hap` has Fast Ethernet only (100 Mbps) and 16 MiB storage / 64 MiB RAM.
- Xiaomi stock firmware: support for multiple SSIDs mapped to VLANs unknown.
- Owner's MacBook has no Ethernet adapter → management and recovery over Wi-Fi or via a
  Lenovo mini PC.
- Production household connectivity must not be disrupted by lab work.
- AI node must not become a dependency of DNS, DHCP or routing.

## 3. Findings from the baseline review (2026-12-03)

### 3.1 Confirmed configuration findings (from exports)

| # | Finding |
|---|---|
| C1 | Homelab Wi-Fi clients share one L2/L3 network (`192.168.88.0/24`) with the management addresses of `hex` and `hap`. The input chains accept all traffic from interface list `LAN`, which includes the wireless interfaces. |
| C2 | MAC server, MAC-WinBox and neighbor discovery are limited to list `LAN`, i.e. also available to Homelab Wi-Fi clients. |
| C3 | The bootstrap isolation rule matches only destination `192.168.31.0/24`. Other upstream destinations are not covered by this rule. |
| C4 | `hap` has the default IPv4 FastTrack rule **enabled** (`hex` has it disabled). `hap` does not route, so the practical effect is expected to be minimal. |
| C5 | `/disk settings auto-media-sharing=yes auto-smb-sharing=yes` on both devices. |
| C6 | Default IPv6 input rules accept IKE/IPsec from any interface. IPv6 forwarding is disabled. |
| C7 | `hap` keeps unused defconf objects: IP pool, DHCP server network, `router.lan` static DNS entry, disabled DHCP client, `ether1` in list `WAN`. |
| C8 | Wireless security uses WPA2-PSK; no management-frame protection configured. |

### 3.2 Inferred risks and items requiring read-only verification

Unless the status says otherwise, these are **not** confirmed and need read-only checks on the
devices or controlled tests.

| # | Item | How to verify | Status (2026-12-03) |
|---|---|---|---|
| R1 | Which RouterOS management services (WinBox, SSH, WebFig, API, Telnet, FTP, ...) are enabled and from which addresses. Exports omit `/ip service` when defaults are unchanged, so the export alone does not prove what is enabled or reachable. | `/ip service print` on both devices | Partly resolved: enabled services known (V2). Source-address limits and actual reachability not verified. |
| R2 | Given C1/C2, any Homelab client could reach enabled management services. Severity depends on R1 and on account/password hygiene. | R1 + `/user print` | Open, severity higher: cleartext services (FTP, Telnet, HTTP) are enabled (V2) and only the default full-rights `admin` account exists (V3). Reachability from Homelab not tested. |
| R3 | Whether upstream management interfaces (e.g. ZTE modem) are reachable from Homelab despite C3. Not tested. | Identify modem address; test reachability from a Homelab client without changing configuration | Open |
| R4 | Whether C5 has any effect (only relevant with attached storage). | `/disk print` | Answered: no disks attached, so no current exposure (V5). The sharing configuration itself is still enabled and **not** remediated; it would apply to any storage attached later (H2). |
| R5 | RouterBOOT versions are reported, not visible in exports. | `/system routerboard print` | Resolved: verified (V1). |
| R6 | Origin and reachability of the dynamic bandwidth-test service on `hap` (V6). | `/tool bandwidth-server print` on both devices | Open |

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
| V2 | `/ip service`: FTP, SSH, Telnet, HTTP (WebFig), WinBox, API, API-SSL and reverse-proxy are listed as enabled; HTTPS (WebFig over TLS) is disabled. Source-address limits (`address=`) and actual reachability have **not** been verified. | `hex`, `hap` |
| V3 | Only the default `admin` account exists, in group `full`. | `hex`, `hap` |
| V4 | MAC server, MAC-WinBox and neighbor discovery are restricted to interface list `LAN` (consistent with C2; `LAN` includes the Homelab Wi-Fi on `hap`). | `hex`, `hap` |
| V5 | `/disk`: no disks listed; automatic SMB sharing enabled with SMB user `guest`; automatic media sharing enabled on `bridge` (consistent with C5). | `hex`, `hap` |
| V6 | A dynamic bandwidth-test service is listed. Origin not verified. | `hap` |

### 3.5 Proposed hardening (not implemented)

Proposals only. Nothing below is approved or implemented. Each item is a live change that
needs owner approval and a plan with preconditions, validation, rollback and recovery
(`/README.md` workflow, `docs/recovery.md`). Items that affect management access carry a risk
of lockout.

| # | Proposal | Addresses | Lockout risk |
|---|---|---|---|
| H1 | Confirm which services and protocols are actually used (WinBox, SSH, file transfer for exports and backups) before disabling anything. | V2 | none (read-only) |
| H2 | Disable automatic SMB and media sharing on both devices. | V5, C5 | low |
| H3 | Disable the bandwidth-test server where not needed, after R6 is clarified. | V6, R6 | low |
| H4 | Disable unused services: Telnet, FTP, HTTP, API, API-SSL and reverse-proxy, unless H1 shows a need (e.g. FTP for file transfer). | V2, R2 | low–medium |
| H5 | Create a named administrator account with a strong password from the password manager, verify login over WinBox and SSH, then disable (not delete) the default `admin` account. | V3, R2 | medium |
| H6 | Restrict the remaining management services with `address=` to the approved admin source and enforce interface reachability with input firewall rules (`address=` is only a source filter, see `/docs/security.md`). | V2, R1, R2 | high |
| H7 | Narrow MAC server, MAC-WinBox and neighbor discovery to a dedicated interface list (e.g. wired only). Trade-off: MAC-WinBox is part of recovery Procedure C; decide together with the management access strategy (open question 4). | V4, C2 | high |
| H8 | Clean up unused defconf objects on `hap`, including the enabled IPv4 FastTrack rule. | C4, C7 | low |

Suggested order: H1, then low-risk items (H2, H3, H8, H4), then H5, then H6 and H7 with a
tested recovery path in place.

## 4. Architectural decisions

| ID | Decision | Status |
|---|---|---|
| AD-1 | `hex` and `hap` used as identifiers everywhere | approved |
| AD-2 | Lab runs behind Xiaomi with NAT during bootstrap | implemented (temporary) |
| AD-3 | DHCP and DNS for the lab centralized on `hex`; `hap` is a bridged AP | implemented |
| AD-4 | IPv6 forwarding disabled until an IPv6 policy exists | implemented |
| AD-5 | Keep Xiaomi stock firmware until OpenWrt is justified | approved |
| AD-6 | Raw exports local only; sanitized snapshots in `observed/` | approved |
| AD-7 | `hex` as central router in the target design | proposal |
| AD-8 | Multi-site addressing `10.<network_site_id>.<vlan_id>.0/24` | proposal |
| AD-9 | Separate Compute VLAN for the AI node | proposal |

## 5. Open questions

1. Addressing scheme, network site ID, Home VLAN subnet (see `/docs/addressing.md`).
2. Compute VLAN for `compute_node` — separate from Servers?
3. Physical port allocation on `hex` without a switch.
4. Management access path and an independent recovery path.
5. Can Xiaomi stock firmware map SSIDs to VLANs? If not, OpenWrt compatibility check.
6. DNS redundancy: AdGuard Home on `infra_node` with what fallback, without silently bypassing
   filtering?
7. Firewall access matrix, incl. Work access to approved services and temporary Lab internet.
8. IPv6 policy before enabling forwarding.
9. Roaming (802.11k/v/r) requirements for production Wi-Fi.
