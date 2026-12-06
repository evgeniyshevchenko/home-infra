# wroclaw_01 — Maintenance access and recovery

Procedures here are documented for future use. Nothing in this file is active configuration.
Every use requires owner approval and must follow the change workflow in `/README.md`.

## Constraints

- The owner's MacBook has no Ethernet adapter; normal access is via the Management Wi-Fi
  (SSID `Zeon-Management` on `hap` and, since 2026-12-06, `xiaomi_02`; VLAN 99,
  `10.69.99.0/24`, DHCP from `hex`) since 2026-12-05 (renamed from `Management`, AD-27).
- Losing the Management Wi-Fi (e.g. a wireless or bridge change on `hap`, or a failure of the
  `hap` uplink or of `hex`) removes the normal path to both devices.
- Lenovo mini PCs (`infra_node`, `compute_node`) have Ethernet and can serve as a wired
  maintenance station or Netinstall host. `infra_node` is connected to `hex` `ether4`
  (access VLAN 50, static `10.69.50.11/24`) and has a local monitor and keyboard; its
  recovery readiness is **partial** (see below, U1).
- The temporary Lab isolation of 2026-12-05 (`hap` uplink disconnected, `dhcp60-lab`
  disabled) was reverted on 2026-12-06 (owner; actual sequence, which differs from the
  planned order, in `xiaomi-openwrt-migration.md` §8).

## Target management and recovery (approved, partly implemented)

In the target architecture (`target-architecture.md` §9), administrative access uses a
Management Wi-Fi on VLAN 99 (visible SSID, AD-23), broadcast by both Xiaomi access points
(5 GHz) and `hap` (2.4 GHz); in place on `hap` since 2026-12-05, Xiaomi pending.
WireGuard is deferred. Each Management SSID reaches `hex` only through its access
point's uplink and trunk, so it is **not** an independent recovery path for `hex` (for
example, `hap` with its uplink disconnected gives access to `hap` at most).

Physical recovery (AD-22, U1): `infra_node` is the Recovery Workstation, operated with a
directly connected monitor and keyboard and connected normally through `hex` `ether4`; there
is no dedicated recovery port and no hardware purchase is planned. Intended mechanisms:

1. SSH when IP connectivity remains available.
2. MAC-based management where explicitly authorized.
3. RouterOS Safe Mode during potentially disruptive changes (limits: Procedure A).
4. Netinstall and backup restoration as the last resort (Procedures D and E).

Recovery access is granted to `infra_node` as an authorized source only, not to the whole
Infrastructure VLAN, and its IP address alone is **not** sufficient authentication: recovery
access also requires cryptographic authentication (SSH keys) or equivalent device
credentials. Implemented on `hex` (2026-12-05, I12): SSH and WinBox from `infra_node` only
when the traffic arrives on `vlan50-infrastructure` from `10.69.50.11` (`INFRA-NODE`) and
matches `available-from`; SSH keys remain required. `hap` accepts administration only from
the Management VLAN, so direct recovery administration of `hap` from `infra_node` is
currently **not** permitted; how `hap` is recovered from `infra_node` is open (U1).

`ether4` is **not** inherently independent of bridge, VLAN or firewall configuration failures
on `hex` and does not guarantee recovery from every configuration failure. Netinstall may
require physically reconnecting the Recovery Workstation to the appropriate RouterBOOT boot
port of the target device (model-specific; see Procedure E); the exact device-specific
procedure is part of U1.

The exact recovery access policy, the procedure and its practical validation are unresolved
(U1 stays open until practically validated). The VLAN migration was carried out on
2026-12-05 with the partial readiness below, a staged temporary bootstrap VLAN and Safe Mode;
the tests below do not validate recovery from arbitrary misconfiguration.

## Recovery Workstation readiness (VLAN stage, 2026-12-05) — partial

Evidence per item: **output** = confirmed through device or command output supplied by the
owner; **owner** = owner-confirmed, output not supplied.

Bootstrap preparation (change record: `architecture.md` §3.6 I11):

- Local monitor and keyboard access to `infra_node`; local login and `sudo` work (owner).
- Dedicated Ed25519 recovery SSH key generated on `infra_node` (not copied from the MacBook),
  imported for `netadmin` on `hex` and `hap`; the MacBook administration key is kept. Each
  router lists two Ed25519 keys for `netadmin`, with matching key inventories (output).
  Temporary public key files were removed from both routers and the MacBook (owner).
- ICMP connectivity from `infra_node` to both routers and TCP 8291 (WinBox port) reachability
  on both, on the bootstrap LAN (output; port reachability only, not a WinBox login).
