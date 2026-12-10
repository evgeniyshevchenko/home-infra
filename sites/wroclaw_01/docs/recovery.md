# wroclaw_01 — Maintenance access and recovery

Procedures here are documented for future use. Nothing in this file is active configuration.
Every use requires owner approval and must follow the change workflow in `/README.md`.

## Constraints

- The owner's MacBook has no Ethernet adapter; normal access is via the Management Wi-Fi
  (SSID `Zeon-Management` on `hap`, `xiaomi_02` since 2026-12-06 and `xiaomi_01` since
  2026-12-07; VLAN 99, `10.69.99.0/24`, DHCP from `hex`) since 2026-12-05 (renamed from
  `Management`, AD-27). Since the AD-16 cutover (2026-12-07, I17) `xiaomi_02` is reached only
  through the `xiaomi_01` trunk: a `xiaomi_01` trunk or bridge failure also cuts `xiaomi_02`
  and both Xiaomi Management SSIDs off from `hex`; `hap` (`ether3`) remains independent of the
  Xiaomi devices.
- Losing the Management Wi-Fi (e.g. a wireless or bridge change on `hap`, or a failure of the
  `hap` uplink or of `hex`) removes the normal path to both devices.
- Lenovo mini PCs (`infra_node`, `compute_node`) have Ethernet and can serve as a wired
  maintenance station or Netinstall host. `infra_node` is connected to `hex` `ether4`
  (access VLAN 50, static `10.69.50.11/24`) and has a local monitor and keyboard; its
  recovery readiness is **partial** (see below, U1).
- The temporary Lab isolation of 2026-12-05 (`hap` uplink disconnected, `dhcp60-lab`
  disabled) was reverted on 2026-12-06 (owner; actual sequence, which differs from the
  planned order, in `xiaomi-openwrt-migration.md` §8). The second isolation for the
  `xiaomi_01` provisioning (2026-12-06, I16) was fully reverted and verified on 2026-12-07
  (owner): recovery cable removed, `hap` `ether1` ↔ `hex` `ether3`, Management SSH to
  `10.69.99.2`, `dhcp60-lab` re-enabled, `Zeon-Lab` lease `10.69.60.199`.
- Since 2026-12-07 (I18, AD-39) the `hex` resolver forwards to AdGuard Home on `infra_node`
  (`10.69.50.11`). DNS for every VLAN that uses `hex`, including Management and `infra_node`
  itself, therefore depends on AdGuard Home unless the retained ZTE dynamic DNS server takes
  over (fallback **not tested**). If DNS fails, use Procedure H; IP-based SSH access to `hex`,
  `hap`, the Xiaomi APs and `infra_node` does not depend on DNS.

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

**Coverage (2026-12-10).** Backup artifacts exist for all five current infrastructure targets:
- `hex` and `hap`: 2026-12-09, below;
- `xiaomi_01`: 2026-12-07;
- `xiaomi_02`: 2026-12-10;
- AdGuard Home: 2026-12-10, Procedure H and `infra-node.md` §14.3.

No restore has been tested for any of them. The site is **not** recovery-tested or
disaster-recovery-ready. Retention policy and encrypted redundant storage are open (root
`/TODO.md` "Backups").

Before any disruptive change: export plus binary backup on the device, copied off the device
(see `/docs/backup-and-recovery.md`). **No restore of any binary backup has been tested.**
AES-SHA256 encryption was explicitly requested by the owner for the `hardened`,
`recovery-ready`, `vlan-ready`, `zeon-ready` and `pre-wan-isolation` backups (for `hex-wan-ready`, AES-SHA256 was specified in the owner-facing backup procedure; the actual execution parameters were not provided); it has not been independently verified (backup
contents are never inspected). All earlier binary backups of this site were created with a
password (reported by the owner, 2026-12-03; not independently verified).

Which architecture each backup restores:

- **`hex-2026-12-09` (current for `hex`, 2026-12-09):** is intended to restore the current
  `hex` configuration, including the AdGuard Home DNS relay (I18) and the
  `Management: ZTE Web UI` exception (I19), both present in its sanitized export
  (`architecture.md` §3.13); restore **NOT TESTED**. Its managed WAN subnet entry reflects the
  lease at backup time (as for `hex-wan-ready` below): verify `UPSTREAM-NETWORKS`, the script
  `run-count` and the log (Procedure G) after a restore.
- **`hap-2026-12-09` (current for `hap`, 2026-12-09):** is intended to restore the current
  `hap` configuration with `dhcp60-lab` enabled (restored Lab DHCP); restore **NOT TESTED**.
  Its sanitized export differs from `hap-zeon-ready-7.24.7` only in the timestamp and in the
  position of the identical `dhcp60-lab` block.
- **ZTE management exception (2026-12-08, I19) and DNS relay (2026-12-07, I18):** every `hex`
  backup **older** than `hex-2026-12-09` predates both. Restoring one reverts `hex` to direct
  upstream DNS (no static servers) and removes the ZTE exception; re-apply the relay only after
  AdGuard Home is verified (Procedure H) and re-add the exception with the duplicate check and
  `place-before` procedure in `wan-migration.md` §13, if still wanted. No backup of the
  AdGuard Home configuration exists; its restoration is not tested.

- **`hex-wan-ready-7.24.7` (previous for `hex`, 2026-12-06, after I15):** is intended to restore
  the `hex` configuration of 2026-12-06 (VLAN architecture with the direct ZTE WAN, the ZTE
  `UPSTREAM-NETWORKS` entry and `wan-upstream-sync`, AD-33); restore **NOT TESTED**. The managed
  WAN subnet entry it contains reflects the lease at backup time. After a restore, the script is
  **expected** to run on the next DHCP event and to replace a stale WAN subnet; this is expected
  behavior, not a guarantee — verify the `UPSTREAM-NETWORKS` list, the script `run-count` and
  the log (Procedure G) before releasing normal client access.
