# wroclaw_01 — Bootstrap history

Configuration snapshots in chronological order of stages. Export timestamps taken before NTP
was configured are probably unreliable (see architecture D4).

All files are in `network/<device>/observed/` (sanitized). Raw exports and binary backups with
the same base names exist only locally.

## hap

| Snapshot | RouterOS | Stage | Notable differences to previous |
|---|---|---|---|
| `hap-initial.rsc` | 7.21.3 | factory defaults | default config: router mode, `192.168.88.1/24`, DHCP server, masquerade, factory SSID |
| `hap-bootstrap.rsc` | 7.21.3 | bridged AP | IP `192.168.88.2/24`, DHCP server/client and masquerade disabled, SSID `Homelab` with WPA2-PSK profile, identity `hap` |
| `hap-pre-upgrade.rsc` | 7.21.3 | before update | IPv6 settings, default route and DNS via `hex`, NTP, time zone, long-term channel, IPv6 FastTrack disabled; export notes that IPv6 RA setting needs a reboot |
| `hap-baseline-7.24.7.rsc` | 7.24.7 | pre-hardening baseline | after update and reboot; content equal to pre-upgrade apart from version-related formatting |
| `hap-hardened-7.24.7.rsc` | 7.24.7 | hardened baseline | after hardening I1–I8 (2026-12-03): defconf DHCP, pool, NAT and `router.lan` removed; FastTrack disabled; `ip-forward=no`, `send-redirects=no`; services, SSH policy, bandwidth server and disk sharing as on `hex` (see `architecture.md` §3.8) |
| `hap-recovery-ready-7.24.7.rsc` | 7.24.7 | recovery-ready baseline | after I9 (2026-12-05): `ether1` added to `bridge` (comment `Uplink to hex`) and removed from the `WAN` list; uplink now `hex ether3 ↔ hap ether1` (see `architecture.md` §3.9) |
| `hap-vlan-ready-7.24.7.rsc` | 7.24.7 | VLAN-ready baseline | after I12 (2026-12-05): VLAN filtering; trunk `ether1` (60, 99), Lab access ports and radios (PVID 60), Management virtual AP `wlan-mgmt` (PVID 99); Lab DHCP (`10.69.60.2`), Management `10.69.99.2`; SSID `Homelab` → `Lab`, visible `Management`; VLAN input firewall; `available-from`, MAC and neighbor restrictions; bootstrap addressing removed (see `architecture.md` §3.10, `vlan-migration.md`) |
| `hap-zeon-ready-7.24.7.rsc` | 7.24.7 | previous baseline | after I14 (2026-12-06): SSIDs `wlan1`, `wlan2` `Lab` → `Zeon-Lab` and `wlan-mgmt` `Management` → `Zeon-Management` (AD-27); no other exported changes (Management password change not visible in exports); post-Failsafe-test export identical in sanitized form except the timestamp, not tracked (§3.11 of `architecture.md`) |
| `hap-2026-12-09.rsc` | 7.24.7 | **current baseline** | 2026-12-09: `dhcp60-lab` enabled (Lab DHCP restored after the `xiaomi_01` provisioning, I17); identical block, listed later in the export; no other changes apart from the timestamp (§3.13 of `architecture.md`) |

## hex