- Permissions of the recovery key and the SSH client configuration on `infra_node` (output).
- Static-address recovery without DHCP (owner, 2026-12-05, bootstrap stage): temporary
  `192.168.88.5/24` on `enp2s0f0` via a temporary `/etc/netplan/99-recovery-test.yaml`, DHCP
  disabled, no default gateway or DNS; SSH from the local console to `hex` and `hap`
  succeeded. The temporary file was removed, the original DHCP configuration restored and the
  bootstrap address `192.168.88.254` reassigned successfully.

After the VLAN migration (I12, details: `vlan-migration.md` §12):

- Local `infra_node` console access (owner).
- SSH from the local `infra_node` console to `hex` (`10.69.50.1`) with the recovery key
  (owner).
- TCP connectivity from `infra_node` to `hex` port 8291 (owner; reachability only, **not** a
  WinBox login).
- Management SSH and Management MAC-WinBox to both routers (owner).
- Safe Mode explicit rollback test, and an actual automatic Safe Mode rollback after the
  wireless connectivity loss caused by the hidden-SSID attempt (owner).

Evidence limits:

- Passphrase protection of the recovery private key is owner-reported, not independently
  verified.
- Host keys of `hex` and `hap` are recorded in `infra_node`'s `known_hosts`. A comparison of
  their fingerprints with the fingerprints displayed on the devices was not reported, so
  out-of-band host-key verification is not established.
- Recovery through `infra_node` depends on a functional `ether4`, VLAN 50, router CPU access
  and the relevant IP and firewall configuration; there is no independent dedicated recovery
  port. Successful SSH access does **not** prove that the recovery path survives VLAN, bridge,
  DHCP or firewall configuration mistakes.
- The static-address test without DHCP ran on the flat bootstrap LAN, where `infra_node`
  shared one Layer 2 segment with both routers. It does **not** establish recovery from VLAN
  or bridge configuration failures in the current architecture.
- Offline Management access to `hap` without `hex` DHCP (e.g. with the `hap` uplink
  disconnected) is **unverified**. A static Management client address is a potential
  recovery option, not a tested procedure.

Pending (U1 stays open):

- Practical recovery after a VLAN configuration failure (complete recovery from arbitrary
  bridge or VLAN misconfiguration is unverified).
- MAC-WinBox recovery from `infra_node` (not in `MGMT` today).
- Recovery when IP connectivity is unavailable in the VLAN architecture (e.g. a VLAN 50 or
  bridge failure on `hex`), incl. offline Management access to `hap`; DHCP-less static
  addressing was tested only at the bootstrap stage.
- Recovery administration of `hap` from `infra_node` (not permitted today; the old `hap`
  alias on `infra_node` is not migrated).
- Backup strategy for the recovery key; out-of-band host-key verification.
- Netinstall (Procedure E) and a restore test of a binary backup (Procedure D).

The tasks are tracked in `../TODO.md` (U1 and "Servers"); the restore test is tracked in the
root `/TODO.md` ("Backups"). This list only summarizes the readiness state.

Key revocation: each `netadmin` key can be revoked individually without removing the other
administration path; see the procedure after I11 in `architecture.md` §3.6. Never use
`/user ssh-keys remove [find where user=netadmin]`.

## Recovery points

Before any disruptive change: export plus binary backup on the device, copied off the device
(see `/docs/backup-and-recovery.md`). **No restore of any binary backup has been tested.**
AES-SHA256 encryption was explicitly requested by the owner for the `hardened`,
`recovery-ready` and `vlan-ready` backups; it has not been independently verified (backup
contents are never inspected). All earlier binary backups of this site were created with a
password (reported by the owner, 2026-12-03; not independently verified).

Which architecture each backup restores:

- **`*-vlan-ready-7.24.7` (current, 2026-12-05, after I12):** restores the current VLAN
  architecture on that router.
- **`*-recovery-ready-7.24.7` (previous, 2026-12-05, after I1–I11):** restores the previous
  flat bootstrap architecture (`192.168.88.0/24`). Returning to the bootstrap architecture is
  **not** a single-router restore: it requires coordinated recovery of both router
  configurations, the `infra_node` Netplan (bootstrap copy `/root/50-cloud-init.yaml.bootstrap`)
  and UFW rules, and the administrative addressing (SSH aliases, Wi-Fi).
- **`*-hardened-7.24.7` (2026-12-03):** bootstrap architecture before I9–I11; restoring it
  would also revert the `hap` uplink change (I9), the `infra_node` lease (I10) and probably the
  recovery SSH key (I11; restoration of user SSH keys from a backup is not verified).