- **`hex-pre-wan-isolation-7.24.7` (previous, 2026-12-06, before the isolation changes of
  I15):** configuration identical to `hex-vlan-ready` in sanitized form; it lacks the ZTE entry
  and the script. Restore **NOT TESTED**.

> **Warning — restoring an older `hex` backup (`hex-pre-wan-isolation-7.24.7`,
> `hex-vlan-ready-7.24.7` or earlier) on the direct ZTE WAN.** These backups do not contain the
> AD-33 protections; restoring one while `hex` is connected to the ZTE would **reopen the
> upstream isolation gap** (`wan-migration.md` §4). Proposed safety procedure (**not tested**;
> no restore is authorized or required now):
>
> 1. Physically disconnect the direct WAN connection (ZTE PoE injector LAN/Data cable from
>    `hex` `ether1`) before the restore.
> 2. Retain a verified local administrative or recovery access path (Management Wi-Fi or the
>    `infra_node` recovery path, U1).
> 3. Restore the backup using the documented procedure (Procedure D).
> 4. Before reconnecting the production WAN, re-establish and validate the AD-33 protections:
>    the static `192.168.254.0/24` ZTE entry, the legacy `192.168.31.0/24` entry, the script
>    `wan-upstream-sync` (installation procedure: `wan-migration.md` §8) and its DHCP event
>    integration on `ether1`.
> 5. After reconnecting the WAN, verify that the DHCP-assigned subnet is correctly represented
>    by the managed `UPSTREAM-NETWORKS` entry before releasing normal client access.
> 6. Repeat the relevant connectivity and isolation acceptance checks (`wan-migration.md` §7,
>    §9, §10).
- **`hap-zeon-ready-7.24.7` (previous for `hap`, 2026-12-06, after I14):** is intended to
  restore the `hap` configuration of 2026-12-06 (VLAN architecture with the `Zeon-` SSIDs, AD-27);
  restore **NOT TESTED**. Its sanitized export differs from `hap-vlan-ready-7.24.7` only in the
  three SSID names (and the timestamp).
- **`*-vlan-ready-7.24.7` (2026-12-05, after I12; previous for `hex` and `hap`):**
  would be expected to restore the VLAN architecture (restore **NOT TESTED**); on `hap` it
  would revert the SSIDs to `Lab` / `Management`
  and the Management password to its pre-2026-12-06 value.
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
| `hex-vlan-ready-7.24.7.backup` (previous) | `hex` | 2026-12-05 | 7.24.7 | `56622e486e49c90797462e237108c14a7c409ac7c7dd4d934fd073a74f872d3b` | AES-SHA256 | no | no |
| `hap-vlan-ready-7.24.7.backup` (previous) | `hap` | 2026-12-05 | 7.24.7 | `92565d19b4b36f2b4e621d60df91f4d84598f9838a83993357b5a0ced32a3058` | AES-SHA256 | no | no |
| `hap-zeon-ready-7.24.7.backup` (previous) | `hap` | 2026-12-06 | 7.24.7 | `a38c4eeb6ee4e965aec1685ca6e8f4d07884b5a01145e15f3fe3d115f14009b9` | AES-SHA256 (locally supplied password) | no | no |
| `hex-pre-wan-isolation-7.24.7.backup` (previous) | `hex` | 2026-12-06 | 7.24.7 | `df373d4e3cfe501d63463e094bcad69477f616fcdfceeb21b1105f6f4b67741a` | AES-SHA256 (owner-supplied password) | no | no |
| `hex-wan-ready-7.24.7.backup` (previous) | `hex` | 2026-12-06 | 7.24.7 | `0b1e8a19be3eed1a37a48a7a730c84878f1eb2a963f9a5aade4638cf476c9b9f` | AES-SHA256 specified in the procedure; execution parameters not verified | no | no |
| `hex-2026-12-09.backup` (current; `~/Downloads/hex/config-backups/2026-12-09/`) | `hex` | 2026-12-09 | 7.24.7 | in the local `SHA256SUMS` (not recorded in the repository) | AES-SHA256 (owner-supplied password) | no | no |
| `hap-2026-12-09.backup` (current; `~/Downloads/hap/config-backups/2026-12-09/`) | `hap` | 2026-12-09 | 7.24.7 | in the local `SHA256SUMS` (not recorded in the repository) | AES-SHA256 (owner-supplied password) | no | no |

Verify before use, from the repository root:

```bash
shasum -a 256 sites/wroclaw_01/network/{hex,hap}/*-{hardened,recovery-ready,vlan-ready}-7.24.7.backup
shasum -a 256 sites/wroclaw_01/network/hap/hap-zeon-ready-7.24.7.backup
shasum -a 256 sites/wroclaw_01/network/hex/hex-{pre-wan-isolation,wan-ready}-7.24.7.backup
```

or, from `sites/wroclaw_01`:

```bash
shasum -a 256 network/{hex,hap}/*-{hardened,recovery-ready,vlan-ready}-7.24.7.backup
shasum -a 256 network/hap/hap-zeon-ready-7.24.7.backup
shasum -a 256 network/hex/hex-{pre-wan-isolation,wan-ready}-7.24.7.backup
```

Sizes of the `vlan-ready` files: `vlan-migration.md` §2.

**2026-12-09 backups (`hex`, `hap`; owner-reported).** Location outside the repository:
`~/Downloads/hex/config-backups/2026-12-09/` and `~/Downloads/hap/config-backups/2026-12-09/`
(directories mode 700, files mode 600), each with a binary backup, a raw export and a
`SHA256SUMS` manifest. Sizes as reported by RouterOS: `hex-2026-12-09.backup` 52.5 KiB,
`hex-2026-12-09.rsc` 21.9 KiB, `hap-2026-12-09.backup` 40.1 KiB, `hap-2026-12-09.rsc`
11.2 KiB. Files were downloaded over SFTP with the existing SSH key; `shasum -a 256 -c
SHA256SUMS` returned OK for both files of each router; the temporary files were removed from
both routers and their absence verified. The binary backups were requested with AES-SHA256
encryption and an owner-supplied password (not recorded; encryption not independently
verified). **Not performed:** restore tests, an independent source-to-destination checksum
comparison, and off-device redundancy beyond the MacBook. The repository did not access these
files; only the sanitized snapshots are tracked. Verify from the backup directory with
`shasum -a 256 -c SHA256SUMS`.