| Snapshot | RouterOS | Stage | Notable differences to previous |
|---|---|---|---|
| `hex-bootstrap.rsc` | 7.21.5 | bootstrap router | default router config, identity `hex`; FastTrack enabled; no isolation rule, no IPv6 settings |
| `hex-pre-upgrade.rsc` | 7.21.5 | before update | FastTrack (IPv4/IPv6) disabled, NTP, time zone, long-term channel; **no isolation rule and no IPv6 settings** |
| `hex-baseline.rsc` | 7.24.7 | after update | isolation rule and IPv6 settings present |
| `hex-baseline-7.24.7.rsc` | 7.24.7 | pre-hardening baseline | identical to `hex-baseline.rsc` apart from export time |
| `hex-hardened-7.24.7.rsc` | 7.24.7 | hardened baseline | after hardening I1–I7 (2026-12-03): FTP, Telnet, HTTP, API, API-SSL and reverse-proxy disabled; SSH `password-authentication=no`, `strong-crypto=yes`; bandwidth server and automatic SMB/media sharing disabled (see `architecture.md` §3.8) |
| `hex-recovery-ready-7.24.7.rsc` | 7.24.7 | recovery-ready baseline | after I10 (2026-12-05): static DHCP lease `192.168.88.254` for `infra_node` (client identifier and MAC redacted); I11 recovery SSH key not visible in exports (see `architecture.md` §3.9) |
| `hex-vlan-ready-7.24.7.rsc` | 7.24.7 | VLAN-ready baseline | after I12 (2026-12-05): VLAN filtering; eight VLAN interfaces (VLANs 10, 20, 30, 40, 50, 60, 70, 99) with gateways `.1`; seven DHCP servers (VLANs 10, 20, 30, 40, 50, 70, 99; none for Lab VLAN 60, served by `hap`); VLAN firewall chains with default deny and upstream block; `available-from`, MAC and neighbor restrictions; bootstrap addressing, DHCP, lease and isolation rule removed; `router.lan` static DNS entry still present (see `architecture.md` §3.10, `vlan-migration.md`) |
| `hex-wan-ready-7.24.7.rsc` | 7.24.7 | previous baseline | after I15 (2026-12-06): direct ZTE WAN on `ether1`; `/system script` `wan-upstream-sync` and the `ether1` DHCP client event handler; `UPSTREAM-NETWORKS` entries `192.168.254.0/24` (static, ZTE management) and the managed WAN subnet (observed `10.186.49.200/29`) (AD-33); firewall rules, VLANs and NAT unchanged. The local pre-change export `hex-pre-wan-isolation-7.24.7.rsc` is identical to `hex-vlan-ready` in sanitized form except the timestamp, not tracked |
| `hex-2026-12-09.rsc` | 7.24.7 | **current baseline** | 2026-12-09: `/ip dns` `servers=10.69.50.11` (AdGuard Home relay, I18); `VLAN-FORWARD` rule `Management: ZTE Web UI` before upstream isolation (I19, AD-40); managed WAN subnet entry now `10.214.0.160/28` (DHCP observation; already observed 2026-12-08 during the WAN diagnostics, entry created 2026-12-08 03:12:50); no temporary Speedtest rules (§3.13 of `architecture.md`) |

## Operational lessons

### L1 — Settings lost during the hex update

During the `hex` firmware update some configuration changes disappeared after reboot. Safe Mode
rollback was suspected but not confirmed. The `hex-pre-upgrade` snapshot already lacks the
isolation rule and IPv6 settings, which is consistent with those changes having been reverted
(or never committed) before the export. The settings were restored and their persistence was
verified with a normal reboot.

Lessons:

- Leave Safe Mode explicitly (commit) before rebooting or updating; a lost or reset session
  reverts uncommitted changes.
- Export the configuration and compare it with the expected state **before** an update and
  **after** each reboot.
- Validate persistence after every reboot and firmware update as part of the change checklist.

### L2 — Return traffic and the isolation rule

Temporary WinBox access to `hap` through the Xiaomi network (destination NAT on `hex`) did not
work at first: the bootstrap isolation rule dropped the return traffic towards
`192.168.31.0/24`. A narrowly scoped exception fixed it. Any future exception for maintenance
access must account for return traffic and be removed afterwards. See `recovery.md`.

### L3 — Expected link speed

`hex ether2 ↔ hap ether2` (since 2026-12-05: `hex ether3 ↔ hap ether1`) negotiates 100 Mbps
full duplex because `hap` has Fast Ethernet ports. This is expected, not a fault.