- **`*-baseline-7.24.7` and earlier:** pre-hardening; restoring them would revert I1–I8 (see
  `architecture.md` §3.6).

Recovery point checksums (files in `network/<device>/`, local only). Checksums verify file
integrity only, not encryption or recoverability.

| File | Device | Collected | RouterOS | SHA-256 | Encryption requested | Encryption verified | Restore tested |
|---|---|---|---|---|---|---|---|
| `hex-hardened-7.24.7.backup` | `hex` | 2026-12-03 | 7.24.7 | `c993218a9056a10cee2b33e2e9abaa25a6d8b6c6200bce1bf9b71eb0e39ed37e` | AES-SHA256 | no | no |
| `hap-hardened-7.24.7.backup` | `hap` | 2026-12-03 | 7.24.7 | `979622d39cb8b476e4eac6b78e5d6e8f974c5fe27f672e93bdc623e3ace00923` | AES-SHA256 | no | no |
| `hex-recovery-ready-7.24.7.backup` (previous) | `hex` | 2026-12-05 | 7.24.7 | `9de4516496810ce72ccce0090a52fca8815c621afe42150ec0a44fabae28c67e` | AES-SHA256 | no | no |
| `hap-recovery-ready-7.24.7.backup` (previous) | `hap` | 2026-12-05 | 7.24.7 | `a2a351e8b679bd15e99b371cd61b79f920e00b00d3fb9ff36eff3a0c634dfb50` | AES-SHA256 | no | no |
| `hex-vlan-ready-7.24.7.backup` (current) | `hex` | 2026-12-05 | 7.24.7 | `56622e486e49c90797462e237108c14a7c409ac7c7dd4d934fd073a74f872d3b` | AES-SHA256 | no | no |
| `hap-vlan-ready-7.24.7.backup` (current) | `hap` | 2026-12-05 | 7.24.7 | `92565d19b4b36f2b4e621d60df91f4d84598f9838a83993357b5a0ced32a3058` | AES-SHA256 | no | no |

Verify before use, from the repository root:
`shasum -a 256 sites/wroclaw_01/network/{hex,hap}/*-{hardened,recovery-ready,vlan-ready}-7.24.7.backup`
(or `shasum -a 256 network/{hex,hap}/*-{hardened,recovery-ready,vlan-ready}-7.24.7.backup`
from `sites/wroclaw_01`). Sizes of the `vlan-ready` files: `vlan-migration.md` §2.

**`xiaomi_02` stock firmware backup** (2026-12-05, local only under
`~/Downloads/xiaomi_02/`, never in Git; details: `xiaomi-openwrt-migration.md` §6): 16
physical MTD partitions, three logical UBI volume exports and a direct UBI data backup,
taken after the SSH unlock (not pristine). Both `SHA256SUMS` manifests verified locally
(20/20 OK); `ubi1_0_data.bin` 25649152 bytes, SHA-256
`aeaae41720f0e9b410cb9dce1012896cc4d6f97e3a3b53f6d971966f629fe162`. Restore tested: **no**.

## `xiaomi_02` (OpenWrt) — recovery status: not recovery-ready

State 2026-12-06 (I13, I14): OpenWrt 25.12.6 configured as a Layer 2 access point; original
U-Boot retained; MTD layout changed from the stock firmware.

- No restore of the stock backup has been tested; the backup is not a pristine factory image
  and the UBI data backup was taken from a running filesystem.
- TFTP recovery has not been tested; no original vendor recovery image has been prepared.
- The original stock boot slot is **not** assumed recoverable after the sysupgrade.
- OpenWrt configuration backups exist locally (below, AD-31); **no restore has been tested**.
  A sysupgrade restore is not assumed to reinstate every service enable/disable state or
  extra package (`ip-bridge`); explicit restore steps are open. No sanitized snapshot exists.
- The only administrative path is key-based SSH to `10.69.99.4` from the Management VLAN
  (Dropbear bound to `br-trunk.99`, AD-29); HTTP/HTTPS is disabled. The temporary recovery LAN
  (`192.168.1.1/24`) has been removed and LAN1–LAN3 are administratively down, so a lost
  Management VLAN or trunk configuration has **no documented or tested recovery path**.
- Disruptive changes used a 180-second automatic rollback safeguard that was disarmed only
  after a new Management SSH session succeeded (owner, 2026-12-06); keep this method for
  future network changes on `xiaomi_02`.