`hex-pre-wan-isolation-7.24.7` and `hex-wan-ready-7.24.7` (2026-12-06, I15): sizes, raw export
SHA-256 values and creation times in `wan-migration.md` §6 and §11; all local only, mode 600,
ignored by Git (verified locally). Source-side checksum comparison, decryption and restore were
**not tested**. On 2026-12-06 the older local raw `hex` exports and binary backups in
`network/hex/` (`bootstrap`, `pre-upgrade`, `baseline`, `baseline-7.24.7`, `hardened`,
`recovery-ready`, `vlan-ready`; 14 files) were changed from mode 644 to 600 with owner
approval; contents and SHA-256 values were verified unchanged.

`hap-zeon-ready-7.24.7` (2026-12-06, M8c): binary backup 41303 bytes, raw export 11502 bytes,
raw export SHA-256 `ccd7c11260f202473180bd412ff26f79284779cfb2432867f0291eb5d3004e47`; both
local only, mode 600, ignored by Git (checksums verified locally). Backup creation was
confirmed; decryption and restore were **not tested**. The permissions of the older raw `hap`
exports and backups in `network/hap/` were also set to 600 (owner). A post-test export
`hap-post-failsafe-7.24.7.rsc` (local only, mode 600) differs from `hap-zeon-ready` only in
its timestamp when both are compared in sanitized form; no separate sanitized snapshot is
kept.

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
- **Failsafe access is tested** (2026-12-06, Procedure F): root SSH to the OpenWrt Failsafe
  shell on LAN1 through the temporary `hap` Recovery Gateway (AD-32), independent of the
  `xiaomi_02` Management VLAN and normal Dropbear configuration. Mounting the overlay,
  repairing configuration and restoring an archive in Failsafe are **not tested**.
- TFTP recovery has not been tested; no original vendor recovery image has been prepared.
- The original stock boot slot is **not** assumed recoverable after the sysupgrade.
- OpenWrt configuration backups exist locally (below, AD-31); **no restore has been tested**.
  A sysupgrade restore is not assumed to reinstate every service enable/disable state or
  extra package (`ip-bridge`); explicit restore steps are open. No sanitized snapshot exists.
- The only administrative path is key-based SSH to `10.69.99.4` from the Management VLAN
  (Dropbear bound to `br-trunk.99`, AD-29); HTTP/HTTPS is disabled. The temporary recovery LAN
  (`192.168.1.1/24`) has been removed. Since 2026-12-08 (I20, AD-41) LAN1 and LAN2 are
  untagged Home VLAN 20 access ports (television, PlayStation) and LAN3 is unused. Procedure F
  uses LAN1 for the Failsafe connection: disconnect the household device from LAN1 before
  attaching the recovery cable (the adapted cabling is not tested). For a lost Management VLAN or trunk configuration, **access** to a Failsafe
  shell is now documented and tested (Procedure F); the **repair** of the configuration from
  Failsafe is documented only as untested follow-up and has not been tested.
- Disruptive changes used a 180-second automatic rollback safeguard that was disarmed only
  after a new Management SSH session succeeded (owner, 2026-12-06); keep this method for
  future network changes on `xiaomi_02`.

**`xiaomi_02` configuration backup of 2026-12-10 (current; owner-reported).** This backup was
created after the LAN port change of 2026-12-08 (I20, AD-41). It was streamed over SSH with
`sysupgrade -b -`, with stdout redirected to the local archive; no temporary archive was
created on the router.

- Location (outside the repository): `~/Downloads/xiaomi_02/config-backups/2026-12-10/`
  (directory mode 700).
- Files (mode 600): `xiaomi02-2026-12-10.tar.gz` (about 9.0 KiB) and `SHA256SUMS`. The
  checksum value is not recorded in the repository.
- Owner-verified:
  - SHA-256 verification passed;
  - `gzip -t` and `tar -tzf` succeeded;
  - the listing includes `etc/config/network`, `etc/config/wireless`, `etc/config/firewall`
    and `etc/config/dropbear`.
- The archived network configuration was not compared with the running configuration.
- Restore and reboot persistence are **not tested** (`../TODO.md`). It is sensitive, like the
  archives below.

The 2026-12-06 configuration backups below are kept as previous records; they predate I20.

`xiaomi_02` configuration backups (2026-12-06, created with `sysupgrade -b`; local only in
`~/Downloads/xiaomi_02/config-backups/`, mode 600, never in Git; **sensitive**: PSKs,
password hashes, SSH host and HTTPS private keys). Checksums match the owner-supplied values
(verified locally); contents not inspected:

| File | Bytes | SHA-256 | Restore tested |
|---|---:|---|---|
| `xiaomi02-m8-final.tar.gz` (previous since 2026-12-10; 2026-12-06 00:44:46 CET; readability and source/destination checksum verified by owner) | 9144 | `418822872b74093c724be91b0e29524209e6247a8fbc7b2299a5ee85d5763b78` | no |
| `xiaomi02-m8-packages.txt` (package list, not binaries) | 5535 | `eea3684ca00489c752abcf5c2a0f88cd222f1cf6e5dcc19f093e5d1827a7c1c9` | n/a |
| `xiaomi02-pre-reboot-v2.tar.gz` (previous) | 9276 | `9a7b972536f86e315c18748521c5891b00b6847af1a2501239ac9128bbef4457` | no |
| `xiaomi02-pre-reboot.tar.gz` (previous; lacks `99-l2-ap.conf`) | 9091 | `386820685d2fe8c961a7e0bfeff6a0f0a4eedb6723304a83a9165ee889668149` | no |

