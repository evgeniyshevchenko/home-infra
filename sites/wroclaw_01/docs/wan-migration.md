# wroclaw_01 — Direct ZTE → `hex` WAN migration and upstream isolation automation (2026-12-06)

Record of the WAN migration performed by the owner on 2026-12-06 (blocks 84.1–86.5), between
the M8c checkpoint and M8d (`xiaomi_01` migration). Change record I15 and AD-33 in
[`architecture.md`](architecture.md); current `hex` baseline: `architecture.md` §3.12.

Labels: **verified** (checked by Claude in local files or the sanitized export),
**owner-reported** (live configuration changes, terminal results and observations reported by
the owner). All live changes and practical tests below were performed by the owner; this
document records them and changes nothing.

Added 2026-12-08: the permanent Management → ZTE Web UI exception (§13, I19, AD-40) and the
initial Internet performance diagnostics (§14).

## 1. Summary and execution order

- Roadmap step 8 (`target-architecture.md` §14, "Migrate the ZTE MC889 WAN connectivity
  directly to `hex`") was executed **before** step 7 (`xiaomi_01` on OpenWrt, M8d) by owner
  decision. This changes the execution order only; the intended final topology is unchanged.
- AD-16 is preserved: the final AP topology remains `hex` `ether2` → `xiaomi_01` WAN →
  `xiaomi_01` LAN trunk → `xiaomi_02` WAN. The current topology is an intermediate milestone
  before M8d and M8e.
- The `xiaomi_01` routing and NAT layer has been removed from the production WAN path. Whether
  any NAT remains upstream of `hex` (ZTE operating mode, operator-side NAT) and whether a
  public IPv4 address is available have **not** been independently verified.
- Upstream isolation was extended to the new upstream networks: a static ZTE management entry
  and an event-driven script that keeps the DHCP-assigned WAN subnet in `UPSTREAM-NETWORKS`
  (AD-33).
- Seven VLANs passed their planned practical checks after a `hex` reboot; Compute passed
  configuration validation only (§10).
- New current `hex` baseline `hex-wan-ready-7.24.7` (§11).
- **Milestone 8 remains IN PROGRESS.** M8d (`xiaomi_01`), M8e and the M8 final acceptance are
  pending.

## 2. Topology (owner-reported)

Previous topology (until 2026-12-06):

```text
ZTE MC889 -- xiaomi_01 WAN (stock firmware, router)
xiaomi_01 LAN -- hex ether1 (WAN, DHCP client)
hex ether2 -- xiaomi_02 WAN   (interim, tagged 10, 20, 30, 40, 99)
hex ether3 -- hap ether1      (tagged 60, 99)
hex ether4 -- infra_node      (access VLAN 50)
hex ether5 -- compute_node    (access VLAN 70)
```

Current physical topology (2026-12-06):

```text
ZTE MC889 stock PoE injector, LAN/Data port -- hex ether1 (WAN, DHCP client)
hex ether2 -- xiaomi_02 WAN   (interim, tagged 10, 20, 30, 40, 99)
hex ether3 -- hap ether1      (tagged 60, 99)
hex ether4 -- infra_node      (access VLAN 50)
hex ether5 -- compute_node    (access VLAN 70; physically connected, currently powered off)
xiaomi_01: disconnected from the production Ethernet topology; still stock firmware
```

Update (later on 2026-12-06): `xiaomi_01` now runs OpenWrt 25.12.6 on a temporary isolated
provisioning network through `hap`, and `hap` `ether1` is temporarily disconnected from
`hex` `ether3` (I16, `xiaomi-openwrt-migration.md` §27.6).

- The ZTE PoE injector and its powered connection to the outdoor unit were not modified.
- The status of household clients that previously used the `xiaomi_01` network
  (`192.168.31.0/24`) is **not reported** (U15 remains open).

## 3. WAN migration (blocks 84.1–84.4, owner-reported)

| Item | Before (behind `xiaomi_01`) | After (direct ZTE) |
|---|---|---|
| DHCP client on `ether1` | bound | bound |
| WAN address | `192.168.31.49/24` | `10.186.49.203/29` (connected network `10.186.49.200/29`) |
| Gateway and DHCP server | `192.168.31.1` | `10.186.49.204` |
| Dynamic DNS server | `192.168.31.1` | `192.168.254.1` |
| Lease | — | approximately 24 hours |
| Ethernet | 1 Gbps full duplex | 1 Gbps full duplex |
| Default route | via DHCP | via DHCP, active through `ether1` |
| NAT | masquerade via interface list `WAN` | unchanged |

- All eight internal VLAN routes were preserved. NAT, the DHCP client addressing policy and the
  routing configuration did not need modification.
- The WAN addressing is private and dynamically assigned. These values are **observations**,
  not hardcoded desired-state parameters. The managed `UPSTREAM-NETWORKS` entry reflects the
  current DHCP-assigned subnet and is maintained automatically by `wan-upstream-sync` (§8).
- The ZTE appears likely to operate in IP Passthrough mode; this was **not** independently
  confirmed, and the ZTE operating mode is not verified (U10).

Router-local connectivity after the migration:

| Test from `hex` | Result |
|---|---|
| WAN gateway | 5/5, average 0.914 ms |
| `192.168.254.1` | 5/5, average 0.888 ms |
| `1.1.1.1` | 5/5, average 31.954 ms |
| `google.com` | 5/5, average 46.498 ms |
| NTP | synchronized |

## 4. Initial upstream isolation gap (blocks 84.5–84.7, owner-reported)

From the MacBook on `Zeon-Management` (`10.69.99.101`) directly after the migration: gateway
ICMP, Internet ICMP, DNS through `hex` and HTTPS (HTTP/2 301) passed — and the upstream
devices were reachable: `192.168.254.1` ICMP, `192.168.254.1` TCP 80 and 443, and
`10.186.49.204` ICMP.

Cause: the address list `UPSTREAM-NETWORKS` contained only `192.168.31.0/24`, the previous
Xiaomi upstream network. The isolation rule itself was still active and unchanged:

```routeros
chain=VLAN-FORWARD action=drop dst-address-list=UPSTREAM-NETWORKS in-interface-list=VLAN-LAN out-interface-list=WAN
```

The issue was an outdated address list after the upstream topology change, not a missing
firewall rule.

## 5. WAN security review (block 84.8, owner-reported)

Read-only review of the live `hex` configuration:

- IPv4 input: VLAN input dispatched to `VLAN-INPUT`; invalid dropped; established and related
  accepted; WAN DHCP client traffic permitted; ICMP permitted; default deny for the remaining
  non-VLAN traffic.
- Services: SSH and WinBox restricted to `10.69.99.0/24` and `10.69.50.11/32`; FTP, Telnet,
  HTTP and HTTPS administration, API and API-SSL disabled; DNS resolver traffic from WAN denied
  by the input policy.
- IPv6: forwarding disabled; router advertisements and redirects not accepted; input permits
  ICMPv6 and denies other traffic; forward denies all.
- No input firewall changes were necessary.

This was a **configuration review**, not an external penetration test or a WAN-side port
scan. The open review of accepted ICMP types and rate limiting on the `hex` input chain from
WAN remains open (`../TODO.md`).

## 6. Pre-change backups (blocks 85.1–85.2)

Created on `hex` before the isolation changes and copied to `network/hex/` (local only,
ignored by Git, mode 600; sizes and SHA-256 **verified** locally):

| File | Bytes | SHA-256 |
|---|---:|---|
| `hex-pre-wan-isolation-7.24.7.backup` | 49549 | `df373d4e3cfe501d63463e094bcad69477f616fcdfceeb21b1105f6f4b67741a` |
| `hex-pre-wan-isolation-7.24.7.rsc` (raw) | 19483 | `5cc8002a88dee496cebc8dca1cfcb303391d28f4cdc4b167fa52add3df353f43` |

- The binary backup was requested with AES-SHA256 encryption and an owner-supplied password;
  encryption was not inspected and decryption was not tested.
- Checksums were calculated locally only; a source-side checksum comparison and a restore were
  **not tested**.
- In sanitized form, the pre-WAN-isolation export is identical to `hex-vlan-ready-7.24.7.rsc`
  except for the export timestamp (**verified** in memory); no separate sanitized snapshot is
  kept.

## 7. ZTE upstream protection (blocks 85.3–85.4, owner-reported)

Applied:

```routeros
/ip firewall address-list add list=UPSTREAM-NETWORKS address=192.168.254.0/24 comment="ZTE upstream management network"
```

- The existing `192.168.31.0/24` entry was retained for rollback compatibility during the
  migration.
- The `/24` scope for the ZTE management network was chosen conservatively; the actual ZTE
  management subnet mask was not independently verified.
- The existing isolation rule was not modified.

| Test after the change | Result |
|---|---|
| Management → `192.168.254.1` ICMP | blocked |
| Management → `192.168.254.1` TCP 80 / 443 | timeout / timeout |
| Management → Internet ICMP | PASS |
| Management → `hex` DNS | PASS |
| Management → Internet HTTPS | PASS |
| `hex` → `192.168.254.1` ICMP | PASS, average 0.818 ms |

Update 2026-12-08: Management → `192.168.254.1` TCP 80/443 is now permitted by a narrow
exception (§13, AD-40). The table above is the historical result of 2026-12-06.

## 8. WAN subnet automation (blocks 85.5–85.11)

Objective: keep the actual DHCP-assigned connected WAN subnet in `UPSTREAM-NETWORKS`
automatically, without hardcoding the mobile operator's current network (AD-33).

Read-only preflight (owner-reported): the DHCP client `address` property returned
`10.186.49.203/29`; the dynamic address entry on `ether1` had `network=10.186.49.200`; DHCP
status `bound`; the existing isolation rule matches `UPSTREAM-NETWORKS`.

CIDR normalization test with an unused temporary list (owner-reported): RouterOS stored
`10.186.49.200/29` for the input below; the temporary entry was removed and its absence
verified.

```routeros
/ip firewall address-list add list=TEMP-CIDR-TEST address=10.186.49.203/29 comment="Temporary CIDR normalization test"
```

### Installed script

| Property | Value (verified in `hex-wan-ready-7.24.7.rsc`) |
|---|---|
| Name | `wan-upstream-sync` |
| Owner | `netadmin` |
| Policy | `read,write,test` |
| `dont-require-permissions` | `no` |
| Source (body) | [`../network/hex/desired/wan-upstream-sync.rsc`](../network/hex/desired/wan-upstream-sync.rsc) |
| Trigger | `script="/system script run wan-upstream-sync"` on the `ether1` DHCP client (`client1`) |
| Scheduler | none (event-driven only) |

`network/hex/desired/wan-upstream-sync.rsc` contains the **body** of the `/system script`
`source` property, exactly as tested. It is **not** a standalone installation or import
script and must **not** be loaded with `/import` as a RouterOS configuration. It is identical
to the owner-supplied tested source and to the source decoded from the sanitized export
(**verified**); RouterOS stores the installed body with an additional leading empty line and a
uniform 4-space indentation of every line (installation formatting, no functional difference
in RouterOS script syntax).

### Installation procedure

The tested installation (2026-12-06, block 85.6 and following) used the steps below in this
order. Each step was used in the test; the complete procedure as a **rebuild** (for example
after a reset) has **not** been tested.

Preconditions (check before step 1):

- Logged in over SSH as `netadmin` (the script owner is the creating user).
- Exactly one DHCP client exists on `ether1`: `/ip dhcp-client print detail`.
- The upstream isolation rule is active:
  `/ip firewall filter print detail where comment="FORWARD: isolate upstream networks"`.
- The static upstream protection entries `192.168.254.0/24` and `192.168.31.0/24` are present:
  `/ip firewall address-list print detail where list=UPSTREAM-NETWORKS`. No manual entry uses
  the ownership comment `AUTO: WAN DHCP network (ether1)`.
- No system script named `wan-upstream-sync` exists:
  `/system script print detail where name=wan-upstream-sync`. If one exists, **inspect it**
  (body, owner, policy, run-count) instead of adding another.

1. **Create** the system script. The body between the braces is exactly the content of
   `network/hex/desired/wan-upstream-sync.rsc`, indented by four spaces (the form used in the
   test, which produces the installed source with a leading empty line and 4-space
   indentation):

```routeros
/system script add name=wan-upstream-sync policy=read,write,test source={
    :local listName "UPSTREAM-NETWORKS"
    :local tag "AUTO: WAN DHCP network (ether1)"
    :local client [/ip dhcp-client find where interface=ether1]

    :if ([:len $client] != 1) do={
        :log error "WAN isolation: expected one DHCP client on ether1"
        :error "Unexpected DHCP client configuration"
    }

    :local managed [/ip firewall address-list find where list=$listName and comment=$tag]

    :if ([/ip dhcp-client get $client status] = "bound") do={
        :local cidr [/ip dhcp-client get $client address]

        :if ([:len $cidr] = 0) do={
            :log error "WAN isolation: empty DHCP address"
            :error "Empty DHCP address"
        }

        :local current [/ip address find where interface=ether1 and address=$cidr and dynamic=yes]

        :if ([:len $current] != 1) do={
            :log error "WAN isolation: DHCP address not found on ether1"
            :error "Unexpected WAN address state"
        }

        :local network [/ip address get $current network]
        :local prefix [:pick $cidr [:find $cidr "/"] [:len $cidr]]
        :local subnet ($network . $prefix)

        :local matching [/ip firewall address-list find where list=$listName and comment=$tag and address=$subnet]

        :if ([:len $matching] = 0) do={
            /ip firewall address-list add list=$listName address=$subnet comment=$tag
            :log info ("WAN isolation: added " . $subnet)
        }

        :foreach entry in=$managed do={
            :if ([/ip firewall address-list get $entry address] != $subnet) do={
                /ip firewall address-list remove $entry
                :log info "WAN isolation: removed obsolete subnet"
            }
        }
    } else={
        :log warning "WAN isolation: DHCP not bound; retaining last known subnet"
    }
}
```

2. **Inspect** it and verify owner `netadmin`, policy `read,write,test`,
   `dont-require-permissions=no` and the body:

   ```routeros
   /system script print detail where name=wan-upstream-sync
   ```

3. **Execute** it manually:

   ```routeros
   /system script run wan-upstream-sync
   ```

4. **Verify** the resulting address list (exactly one managed entry for the current WAN subnet;
   static entries unchanged) and the log (`WAN isolation: added …`):

   ```routeros
   /ip firewall address-list print detail where list=UPSTREAM-NETWORKS
   /log print where topics~"script"
   :put [/system script get [find where name=wan-upstream-sync] run-count]
   ```

5. **Attach** the DHCP event handler:

   ```routeros
   /ip dhcp-client set [find where interface=ether1] script="/system script run wan-upstream-sync"
   :put [/ip dhcp-client get [find where interface=ether1] script]
   ```

6. **Validate automatic execution**: `run-count` increases on a DHCP client event. In the test
   this was shown by disabling and re-enabling the DHCP client (interrupts Internet access) and
   by a reboot (§9, checks 5, 6 and 8); an unchanged lease renewal produced no event. Do this
   only in a maintenance window.

The body file itself must not be loaded with `/import`. Do not modify the body when
installing; changes to the script require a reviewed update of the desired file.

### Behavior

- Exactly one DHCP client on `ether1` is required; otherwise an error is logged and the script
  stops.
- When the DHCP client is `bound`, the script derives the subnet from the dynamic `ether1`
  address entry (`network` plus the prefix of the DHCP address) and adds it to
  `UPSTREAM-NETWORKS` with the ownership comment `AUTO: WAN DHCP network (ether1)` if no
  managed entry for that subnet exists.
- On a changed subnet it **adds the current subnet before removing** obsolete managed entries.
- Only entries in `UPSTREAM-NETWORKS` with exactly the ownership comment are managed. The
  static ZTE (`192.168.254.0/24`) and legacy Xiaomi (`192.168.31.0/24`) entries are never
  modified.
- When the DHCP client is not bound, the last known subnet is **intentionally retained** and a
  warning is logged.
- The generated address-list entries are persistent RouterOS configuration entries
  (`dynamic=no`); their contents are determined automatically from the DHCP-assigned address.
  They are not RouterOS dynamic address-list entries.

### Known shortcomings (reported, script not changed)

- Tested idempotency assumes the observed normal state. The script does not deduplicate several
  identical managed entries: if two managed entries for the current subnet existed, both would
  be kept.
- Between a new lease being applied and the script run there may be a short window in which a
  new WAN subnet is not yet in the list. Race-free or fail-closed behavior during a DHCP
  transition is not proven.
- An error branch (no or several DHCP clients, empty address, address not found) stops the
  script and only logs an error; the list stays as it was. There is no alerting.
- No fallback scheduler; the script runs only on DHCP client events and manual invocation.
- `ether1` and the ownership comment are hardcoded. A manually created entry with the same
  comment would be treated as managed and could be removed.
- Only the connected WAN subnet and the static entries are protected. Other operator-internal
  or private destinations reachable via the WAN are not covered by `UPSTREAM-NETWORKS`.

## 9. Automation acceptance (blocks 85.8–85.16, owner-reported)

| # | Check | Result |
|---|---|---|
| 1 | Initial manual run | `10.186.49.200/29` created with comment `AUTO: WAN DHCP network (ether1)`, created 2026-12-06 15:17:28; `run-count=1`; both static entries unchanged |
| 2 | Idempotency | two further manual runs; `run-count=3`; exactly three list entries; creation timestamp unchanged; only one "added" log entry |
| 3 | Management firewall validation | ZTE and WAN gateway ICMP blocked; Internet ICMP, DNS and HTTPS operational |
| 4 | DHCP renew | lease renewed to about 24 hours; address and gateway unchanged; `run-count` stayed 3 (no event observed for this unchanged renewal); Internet operational |
| 5 | DHCP loss (`/ip dhcp-client disable [find where interface=ether1]`) | status `stopped`; `run-count=4`; last known subnet preserved; warning "WAN isolation: DHCP not bound; retaining last known subnet"; static entries unchanged |
| 6 | DHCP reacquisition (`/ip dhcp-client enable [find where interface=ether1]`) | status `bound`; same address and subnet; `run-count=5`; entries unchanged; Internet restored; no execution or permission errors |
| 7 | Obsolete subnet cleanup (synthetic managed entry `192.0.2.0/24`, then manual run) | synthetic entry removed; current WAN entry and both static entries retained; `run-count=6`; log "WAN isolation: removed obsolete subnet"; Internet operational |
| 8 | Reboot persistence | RouterOS 7.24.7 long-term, uptime 42 s at check; DHCP bound automatically; event handler persisted; `run-count=1` after reboot before any manual run; all three entries preserved; correct active default route; no script errors and no script log messages (consistent with the no-change branch); `1.1.1.1` 5/5 (average 28.211 ms); `openwrt.org` 3/3 with DNS resolution; NTP clock adjustment observed |
| 9 | Post-reboot VLAN acceptance | §10 |

All nine planned automation checks passed. Checks 5 and 6 interrupt Internet access and are
acceptance tests, not routine troubleshooting steps.

Limitations:

- An actual change to a different operator-assigned WAN subnet was **not tested**; check 7
  tested cleanup of an obsolete entry only.
- Adding a replacement subnet and removing the formerly current subnet were not tested together
  during a real lease transition.
- No proof of race-free or fail-closed behavior during a DHCP transition.
- No additional fallback scheduler.
- Script error branches were not deliberately induced.

## 10. Post-reboot VLAN acceptance (blocks 85.17–85.21, owner-reported, 2026-12-06)

"Upstream isolation" for Work, Home, Guest and Lab means: ICMP to `192.168.254.1`, ICMP to
`10.186.49.204`, and TCP 80 and 443 to `192.168.254.1` — all blocked.

| VLAN | Client | Gateway | Internet ICMP | DNS / HTTPS | Upstream isolation | SSH to `hex`, `hap`, `xiaomi_02`, `infra_node` |
|---|---|---|---|---|---|---|
| 99 Management | MacBook `10.69.99.101` | `hex` ICMP PASS | 3/3, average 39.776 ms | PASS (DNS 6 ms) / HTTP/2 301 | ZTE management and WAN gateway ICMP blocked | `infra_node` TCP 22 connected (other SSH targets not part of this test) |
| 10 Work | MacBook `10.69.10.100` | PASS, average 5.413 ms | PASS, average 56.316 ms | PASS / PASS | PASS | timeout |
| 20 Home | MacBook `10.69.20.100` | PASS, average 6.220 ms | PASS, average 36.750 ms | PASS / PASS | PASS | timeout |
| 40 Guest | MacBook `10.69.40.199` | PASS, average 4.456 ms | PASS, average 37.857 ms | PASS / PASS | PASS | timeout |
| 60 Lab | MacBook `10.69.60.196` | PASS, average 26.012 ms | PASS, average 28.003 ms | PASS / PASS | PASS | timeout |
| 30 IoT | MacBook `10.69.30.100` | PASS, average 3.191 ms | 100% loss (expected) | DNS via `hex` PASS / HTTPS timeout (expected) | both upstream ICMP blocked; ZTE TCP 80/443 timeout | timeout |

Management VLAN 99 additionally: `hap` `10.69.99.2`, `xiaomi_02` `10.69.99.4` and `infra_node`
`10.69.50.11` ICMP PASS; `infra_node` TCP 22 connected. IoT NTP permission is confirmed by the
existing configuration only, not practically tested.

**Infrastructure VLAN 50** — tested directly on `infra_node` (interface `enp2s0f0`, static
`10.69.50.11/24`, static default route `10.69.50.1`):

| Test | Result |
|---|---|
| Gateway ICMP | 3/3, average 0.309 ms |
| Internet ICMP | 3/3, average 24.383 ms |
| DNS resolution | PASS |
| HTTPS | HTTP/2 301 |
| Upstream ICMP (`192.168.254.1`, `10.186.49.204`) | 100% loss (both) |
| TCP `192.168.254.1:80` / `:443` | TIMEOUT / TIMEOUT |
| TCP `github.com:22` | TIMEOUT |
| TCP `github.com:443` | CONNECTED |

Netcat is not installed and no packages were added; the TCP checks used Bash `/dev/tcp` with
`timeout`. The GitHub results are **TCP connectivity only**; SSH authentication over TCP 443
was not tested from Infrastructure (`architecture.md` §3.7).

**Compute VLAN 70** — configuration validation only (owner-reported):

- `vlan70-compute` running, gateway `10.69.70.1/24`; DHCP server `dhcp70-compute`, lease 1 day,
  pool `10.69.70.100–10.69.70.199`, DHCP gateway and DNS `10.69.70.1`; `NET-COMPUTE`
  `10.69.70.0/24`; anti-spoof rule present; Internet TCP 80/443, UDP 123 and ICMP permissions
  present.
- Bridge: CPU tagged, `ether5` untagged, `ether5` PVID 70, `ingress-filtering=yes`,
  `frame-types=admit-only-untagged-and-priority-tagged`, hardware offload active.
- The first filtered DHCP network query returned no output; the complete DHCP network listing
  confirmed the expected entry.
- `ether5` link up at 10 Mbps full duplex; the link partner advertised 10 Mbps only. The owner
  confirmed that `compute_node` is physically connected to `ether5` and powered off. Standby
  NIC operation or Wake-on-LAN is a plausible explanation for the low speed, **not** a
  verified cause.
- Practical Compute acceptance (DHCP, Internet policy, isolation, GitHub connectivity) remains
  **pending** until `compute_node` is powered on.

Overall limitations:

- Seven VLANs passed their planned practical checks; Compute passed configuration validation
  only.
- Not a complete inter-VLAN firewall matrix and not an all-protocol validation.
- Guest peer isolation was not retested as part of this migration.
- NTP from client VLANs, real Compute traffic and an external WAN-side port scan were not
  tested.
- GlobalProtect (roadmap step 9) was not tested after the migration.
- Intermittent Wi-Fi latency spikes remain observed; their root cause is not established.

## 11. Final backups and the `hex-wan-ready` baseline (blocks 86.1–86.5)

| File | Location | Created on `hex` | Bytes | SHA-256 |
|---|---|---|---:|---|
| `hex-wan-ready-7.24.7.backup` | `network/hex/` (local only) | 2026-12-06 15:39:34 | 52039 | `0b1e8a19be3eed1a37a48a7a730c84878f1eb2a963f9a5aade4638cf476c9b9f` |
| `hex-wan-ready-7.24.7.rsc` (raw) | `network/hex/` (local only) | 2026-12-06 15:39:16 | 22148 | `7ce7856dd9be275a5a83e72189dd36a78472f8a7864e245530a93476fa7a78c3` |
| `hex-wan-ready-7.24.7.rsc` (sanitized) | `network/hex/observed/` | — | — | `afc122703154de0f9e14c1d5a59e6af30ef639bdc20a6fbe5f0628b0e050a334` |

- Sizes, SHA-256, mode 600 and Git exclusion of the raw files are **verified** locally. The
  sanitized snapshot was generated by the owner with `scripts/sanitize_rsc.py`; it equals the
  sanitizer output for the raw export and passes `--check` (**verified**). It is the current
  observed baseline for `hex`.
- AES-SHA256 encryption was specified in the owner-facing backup procedure; actual execution
  parameters and encryption were not independently verified. Decryption and restore were **not
  tested**; source-side checksum verification was not performed.

Sanitized diff against `hex-vlan-ready-7.24.7.rsc` (**verified**, matches the owner's review):

| Area | Difference |
|---|---|
| Header | export timestamp |
| `/system script` | `wan-upstream-sync` added (§8) |
| `/ip dhcp-client` | `script="/system script run wan-upstream-sync"` on `client1` (`ether1`) |
| `/ip firewall address-list` | `192.168.254.0/24` "ZTE upstream management network" (static); `10.186.49.200/29` "AUTO: WAN DHCP network (ether1)" (managed by the script) |
| Firewall rules, VLANs, NAT | unchanged |

No other differences. The observed WAN subnet in the snapshot is an observation, not a
hardcoded desired-state setting. The historical `hex-vlan-ready-7.24.7.rsc` snapshot is
unchanged; the `hap` baseline remains `hap-zeon-ready-7.24.7.rsc`; no `hap` or `xiaomi_02`
baseline was regenerated.

## 12. Remaining work

- M8d: `xiaomi_01` on OpenWrt and the AD-16 target topology (roadmap step 7); M8e; M8 final
  acceptance.
- Verify the ZTE operating mode, the ZTE management subnet mask, operator-side NAT and public
  IPv4 availability (U10).
- Validate `wan-upstream-sync` during a real WAN subnet change; decide whether error branches
  must be tested deliberately.
- Decide when the legacy `192.168.31.0/24` entry can be removed from `UPSTREAM-NETWORKS`
  (retained for rollback compatibility; owner decision).
- Practical Compute acceptance when `compute_node` is powered on.
- NTP from client VLANs; Guest peer isolation retest; GlobalProtect and performance (roadmap
  step 9); external WAN-side port scan, if required.
- Review of ICMP accepted on the `hex` input chain from WAN.
- Household client status and re-addressing (U15; not reported).
- Restore tests for the new backups.
- Update 2026-12-08: ZTE management access (§13) and the performance investigation (§14)
  are recorded; their follow-ups are tracked in `../TODO.md` ("Network follow-ups").

## 13. Permanent ZTE management access (2026-12-08)

Owner-deployed on `hex` on 2026-12-08 (I19, AD-40). It is a narrow exception to the upstream
isolation of AD-33: Management VLAN only (ingress `vlan99-management`, source
`10.69.99.0/24`), a single destination host (`192.168.254.1`), TCP 80 and 443 only, toward
the `WAN` interface list. ICMP and every other address in `192.168.254.0/24` stay blocked by
`FORWARD: isolate upstream networks`, and every other VLAN stays isolated from the ZTE.

ZTE administration URL: `http://192.168.254.1` (from a Management client). The ZTE
administrator credentials are kept outside the repository.

**Deployed rule** (properties as reported):

```routeros
chain=VLAN-FORWARD action=accept protocol=tcp src-address=10.69.99.0/24
dst-address=192.168.254.1 in-interface=vlan99-management out-interface-list=WAN
dst-port=80,443 comment="Management: ZTE Web UI"
```

**Required position** in `VLAN-FORWARD` (deployed order):

1. `FORWARD: drop invalid`
2. `FORWARD: validate source network`
3. `Management: ZTE Web UI`
4. `FORWARD: isolate upstream networks`
5. `FORWARD: allow established and related`

Invariant: the exception stays **after** source validation (so only genuine Management
sources reach it) and **before** upstream isolation (otherwise the isolation rule drops the
traffic). It sits before the established/related rule because new connections must be
accepted before the upstream drop; replies still pass the established/related rule.

**Owner-executed command** (2026-12-08, on `hex` over Management SSH; verbatim):

```routeros
/ip firewall filter add chain=VLAN-FORWARD action=accept protocol=tcp src-address=10.69.99.0/24 dst-address=192.168.254.1 in-interface=vlan99-management out-interface-list=WAN dst-port=80,443 comment="Management: ZTE Web UI" place-before=[find where chain="VLAN-FORWARD" and comment="FORWARD: isolate upstream networks"]
```

**Repository reproduction procedure** (documentation only, **not tested**; for re-adding the
rule after a restore or rebuild, with owner approval). It wraps the executed command in a
duplicate check. Check for an existing rule first:

```routeros
/ip firewall filter print count-only where chain=VLAN-FORWARD comment="Management: ZTE Web UI"
```

Add only if the count is `0` (same parameters as the executed command; inside `do={}` the
`find` needs the full menu path):

```routeros
:if ([:len [/ip firewall filter find where chain="VLAN-FORWARD" and comment="Management: ZTE Web UI"]] = 0) do={
  /ip firewall filter add chain=VLAN-FORWARD action=accept protocol=tcp \
    src-address=10.69.99.0/24 dst-address=192.168.254.1 \
    in-interface=vlan99-management out-interface-list=WAN dst-port=80,443 \
    comment="Management: ZTE Web UI" \
    place-before=[/ip firewall filter find where chain="VLAN-FORWARD" and comment="FORWARD: isolate upstream networks"]
}
```

Ordering verification (repository procedure, not run from the repository; expected: the five
comments above in this order at the top of the chain, exactly one `Management: ZTE Web UI`):

```routeros
:foreach r in=[/ip firewall filter find where chain=VLAN-FORWARD] do={ :put [/ip firewall filter get $r comment] }
/ip firewall filter print stats where chain=VLAN-FORWARD comment="Management: ZTE Web UI"
```

Rollback (repository procedure, not tested; removes only this exception; upstream isolation
then blocks the ZTE again):

```routeros
/ip firewall filter remove [find where chain=VLAN-FORWARD comment="Management: ZTE Web UI"]
/ip firewall filter print count-only where chain=VLAN-FORWARD comment="Management: ZTE Web UI"
```

Expected count after rollback: `0`.

**Verification (owner, 2026-12-08) — directly tested:**

- Management VLAN: HTTP Web UI reachable and administrator login successful; `curl` returned
  HTTP 302 redirect to `/index.html`.
- Home VLAN: TCP 80 to `192.168.254.1` timed out (as expected).
- Rule counters showed matching traffic.
- `FORWARD: isolate upstream networks` remains present and active.

**Not independently tested:** HTTPS (TCP 443) to the ZTE; ICMP to the ZTE (expected
blocked); isolation of the other VLANs (Work, IoT, Guest, Infrastructure, Lab, Compute) from
the ZTE; the complete inter-VLAN security matrix. These follow from the configured policy;
they were not retested after the change.

No new `hex` export or backup was taken; the running configuration differs from
`hex-wan-ready-7.24.7` (`architecture.md` §3.12).

## 14. Internet performance diagnostics (2026-12-08)

Initial investigation by the owner; all values owner-reported. Labels: **observed**
(measured), **hypothesis** (not established), **not tested**.

### 14.1 Throughput

Historical download speed (before the current period): approximately 600 Mbps
(owner-reported, `inventory.yaml`).

2026-12-07, Wi-Fi (`xiaomi-openwrt-migration.md` §28.7):

| Network | Download Mbps | Upload Mbps |
|---|---:|---:|
| Zeon-Home | 243 | 7.14 |
| Zeon-Guest | 207 | 6.07 |
| Zeon-Work | 228 | 7.55 |

Under upload load on Wi-Fi, latency exceeded two seconds on 2026-12-07 (owner-reported).

2026-12-08, MacBook on Wi-Fi: download 326.24 Mbps, upload 21.10 Mbps; idle latency 27 ms,
loaded download latency 214 ms, loaded upload latency 357 ms.

2026-12-08, wired `infra_node` (`hex` `ether4`), Ookla Speedtest CLI against Play Warszawa,
server ID 37249 (`infra-node.md` §15):

| Test | Download Mbps | Upload Mbps | Idle RTT ms | Loaded DL RTT ms | Loaded UL RTT ms |
|---|---:|---:|---:|---:|---:|
| 1 | 259.72 | 21.41 | 24.99 | 191.17 | 438.16 |
| 2 | 274.14 | 22.15 | 24.87 | 221.44 | 418.95 |
| 3 | 293.33 | 19.44 | 24.96 | 228.96 | 406.88 |

Mean wired download 275.73 Mbps, mean wired upload 21.00 Mbps. Reproduction (only with a
temporary, authorized TCP 8080 exception, `infra-node.md` §15):

```bash
speedtest --server-id=37249
```

The wired loaded latency of 2026-12-08 (about 190–440 ms) is distinct from the earlier Wi-Fi
observation (above two seconds under upload load, 2026-12-07); the measurements were taken on
different days, media and clients.

### 14.2 `hex`

- `ether1` (WAN): link OK, auto-negotiation completed, 1 Gbps full duplex.
- FastTrack remains disabled.
- CPU sampled about once per second during the third wired test:

  ```routeros
  :for i from=1 to=60 do={ :put ("Time: " . [/system clock get time]); /system resource cpu print without-paging; :delay 1s }
  ```

  Observed: CPU0 peak 67%, CPU1 peak 54%, peak simultaneous average 57.5%; most load was IRQ
  processing; idle about 0–3%; no sampled core reached saturation.

No CPU saturation was observed at about 293 Mbps download. This does not establish routing
capacity at 600 Mbps or more, and one-second sampling does not conclusively exclude every
`hex` forwarding bottleneck (e.g. short bursts, queueing). Ethernet error counters and queue
configuration were not fully evaluated. No FastTrack, routing, queue or firewall change is
made on the basis of these results.

### 14.3 Latency (sequential, not simultaneous)

| Path | Packets | Loss | Min / avg / max RTT ms |
|---|---:|---:|---|
| ZTE → `1.1.1.1` | 4 | 0% | 19.072 / 27.460 / 35.246 |
| MacBook (Wi-Fi) → `1.1.1.1` | 20 | 0% | 24.562 / 55.679 / 164.877 |
| MacBook (Wi-Fi) → `hex` `10.69.99.1` | 20 | 0% | 5.924 / 17.601 / 85.674 |

Local latency spikes (MacBook → `hex`) occur independently of the mobile WAN; their cause is
not established. Substantial loaded latency was observed on both wired and wireless clients,
consistent with bufferbloat; its **location and mechanism are not established** (ZTE/mobile
network, `hex` queueing or Wi-Fi are not distinguished).

### 14.4 ZTE radio baseline (2026-12-08, about 18:07 local time)

| Item | Value |
|---|---|
| Device | ZTE MC889 |
| Operator | Play |
| Firmware | `BD_LIVEWIREUKMC889V1.0.0B07` |
| Network | 5G |
| Band | n78 |
| NR-ARFCN | 639072 |
| Frequency | 3586.08 MHz |
| Signal strength | −93 dBm |
| SINR | 4.5 dB |
| PCI | 73 |
| Cell ID | 82375735 |
| CA status | No CA |
| LTE metrics | absent |

- SA operation is suspected, not confirmed. The exact meaning of the displayed signal
  strength and CA status is not independently established.
- Band and cell locks were inspected, not changed.
- The nearby Play base station WRO1313 has no listed n78 service (owner's investigation); the
  more distant WRO3064 has n78. The physical serving cell is **not** confirmed.
- An earlier owner experiment with forced selection of a distant cell gave about 15% higher
  download but 7–10 times lower upload. **Automatic network selection is retained.**
- Hypotheses (not established): weather-related propagation changes, obstruction,
  interference, cell selection, base station utilization.

### 14.5 Conclusion

The initial Internet performance investigation is complete:

- No WAN Ethernet negotiation bottleneck was identified.
- No sampled CPU saturation on `hex` at the tested throughput.
- Based on the available sequential measurements, Wi-Fi is unlikely to be the primary
  throughput limitation.
- Local network latency variability remains unresolved.
- Mobile radio conditions and operator capacity are the leading suspects, **not** proven root
  causes.
- Not performed: direct throughput testing on the ZTE or bypassing `hex`; full evaluation of
  Ethernet error counters and queue configuration.
- Not all network equipment limitations have been conclusively excluded.

Follow-ups: `../TODO.md` ("Network follow-ups").