`xiaomi_02` configuration backups (2026-12-06, local only in
`~/Downloads/xiaomi_02/config-backups/`, mode 600, never in Git; **sensitive**: PSKs,
password hashes, SSH host and HTTPS private keys). Checksums match the owner-supplied values
(verified locally); contents not inspected:

| File | Bytes | SHA-256 | Restore tested |
|---|---:|---|---|
| `xiaomi02-m8-final.tar.gz` (current, 2026-12-06 00:44:46 CET) | 9144 | `418822872b74093c724be91b0e29524209e6247a8fbc7b2299a5ee85d5763b78` | no |
| `xiaomi02-m8-packages.txt` (package list, not binaries) | 5535 | `eea3684ca00489c752abcf5c2a0f88cd222f1cf6e5dcc19f093e5d1827a7c1c9` | n/a |
| `xiaomi02-pre-reboot-v2.tar.gz` (previous) | 9276 | `9a7b972536f86e315c18748521c5891b00b6847af1a2501239ac9128bbef4457` | no |
| `xiaomi02-pre-reboot.tar.gz` (previous; lacks `99-l2-ap.conf`) | 9091 | `386820685d2fe8c961a7e0bfeff6a0f0a4eedb6723304a83a9165ee889668149` | no |

Further local files: `xiaomi02-installed-packages.txt` (identical to the final package list)
and `xiaomi02-hardening.tar.gz` (9463 bytes, SHA-256
`2c69353ce8348f7da2e467a9e93136ada5cc884690c3a3c8e23c403c08691026`; presumed intermediate
backup after initial SSH hardening and before VLAN configuration, based on the configuration
workflow; contents unverified; restore **not tested**; see `xiaomi-openwrt-migration.md` §23).

`xiaomi_02` must not be classified as recovery-ready until a recovery procedure (TFTP or
vendor recovery and OpenWrt configuration restore, incl. service states and packages) is
documented and tested. Tracked in `../TODO.md` (roadmap step 6).

The `hap` restoration after the temporary Lab isolation was performed on 2026-12-06 (owner),
not in the exact order of the planned five steps. Actual sequence
(`xiaomi-openwrt-migration.md` §8): `xiaomi_02` DHCP, DNS and RA disabled; `xiaomi_02` `lan2`
↔ `hap` `ether2` removed; `xiaomi_02` WAN connected to `hex` `ether2`; MacBook DHCP restored and
Management connectivity validated; `hap` `ether1` connected to `hex` `ether3`; `dhcp60-lab`
re-enabled; Lab and Management connectivity validated.

## Procedure A — RouterOS Safe Mode

Use for interactive changes over a session that might be cut off.

1. Enable Safe Mode (WinBox button or `Ctrl+X` in the terminal).
2. Apply the change and validate.
3. Leave Safe Mode explicitly to commit **before** any reboot or update.

Limits (verify against current MikroTik documentation for the RouterOS version in use):

- Safe Mode is *intended* to revert the changes made in that session when the router detects
  that the session was lost. Detection is not instant (it relies on session timeouts), so the
  device may stay in the changed state for a while.
- The amount of change history Safe Mode can hold is limited; exceeding it ends the
  protection. Keep Safe Mode changes small.
- It covers configuration changes made in that session only, not reboots, firmware or package
  updates, file operations, or changes made by other sessions and scripts.
- Changes that intentionally interrupt the session will be reverted.
- Do not rely on Safe Mode as the only rollback: a backup and a recovery path (Procedures C–E)
  are still required. See lesson L1 in `bootstrap-history.md`.

Tested on this site (2026-12-05, owner): an explicit Safe Mode rollback, and an actual
automatic rollback after hiding the Management SSID cut the wireless session (the SSID became
visible again and the MacBook reconnected; `vlan-migration.md` §9).

## Procedure B — Temporary WinBox access to hap via the home network

**Historical (bootstrap network only).** Used once during the `hap` firmware update; all rules
were removed afterwards and the removal was verified. It does not apply to the VLAN
architecture as written. Pattern (do not recreate without approval):

1. On `hex`, a temporary input rule allowing the maintenance source.
2. On `hex`, a temporary destination NAT rule: TCP port `18291` on the WAN side → `hap`
   `192.168.88.2:8291`.
3. A narrowly scoped forward exception for return traffic from `hap` to the maintenance host,
   placed **before** the bootstrap isolation rule (which otherwise drops traffic towards
   `192.168.31.0/24`).
4. Tag all three rules with a clear `comment` (e.g. `TEMP maintenance <date>`).
5. After the work: remove all three rules and verify with `/ip firewall filter print` and
   `/ip firewall nat print`.