Further local files: `xiaomi02-installed-packages.txt` (identical to the final package list)
and `xiaomi02-hardening.tar.gz` (9463 bytes, SHA-256
`2c69353ce8348f7da2e467a9e93136ada5cc884690c3a3c8e23c403c08691026`; presumed intermediate
backup after initial SSH hardening and before VLAN configuration, based on the configuration
workflow; contents unverified; restore **not tested**; see `xiaomi-openwrt-migration.md` §23).

A configuration archive is not a firmware or flash image, and the package inventory contains
no package binaries: package installation (e.g. `ip-bridge`) and service enablement may need
separate restoration.

`xiaomi_02` must not be classified as recovery-ready until configuration repair and restore
from Failsafe (incl. service states and packages) and a firmware-level recovery path (TFTP or
vendor recovery) are documented and tested. Tracked in `../TODO.md` (roadmap step 6).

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
   (`hex-2026-12-09.rsc`, `hap-2026-12-09.rsc`) as reference material; on `hex`
   recreate `wan-upstream-sync` from `network/hex/desired/wan-upstream-sync.rsc` (Procedure G)
   instead of copying the observed WAN subnet entry. Sanitized exports are **not** directly
   deployable configuration scripts: they omit secrets, users and SSH keys and contain
   redaction placeholders. A rebuild requires re-entering secrets from the password manager,
   recreating `netadmin`, importing its SSH public key, disabling `admin`, and replacing
   redacted values (e.g. the bridge `admin-mac`) with appropriate device-specific values.

Not yet tested on this site. Exact reset and Netinstall steps per device must be verified
against MikroTik documentation before use.

## Procedure F — `xiaomi_02` OpenWrt Failsafe via the `hap` Recovery Gateway (tested 2026-12-06)

Status: **TESTED / PASS** for Failsafe activation, root SSH access through `hap`, exit and
return to the normal topology (owner, M8c). **Not tested:** mounting the persistent overlay,
configuration repair and archive restore in Failsafe. Treat Failsafe as a sensitive physical
recovery interface: keep it isolated from production and never leave the recovery cable
connected after use. The temporary topology and settings below are **not** part of the
production or target topology (AD-32).

> **Topology note (2026-12-07):** this procedure was written and tested for the interim
> topology, in which the `xiaomi_02` WAN was disconnected from `hex` `ether2`. Since the AD-16
> cutover (I17) the `xiaomi_02` WAN is connected to `xiaomi_01` `lan1`. Re-check the cabling
> steps against the current topology before use; the adapted procedure has not been tested.

**Failsafe parameters** (derived by the owner from the installed OpenWrt 25.12.6 firmware:
preinit scripts `/lib/preinit/00_preinit.conf`, `10_indicate_preinit`,
`10_indicate_failsafe`, `30_failsafe_wait`, `40_run_failsafe_hook`, `99_10_failsafe_dropbear`,
`99_10_failsafe_login`; `/etc/rc.button/failsafe` and `reset`; `/etc/board.d/02_network`;
`/etc/diag.sh`; `/lib/functions/leds.sh`; Device Tree LED aliases; GPIO button driver):

| Item | Value |
|---|---|
| Activation | Reset button pressed during a 4-second window in preinit (not immediately after power-on) |
| Recovery port / interface | physical LAN1 / `lan1`, untagged Ethernet |
| Address | `192.168.1.1/24`, no default route |
| Hostname | `OpenWrt-failsafe` |
| SSH | temporary Dropbear with host keys generated during Failsafe; normal Management VLAN and Dropbear configuration not required |
| LEDs | preinit: yellow SYSTEM 100 ms on/off; Failsafe: yellow 50 ms on/off; regular preinit continuation: yellow 200 ms on/off; normal running state: blue SYSTEM |

LED timing alone proved unreliable for the operator. **Do not confuse Failsafe activation with
the normal running-state Reset behavior:** a press under 1 s reboots; 1 s to under 5 s has no
explicit release action; 5 s or longer with the overlay mounted performs a **factory reset**
and reboot.

**Recovery Gateway** (the MacBook has no Ethernet adapter; `hap` is used as an SSH jump host,
not as an IP router; no `infra_node` changes):

```text
MacBook --Wi-Fi Zeon-Recovery--> hap ;  hap ether5 --cable--> xiaomi_02 LAN1
hex ether3 <-> hap ether1 stays connected throughout;
hex ether2 <-> xiaomi_02 WAN disconnected only after hap ether5 is prepared
```

Preparation, in the tested order:

1. Keep the existing production topology connected (`hex` `ether2` ↔ `xiaomi_02` WAN and
   `hex` `ether3` ↔ `hap` `ether1`).
2. **Outside Safe Mode**, rename the `hap` Management SSID:

   ```routeros
   /interface wireless set [find where name="wlan-mgmt"] ssid="Zeon-Recovery"
   ```

3. Connect the MacBook to `Zeon-Recovery` with the existing Management password
   (temporarily disable Auto-Join for `Zeon-Management` on the MacBook if necessary).
4. Confirm the association on `hap` and open a **new** SSH session over this connection:

   ```routeros
   /interface wireless registration-table print
   ```

   ```bash
   ssh -i ~/.ssh/home_infra_wroclaw_01 netadmin@10.69.99.2
   ```

5. Enter Safe Mode (`Ctrl+X`).
6. Prepare `ether5`:

   ```routeros
   /interface bridge vlan set [find where bridge=bridge and vlan-ids=60] untagged=ether2,ether3,ether4,wlan1,wlan2
   /interface bridge port disable [find where interface=ether5]
   /ip address add address=192.168.1.100/24 interface=ether5 comment="TEMP: Xiaomi recovery"
   ```

   Then verify: `ether5` no longer a bridge slave; its bridge port disabled; `ether5` absent
   from the static VLAN 60 untagged list; recovery address present; IP forwarding still
   disabled; forward firewall still drop all; MAC-Telnet disabled; MAC-WinBox and neighbor
   discovery restricted to `MGMT`; Management session still available. No NAT, routing or
   temporary firewall accept rule is needed.