Risks: exposes management on the home network while active; keep the window short and the
source address specific.

## Procedure C — Wired access via a Lenovo mini PC

**Historical record (bootstrap LAN, 2026-12-05, before the VLAN migration; kept as
recorded):** Connect a Lenovo mini PC to a free LAN port of `hex` (or to `hap`), obtain a DHCP
lease or set a static address in `192.168.88.0/24`, and use WinBox/SSH or MAC-WinBox. Useful
when Wi-Fi is unavailable. Partially tested on this site (2026-12-05, bootstrap LAN):
`infra_node` on `hex` `ether4` (address `192.168.88.254` from a static DHCP reservation, I10)
reached both devices by key-based SSH, including from its physical console, and reached
TCP 8291 (WinBox port) on both. MAC-WinBox and access after a configuration failure were
**not** tested. A static-address fallback without DHCP was tested separately the same day
(owner-confirmed: `192.168.88.5/24`, SSH to `hex` and `hap` from the local console; see
"Recovery Workstation readiness"). This record applies to the flat bootstrap network only and
is not evidence for the VLAN architecture.

**Current procedure (VLAN architecture, since 2026-12-05):** `infra_node` on `hex` `ether4`
(access VLAN 50, statically configured `10.69.50.11/24`) can reach `hex` at `10.69.50.1` by
key-based SSH and WinBox (TCP 22 and 8291; recovery exception, I12). Useful when the
Management Wi-Fi is unavailable but `hex` still forwards VLAN 50 to its CPU. Tested
(2026-12-05, owner): SSH from the local console to `hex` with the recovery key and TCP 8291
reachability.

Untested in the VLAN architecture: a WinBox login from `infra_node`, MAC-WinBox (`infra_node`
is not in `MGMT`), access to `hap` (not permitted from VLAN 50), a static Management client
address without `hex` DHCP, a static-address fallback on another port, access after a
configuration failure, and persistence of the recovery path after a router reboot.

## Procedure D — Restore from binary backup

Only onto the same device it was taken from. `/system backup load name=<file>` reboots the
device. Afterwards: export the configuration and compare with the expected snapshot; run the
connectivity checks below. Not yet tested on this site.

## Procedure E — Reset and Netinstall

Last resort when the device is unreachable or misconfigured:

1. Reset configuration (reset button) or reinstall RouterOS with Netinstall from a Lenovo mini
   PC connected by Ethernet (the Netinstall boot port differs per model; check it).
2. Install the same RouterOS version (7.24.7 long-term) and, for `hap`, the wireless package.
3. Restore the binary backup (Procedure D) or rebuild using the observed baseline
   (`*-vlan-ready-7.24.7.rsc`) as reference material. Sanitized exports are **not** directly
   deployable configuration scripts: they omit secrets, users and SSH keys and contain
   redaction placeholders. A rebuild requires re-entering secrets from the password manager,
   recreating `netadmin`, importing its SSH public key, disabling `admin`, and replacing
   redacted values (e.g. the bridge `admin-mac`) with appropriate device-specific values.

Not yet tested on this site. Exact reset and Netinstall steps per device must be verified
against MikroTik documentation before use.

## Post-recovery checks

- Identity, RouterOS version, update channel.
- Bridge `vlan-filtering=yes`, port frame types and PVIDs, bridge VLAN table as in the current
  `*-vlan-ready-7.24.7.rsc` snapshot.
- Firewall chains present in the expected order (`vlan-migration.md` §5, §6); upstream block
  for `192.168.31.0/24`; IPv6 settings (`forward=no`, RA and redirects disabled) and IPv6
  input/forward rules.
- Management hardening present: only SSH and WinBox enabled, with the expected
  `available-from`; SSH key login as `netadmin` works and SSH password authentication is
  disabled; `admin` disabled; MAC server `none`, MAC-WinBox and neighbor discovery on `MGMT`;
  bandwidth server and automatic SMB/media sharing disabled; on `hap`, IPv4 forwarding
  disabled and no NAT.
- DHCP from `hex` on Management and from `hap` on the Lab; DNS resolution, internet and
  HTTPS from a Management and a Lab client.
- Lab clients cannot reach administrative services or `192.168.31.1`.
- SSH from `infra_node` to `hex`.
- NTP synchronized.
- No temporary maintenance rules or bootstrap VLAN 1 entries left.
- Persistence after a normal reboot (for the final VLAN configuration not yet tested; tracked
  in `../TODO.md`).