7. Disconnect `hex` `ether2` ↔ `xiaomi_02` WAN.
8. Connect `hap` `ether5` ↔ `xiaomi_02` LAN1 (observed: 100 Mbps full duplex; the connected
   recovery route becomes active).

Lesson: the first attempt changed the SSID and prepared `ether5` in the **same** Safe Mode
session; it was rolled back automatically during the MacBook's Wi-Fi transition. Establish the
dedicated Wi-Fi connection first, then enter Safe Mode and configure `ether5`.

> **Warning — Safe Mode rollback isolation risk.** The `ether5` isolation exists only inside
> the Safe Mode session. In the test, the automatic rollback returned `ether5` to Lab VLAN 60
> while the recovery cable was still connected; `xiaomi_02` had already rebooted normally and
> no adverse consequence was observed. If a rollback happens while `xiaomi_02` is still in
> Failsafe, its recovery interface (`192.168.1.1`, a temporary Dropbear to which the normal
> Management SSH restrictions do not apply) becomes attached to Lab VLAN 60.
>
> - If the controlling `hap` SSH session is lost, Safe Mode ends unexpectedly, or a rollback
>   is suspected: **immediately disconnect the recovery cable physically** before any further
>   investigation.
> - Verify `ether5` isolation again (step 6 checks) before reconnecting the cable.
> - Never assume that `ether5` is still isolated after losing the Safe Mode session.
> - Do not depend on an accidental rollback as the normal cleanup mechanism.
>
> No permanent isolation mechanism is implemented; the protection is procedural.

**Failsafe activation** (reliable method: UDP broadcast monitoring):

1. On `hap`: `/tool sniffer quick interface=ether5 ip-protocol=udp port=4919`.
2. Power-cycle `xiaomi_02`. When the first preinit broadcast appears (source `192.168.1.1`,
   destination `192.168.1.255`, UDP 4919; two packets about one second apart were observed),
   **briefly press and release** Reset. Do not hold Reset and do not press it while applying
   power.
3. Stop the sniffer (`Ctrl+C`); verify with
   `/ping 192.168.1.1 src-address=192.168.1.100 interface=ether5 count=5` (observed: 5/5,
   0% loss, average 524 µs).
4. From `hap`: `/system ssh address=192.168.1.1 user=root` (root SSH succeeded; the exact
   authentication interaction was not recorded, so no specific method or password is claimed
   as verified).
5. Confirm Failsafe with BusyBox-compatible commands (`cat /proc/sys/kernel/hostname`,
   `ls -l /tmp/failsafe`, `ip addr show` — not `ip -br addr` —, `ip route show`,
   `cat /proc/mounts`, `command -v mount_root sysupgrade reboot`, `ps`). Observed: hostname
   `OpenWrt-failsafe`; empty `/tmp/failsafe` marker; `lan1` UP/LOWER_UP with `192.168.1.1/24`;
   WAN, LAN2 and LAN3 down; only the connected recovery route; SquashFS root read-only;
   persistent overlay not mounted; temporary Dropbear running; `mount_root`, `sysupgrade` and
   `reboot` available.

Earlier attempts based on LED timing failed (normal boot, blue LED). LAN1–LAN3 connectivity
attempts during those failed activations got no ARP or ping replies; this is **not** evidence
about port behavior during an actual Failsafe.

**Exit and restoration:**

1. In the Failsafe shell: `reboot -f` (observed: `xiaomi_02` rebooted normally).
2. Observed in the test: the nested SSH session did not return cleanly to the `hap` terminal.
   A new SSH session to `hap` showed that Safe Mode had rolled back the temporary `ether5`
   configuration (recovery address removed, `ether5` bridge port enabled and back in VLAN 60)
   while the recovery cable was still connected (see the warning above); `Zeon-Recovery`
   remained because it was set outside Safe Mode. The exact reason the original Safe Mode
   session ended is not asserted.
3. Physically disconnect the recovery cable (`hap` `ether5` ↔ `xiaomi_02` LAN1).
4. Reconnect the `xiaomi_02` WAN to its original uplink, `hex` `ether2`.
5. Verify from `hap` (tested commands, block 77.3):

   ```routeros
   /ping 10.69.99.4 count=10
   /ping 10.69.99.1 count=5
   /interface bridge vlan print detail
   /ip address print
   /interface ethernet monitor ether5 once
   /ip settings print
   ```

   Observed: `xiaomi_02` Management 10/10, 0% loss (average 673 µs); `hex` Management 5/5,
   0% loss; `ether5` no link; no recovery address or connected recovery route; IP forwarding
   disabled.
6. Restore the Management SSID **outside Safe Mode**:

   ```routeros
   /interface wireless set [find where name="wlan-mgmt"] ssid="Zeon-Management"
   ```

7. On the MacBook: restore Auto-Join for `Zeon-Management` if it was changed, reconnect to
   `Zeon-Management`, and remove the saved `Zeon-Recovery` network if it is no longer needed.
8. Verify `hap` after the SSID restoration (tested commands, block 79.3):

   ```routeros
   /interface wireless print
   /interface bridge port print
   /interface bridge vlan print detail
   /ip address print
   /ip route print
   /ip settings print
   ```

   Observed: `ether1` tagged trunk; `ether2`–`ether5` access VLAN 60; VLAN 99 unchanged;
   `Zeon-Lab` on both radios and `Zeon-Management` on `wlan-mgmt`; no recovery address or
   route; IP forwarding disabled; MacBook back on Management (`10.69.99.101`).
9. Verify normal Management access to `xiaomi_02`: SSH key login to `10.69.99.4` and the
   post-Failsafe checks (tested: `bridge vlan show`, `ip link show`, `fw4 check`; full list
   and results in `xiaomi-openwrt-migration.md` §26). The sanitized post-test `hap` export
   differed from `hap-zeon-ready` only in its timestamp.

**Manual cleanup — NOT TESTED** (for the case that Safe Mode has **not** rolled back
automatically; the commands are derived from the applied commands and the
`hap-zeon-ready-7.24.7` snapshot and were not executed in the test; do not rely on an
accidental SSH disconnection as the cleanup mechanism):

1. Physically disconnect the recovery cable first (see the warning above).
2. Remove the temporary address:
   `/ip address remove [find where comment="TEMP: Xiaomi recovery"]`
3. Enable the original `ether5` bridge port:
   `/interface bridge port enable [find where interface=ether5]`
4. Restore the static VLAN 60 untagged membership:
   `/interface bridge vlan set [find where bridge=bridge and vlan-ids=60] untagged=ether2,ether3,ether4,ether5,wlan1,wlan2`
5. Verify the cleanup (no recovery address or route, `ether5` a VLAN 60 bridge port and in the
   VLAN 60 untagged list, forwarding disabled) while still in Safe Mode.
6. Press `Ctrl+X` to **release Safe Mode** and keep the restored configuration.
7. Only then restore the `Zeon-Management` SSID outside Safe Mode
   (`/interface wireless set [find where name="wlan-mgmt"] ssid="Zeon-Management"`) and
   continue with steps 4–9 of "Exit and restoration".

**Not tested; follow-up only:** `mount_root`, configuration repair, restoring
`xiaomi02-m8-final.tar.gz` with `sysupgrade`, and package/service restoration. The tools are
present in Failsafe (observed), but no command sequence for these steps is documented as
validated, and none is invented here. U-Boot/TFTP recovery and full stock restoration remain
untested; no model-specific bootloader commands, flash addresses or TFTP file names are
documented.

### Recovery scenario status (M8c, 2026-12-06)

| Scenario | Status |
|---|---|
| Backup creation and local integrity checks | PASS |
| Failsafe activation | TESTED / PASS |
| Failsafe root SSH through `hap` | TESTED / PASS |
| Recovery access independent of the `xiaomi_02` Management VLAN | TESTED / PASS |
| Exit from Failsafe and normal boot | TESTED / PASS |
| Restoration of the original topology | TESTED / PASS |
| `hap` configuration comparison before/after | PASS |
| Persistent overlay mounting in Failsafe | NOT TESTED |
| Actual `xiaomi_02` configuration repair | NOT TESTED |
| Actual `xiaomi_02` archive restoration | NOT TESTED |
| `hap` binary backup restoration | NOT TESTED |
| U-Boot/TFTP recovery | NOT TESTED |
| Full stock firmware restoration | NOT TESTED |

**`xiaomi_01` recovery status (2026-12-07, I17): not recovery-ready.**

- Deployed as an OpenWrt Layer 2 AP (`xiaomi-openwrt-migration.md` §28). The only
  administrative path is key-based SSH to `10.69.99.3` from the Management VLAN (Dropbear
  `main` bound with `DirectInterface='management'`); the temporary recovery LAN on `lan2` was
  removed in S4 and `lan2`/`lan3` are disabled.
- Configuration backups exist locally (`~/Downloads/xiaomi_01/config-backups/`: tool sets
  S0–S3 and the final `xiaomi01-s5-final.tar.gz`, SHA-256
  `56a5f76a37da80f3cc9bcba286714de83fcc7bf417c2d0f68bcdca5fce07df73`, gzip and tar
  readability verified). **No restore has been tested**; full archive membership of the final
  archive was not checked. A restore needs explicit package (`ip-bridge`) and service-state
  steps (AD-31).
- OpenWrt Failsafe: **intentionally skipped** before the cutover (AD-37; deferred, non-blocking).
  Procedure F has been tested on `xiaomi_02` only.
- The S2 change used a temporary detached rollback (300 s, `setsid`, `flock`); its actual
  restoration was never exercised.

The status below is the historical one of 2026-12-06 (I16).

**`xiaomi_01` recovery status (historical, 2026-12-06, I16): not recovery-ready.**

- OpenWrt 25.12.6 is installed, but there is no Layer 2 AP configuration and no OpenWrt
  configuration backup yet.
- The stock backups pass local file-integrity checks only (20/20 SHA-256 per directory,
  owner-reported; two copies on the same disk). Stock restore and TFTP recovery: **NOT
  TESTED**.
- OpenWrt Failsafe access: **NOT TESTED** on `xiaomi_01`. Procedure F and AD-32 apply to
  `xiaomi_02` only.

Current access is only through the temporary isolated provisioning network
(`xiaomi-openwrt-migration.md` §27.6).

## Procedure G — `hex` WAN troubleshooting and rollback (direct ZTE WAN, AD-33)

Context: `wan-migration.md`. The configuration and its automation were tested on 2026-12-06
(owner); the **rollback to the Xiaomi upstream below is NOT TESTED**. Never remove or disable
`UPSTREAM-NETWORKS` entries or the isolation rule as a troubleshooting shortcut; upstream
protection stays active throughout.

**Read-only inspection — commands recorded in the test** (owner terminal output, blocks
84–85):

```routeros
/ip dhcp-client print detail
/ip address print detail where interface=ether1
/ip route print detail where dst-address=0.0.0.0/0
/system script print detail where name=wan-upstream-sync
/ip firewall address-list print detail where list=UPSTREAM-NETWORKS
/ip firewall filter print detail where comment="FORWARD: isolate upstream networks"
:put [/system script get [find where name=wan-upstream-sync] run-count]
:put [/ip dhcp-client get [find where interface=ether1] script]
/log print where topics~"script"
```

Additional proposed diagnostics (read-only; **not** used in the test):

```routeros
/ip firewall filter print detail where dst-address-list=UPSTREAM-NETWORKS
/log print where message~"WAN isolation"
```

Check:

- DHCP client `status=bound`, the expected address and gateway, `script="/system script run
  wan-upstream-sync"` on the `ether1` client (event handler), and an active default route via
  `ether1`.
- Script owner `netadmin`, policy `read,write,test`, `dont-require-permissions=no`; the body
  matches `network/hex/desired/wan-upstream-sync.rsc` (installed form with a leading empty line
  and 4-space indentation); `run-count` increases on DHCP events and manual runs.
- `UPSTREAM-NETWORKS`: the static entries `192.168.254.0/24` ("ZTE upstream management
  network") and `192.168.31.0/24` (legacy Xiaomi) and exactly one entry with the ownership
  comment `AUTO: WAN DHCP network (ether1)` for the current WAN subnet. Only entries with
  exactly this comment are managed by the script; static entries are never touched by it. Do
  not create manual entries with the ownership comment.
- Log lines: `WAN isolation: added …`, `removed obsolete subnet`, `DHCP not bound; retaining
  last known subnet`, or one of the error messages (`expected one DHCP client on ether1`,
  `empty DHCP address`, `DHCP address not found on ether1`).

**Manual invocation** (tested; idempotent in the observed normal state):

```routeros
/system script run wan-upstream-sync
```

**Expected behavior when the lease is lost** (tested 2026-12-06): status `stopped` (or another
non-bound state); the last known WAN subnet stays in the list; warning `WAN isolation: DHCP not
bound; retaining last known subnet`. After reacquisition the script runs on the DHCP event; an
unchanged subnet causes no change. Disabling and re-enabling the DHCP client
(`/ip dhcp-client disable|enable [find where interface=ether1]`) was used as an acceptance test
and **interrupts Internet access**; it is not a routine troubleshooting step.

**If the WAN subnet changed** (not tested with a real operator change): the script is expected
to add the new subnet before removing the old managed entry. Verify the address list and the
log; if the new subnet is missing, run the script manually and inspect the error message. Do
not delete static entries.

**Installation or re-creation** (for example after a rebuild): follow the complete,
copy-paste-ready procedure in `wan-migration.md` §8 (preconditions, creation with the exact
body of `network/hex/desired/wan-upstream-sync.rsc`, inspection, manual run, verification,
DHCP event attachment, validation of automatic execution). The body file is **not** an import
script; do not `/import` it. The individual steps were used on 2026-12-06; the complete rebuild
procedure as written has **not** been tested.

**Rollback to the previous Xiaomi upstream while stock `xiaomi_01` is available — NOT TESTED:**

> **No longer applicable (2026-12-06, I16).** `xiaomi_01` now runs OpenWrt, so its stock
> firmware and home-router configuration are gone (`xiaomi-openwrt-migration.md` §27). This
> rollback is impossible unless the stock firmware and configuration are first restored, which
> has never been tested. The procedure is kept below as a historical record. A WAN rollback
> would need a separately designed and approved procedure.

Preconditions: `xiaomi_01` still on stock firmware with its previous WAN/LAN configuration;
a fresh `hex` export and binary backup; Management Wi-Fi access to `hex` (independent of the
WAN) and the `infra_node` recovery path (U1); a maintenance window, because Internet access is
interrupted.

1. Leave `UPSTREAM-NETWORKS`, the isolation rule and `wan-upstream-sync` unchanged.
2. Disconnect the ZTE PoE injector LAN/Data cable from `hex` `ether1`; connect it to the
   `xiaomi_01` WAN port; connect a `xiaomi_01` LAN port to `hex` `ether1` (previous topology,
   `wan-migration.md` §2). Do not modify the PoE injector or its outdoor-unit connection.
3. Wait for the `ether1` DHCP client to become `bound` (previously observed `192.168.31.49/24`,
   gateway `192.168.31.1`).
4. Expected script behavior — **conditional, untested**: the DHCP event should run the
   script. The legacy static `192.168.31.0/24` entry already exists in `UPSTREAM-NETWORKS`
   with a different comment. Whether the script can add a separately managed entry for the
   same subnet has **not** been tested. If the add succeeds, the old managed
   `10.186.49.200/29` entry is expected to be removed afterwards; if the add fails, the script
   is expected to stop with an error before the removal step and the old managed entry would
   remain. In both cases `192.168.31.0/24` would remain protected by the static entry.
5. Verify the result: the `UPSTREAM-NETWORKS` list (static entries present; state of the
   managed entries), the `WAN isolation` log lines and the script `run-count`; from a
   Management client, `192.168.31.1` blocked and Internet, DNS and HTTPS working.
6. If the list is not as expected, do **not** remove protections. A stale managed entry for an
   unused subnet only blocks that subnet; record the observation and decide on any manual
   change separately.
7. Return to the direct ZTE WAN by reversing step 2 and verifying again (§4–§9 of
   `wan-migration.md`).

**Restore** of `hex-wan-ready-7.24.7` or the older backups: Procedure D (no restore tested);
follow the safety procedure for older backups and the verification expectations for
`hex-wan-ready` in "Recovery points" (proposed, not tested).
Backup locations: `network/hex/` (local only; checksums in "Recovery points").

## Procedure H — DNS relay rollback (AdGuard Home, AD-39)

Use when DNS resolution through `hex` fails and AdGuard Home on `infra_node` is suspected, or
before maintenance that stops AdGuard Home. **Not executed or tested so far.**

Preconditions: Management access to `hex` (SSH as `netadmin`, by IP `10.69.99.1`); owner
approval. Expected effect: `hex` resolves through its dynamic upstream (ZTE `192.168.254.1`)
without filtering; clients need no change (they keep the gateway DNS address).

```routeros
/ip dns print
/ip dns set servers=""
/ip dns cache flush
/ip dns print
:put [:resolve google.com]
```

Validation: `servers` empty, `dynamic-servers` present; `:resolve` succeeds on `hex`; a
client on Management or Home resolves a name and loads an HTTPS page.

Container-level checks on `infra_node` (from `/opt/home-infra/adguardhome`, `infra-node.md`
§14): `sudo docker compose ps`, `sudo docker compose logs adguardhome`,
`sudo docker compose up -d`.

Re-enable the relay after AdGuard Home is verified (test from `hex` first with
`:resolve google.com server=10.69.50.11`):

```routeros
/ip dns set servers=10.69.50.11
/ip dns cache flush
```

Validation: `doubleclick.net` resolves to `0.0.0.0` through the `hex` resolver; the AdGuard
Home dashboard shows queries from `10.69.50.1`.

**AdGuard Home backup.** A cold backup of the Compose file, configuration and working data
exists from 2026-12-10, on `infra_node` and on the admin MacBook. It is unencrypted and
sensitive. Restore is **not tested**, and no restore procedure is documented as validated.
Procedure, locations and limitations: `infra-node.md` §14.3.

## Post-recovery checks

- Identity, RouterOS version, update channel.
- Bridge `vlan-filtering=yes`, port frame types and PVIDs, bridge VLAN table as in the current
  snapshot (`hex-2026-12-09.rsc`, `hap-2026-12-09.rsc`).
- Firewall chains present in the expected order (`vlan-migration.md` §5, §6); upstream block
  via `UPSTREAM-NETWORKS` (static `192.168.31.0/24` and `192.168.254.0/24`, managed WAN
  subnet) and the `wan-upstream-sync` DHCP event handler (Procedure G); IPv6 settings (`forward=no`, RA and redirects disabled) and IPv6
  input/forward rules.
- Management hardening present: only SSH and WinBox enabled, with the expected
  `available-from`; SSH key login as `netadmin` works and SSH password authentication is
  disabled; `admin` disabled; MAC server `none`, MAC-WinBox and neighbor discovery on `MGMT`;
  bandwidth server and automatic SMB/media sharing disabled; on `hap`, IPv4 forwarding
  disabled and no NAT.
- DHCP from `hex` on Management and from `hap` on the Lab; DNS resolution, internet and
  HTTPS from a Management and a Lab client; `/ip dns` `servers` as intended (`10.69.50.11`
  with the AdGuard Home relay, empty after Procedure H or a backup restore).
- Expected (configured policy; verify as part of the checks, not a recorded test result):
  Management clients reach the ZTE Web UI at `http://192.168.254.1` (TCP 80/443 only, AD-40)
  and the rule `Management: ZTE Web UI` sits directly before
  `FORWARD: isolate upstream networks`; all other VLANs cannot reach `192.168.254.1`.
- Lab clients cannot reach administrative services, `192.168.31.1`, the ZTE management
  address `192.168.254.1` or the WAN gateway.
- SSH from `infra_node` to `hex`.
- NTP synchronized.
- No temporary maintenance rules or bootstrap VLAN 1 entries left.
- Persistence after a normal reboot (`hex`: rebooted and accepted on 2026-12-06 after I15,
  `wan-migration.md` §9–§10; `hap` and `infra_node`: not recorded; tracked in `../TODO.md`).

## Troubleshooting — GitHub SSH from the Management VLAN

Documentation-only follow-up to M8c (2026-12-06); background and test results in
[`architecture.md`](architecture.md) §3.7.

- **Symptom:** `git push` or `ssh git@github.com` times out on `Zeon-Management` (VLAN 99),
  while web access works.
- **Cause:** the intended Management Internet policy (TCP 80/443, UDP 123, ICMP only);
  outbound TCP 22 is not permitted. Expected behaviour, not a defect.
- **Normal action:** switch to `Zeon-Work` for development and Git operations.
- **Exceptional one-time use from Management**, for a repository with a standard `github.com`
  SSH remote:

  ```bash
  git -c core.sshCommand="ssh -o HostName=ssh.github.com -p 443" push origin main
  ```

  Status: SSH authentication over TCP 443 was tested (`ssh -T -p 443 git@ssh.github.com`);
  this push command itself is **not tested**.
- Do **not** add a firewall exception, change the global SSH configuration or change the Git
  remotes (owner decision).
- Git and OpenSSH do not fall back from TCP 22 to TCP 443 automatically. SSH over TCP 443 is
  not HTTPS; the firewall filters by protocol and port only.
- Infrastructure VLAN 50 has the same port restriction: from `infra_node`, `github.com` TCP 22
  timed out and TCP 443 connected (TCP only; SSH authentication over 443 not tested from
  Infrastructure; `wan-migration.md` §10). Compute: not tested.

## Troubleshooting — Bambu Lab A1 mini and Bambu Studio (2026-12-09)

Owner investigation of a Bambu Studio connectivity issue. No firewall, DNS or Wi-Fi isolation
setting was changed.

- **Working setup:** printer (Bambu Lab A1 mini) on `Zeon-Guest` (VLAN 40), Cloud Mode,
  dynamic DHCP lease (observed `10.69.40.194` during diagnostics; not a reservation — do not
  depend on this address or on any observed cloud server address).
- **Verified (owner):** valid Guest address; the reviewed Bambu Lab DNS queries were processed
  by AdGuard Home and not blocked; `hex` connection tracking showed an established TCP
  connection from the printer to an external server on port 8883 with traffic in both
  directions and source NAT; Bambu Handy on an iPhone worked from `Zeon-Home`; Bambu Studio on
  the MacBook worked after switching from `Zeon-Management` to `Zeon-Guest`.
- **Likely cause (hypothesis, not confirmed):** the restricted Management WAN egress (TCP
  80/443, UDP 123, ICMP) blocks what Bambu Studio needs, plausibly TCP 8883; the exact blocked
  port and the original failure mechanism were not independently confirmed.
- **Normal action:** use Bambu Studio from a household network (`Zeon-Guest` worked; the Home
  Bambu Handy worked from `Zeon-Home`), not from `Zeon-Management`. Management stays dedicated to
  infrastructure administration; do **not** add a firewall exception for Bambu Studio.
- **Not tested:** LAN Only Mode and local (same-network) printer features — Guest client
  isolation (AD-30) would prevent direct client-to-printer traffic on Guest; other printer
  features beyond the checks above.
