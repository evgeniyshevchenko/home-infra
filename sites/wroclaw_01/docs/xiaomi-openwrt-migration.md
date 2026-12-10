# wroclaw_01 — Xiaomi AX3600 OpenWrt migration (`xiaomi_02`; `xiaomi_01` from §27; Milestone 8, 2026-12-05 to 2026-12-07)

Intermediate record of the OpenWrt migration of `xiaomi_02` (Xiaomi AX3600). It covers
checkpoint 1 (2026-12-05: unlock, stock backup, OpenWrt installation; §2–§14), checkpoint 2
(M8b, 2026-12-06: Layer 2 AP configuration, hardening and validation; §15–§25) and
checkpoint 3 (M8c, 2026-12-06: backup and Failsafe recovery-access validation; §26). §27
records the `xiaomi_01` firmware installation checkpoint (M8d I0, 2026-12-06: stock unlock,
stock backup, OpenWrt installation, temporary isolated provisioning topology). §28 records
the `xiaomi_01` deployment (S0–S5), the AD-16 cutover and the final acceptance (2026-12-07),
which **close Milestone 8** (§28.10). §1–§27 are kept unchanged as historical checkpoints.
Change records: `architecture.md` §3.6 I13, I14, I16 and I17, §3.11;
decisions: §4 (AD-25 to AD-32); recovery status and procedures: `recovery.md` (Procedure F);
open work: `../TODO.md` (roadmap steps 6 and 7).

Evidence labels used in this document:

- **owner** — reported in the owner's checkpoint (incl. summarized device and tool output;
  raw output not supplied);
- **local** — verified by Claude on the admin MacBook with read-only checksum and size
  checks of local files (file contents never inspected);
- **agreed** — agreed design, not configured on any device (checkpoint 1; deployed state is
  recorded in checkpoint 2);
- **temporary** — temporary migration state, to be reverted;
- **pending** — not yet done.

No sanitized OpenWrt configuration snapshot exists yet. Raw firmware dumps, images,
configuration archives, tool working directories and device output stay outside Git
(`/docs/conventions.md`, AD-31). Wireless credentials are never recorded; full
`uci show wireless` output is never collected because it exposes the PSKs.

## 1. Summary

**Current status (2026-12-07): Milestone 8 closed; the network is operational** (§28). Both
Xiaomi devices run as OpenWrt Layer 2 access points in the AD-16 target topology: `xiaomi_01`
on `hex` `ether2`, `xiaomi_02` behind `xiaomi_01` `lan1`. The paragraphs below are the
historical checkpoint statuses.

**Status (2026-12-06): Milestone 8 in progress.** `xiaomi_02` runs OpenWrt 25.12.6 as a
managed, VLAN-aware Layer 2 access point (owner): tagged-only trunk (10, 20, 30, 40, 99) on its
WAN port, Management `10.69.99.4/24`, six virtual APs on three radios with the `Zeon-` SSIDs,
SSH-only management bound to the Management interface, a local reject-by-default firewall,
Guest AP and bridge isolation, persistence verified after reboot, and locally stored
configuration backups (§15–§23). It is connected directly to `hex` `ether2` (1000 Mbps full
duplex) as an **interim** topology; the AD-16 target is unchanged (§10). The temporary Lab
isolation on `hap` has been reverted (§8, §24).

Roadmap step 5 is done; step 6 is largely done for `xiaomi_02` but open (§25). `xiaomi_01`
still runs stock firmware and serves the existing home network. `xiaomi_02` is **not
recovery-ready**: no configuration restore has been tested (§12, §23).

**Update M8c (2026-12-06):** backups re-verified; a fresh sanitized `hap` snapshot
(`hap-zeon-ready-7.24.7`) was added; root SSH access to the OpenWrt Failsafe shell through a
temporary `hap` Recovery Gateway was tested successfully, independent of the Management VLAN
(AD-32, §26, `recovery.md` Procedure F). Configuration repair and archive restore remain
**not tested**, so `xiaomi_02` is still **not recovery-ready**.

**Update WAN migration (2026-12-06, after M8c):** roadmap step 8 was executed before step 7;
the ZTE MC889 is now connected directly to `hex` `ether1` and `xiaomi_01` (stock firmware) is
disconnected from the production Ethernet topology (I15, [`wan-migration.md`](wan-migration.md)).
The statements above about `xiaomi_01` serving the home network describe the state before that
change. `xiaomi_02` and the interim `ether2` uplink are unchanged; M8d is next.

**Update M8d I0 (2026-12-06, owner-reported, §27):** `xiaomi_01` no longer runs stock
firmware. OpenWrt 25.12.6 is installed as a clean installation (`sysupgrade -n`); the only
reported configuration change is the initial root password. The device is not configured as an access point yet and is reachable only on a
temporary isolated provisioning network through `hap` (`hap` disconnected from `hex`, Lab DHCP
temporarily disabled). `xiaomi_01` is **not recovery-ready**: no stock restore has been
tested, and Failsafe access has not been tested on this device.

The checkpoint is operationally successful for `xiaomi_02`; it is not equivalent to
completion of all Milestone 8 acceptance criteria.

## 2. Device

| Item | Value | Evidence |
|---|---|---|
| Model | Xiaomi AX3600 / R3600 | owner |
| Platform | Qualcomm IPQ807x, ARM64 | owner |
| Original firmware | Xiaomi 3.0.22 release, country code PL | owner |
| Original U-Boot (as reported by the stock firmware) | 1.0.2; retained | owner |
| Installed firmware | OpenWrt 25.12.6, revision r33311-981c978eff | owner |
| Kernel | 6.12.112 | owner |
| Target / board | `qualcommax/ipq807x` / `xiaomi,ax3600` | owner |
| Hostname | `xiaomi02` (repository identifier stays `xiaomi_02`) | owner |
| Timezone | `Europe/Warsaw` requested; not verified | owner |
| Package manager | `apk` | owner |
| Root filesystem | SquashFS | owner |
| Persistent overlay | UBIFS, read/write, 174 MiB, 169.3 MiB available after installation | owner |
| NAND geometry | page 2048 bytes, eraseblock 131072 bytes | owner |

## 3. Initial Lab connectivity — PASS (owner)

`xiaomi_02` was disconnected from the existing home network and connected to `hap`
(`xiaomi_01` kept serving the home network):

- `xiaomi_02` WAN → `hap` `ether2` (Lab access port, VLAN 60);
- lease `10.69.60.197` from `dhcp60-lab`;
- Ethernet 100 Mbps full duplex (limited by `hap`);
- ICMP 0% packet loss, HTTP 200 OK; wired-to-wireless connectivity within the Lab verified.

## 4. Migration tooling — PASS (owner)

- **XMiR-Patcher:** <https://github.com/openwrt-xiaomi/xmir-patcher>, commit `16a46e3`,
  working directory `~/Downloads/xiaomi_02/xmir-patcher/` (outside Git).
- **Native macOS attempts abandoned:** the existing pyenv Python installations were x86_64;
  the system ARM64 Python 3.9.6 had LibreSSL and libssh2 compatibility issues. No change to
  global Python installations or the pyenv configuration was required.
- **Docker (used successfully, AD-26):** image `xmir-patcher:local`, platform `linux/arm64`,
  base image `python:3.12-slim-bookworm`, working directory bind-mounted at `/app`, no
  privileged container, Python dependencies isolated inside the container.
- Docker Desktop initially reached the Internet but not the local router; local network
  access was restored through macOS permissions.

**Docker is the preferred, reproducible approach for future Xiaomi migrations** (AD-26). The
Dockerfile, tool configuration, temporary credentials, tokens and exploit payloads are not
stored in the repository.

## 5. Factory firmware SSH unlock — PASS (owner)

- SSH enabled directly on stock firmware 3.0.22 with the XMiR-Patcher smartcontroller method.
- No firmware downgrade and no bootloader replacement were required.
- Dropbear SSH access verified.

## 6. Stock firmware backup — PASS with limitations

Created after the SSH unlock and before installing OpenWrt. Local only (never in Git):

- `~/Downloads/xiaomi_02/xmir-patcher/backups/` (original, with `SHA256SUMS`);
- `~/Downloads/xiaomi_02/xiaomi02-stock-3.0.22-backup/` (copy, with an identical
  `SHA256SUMS`).

Partition layout (owner, from the previously collected `/proc/mtd` and `ubinfo -a` output):
`mtd0`–`mtd15` are the 16 physical MTD partitions; `mtd16` (kernel), `mtd17` (root
filesystem) and `mtd18` (data) are exports of logical UBI volumes. All 16 physical partitions
were exported with the expected sizes.

| File | Size in bytes | Type |
|---|---:|---|
| `mtd0_0SBL1.bin` | 1048576 | physical |
| `mtd1_0MIBIB.bin` | 1048576 | physical |
| `mtd2_0QSEE.bin` | 3145728 | physical |
| `mtd3_0DEVCFG.bin` | 524288 | physical |
| `mtd4_0RPM.bin` | 524288 | physical |
| `mtd5_0CDT.bin` | 524288 | physical |
| `mtd6_0APPSBLENV.bin` | 524288 | physical |
| `mtd7_0APPSBL.bin` | 1048576 | physical |
| `mtd8_0ART.bin` | 524288 | physical |
| `mtd9_bdata.bin` | 524288 | physical |
| `mtd10_crash.bin` | 524288 | physical |
| `mtd11_crashsyslog.bin` | 524288 | physical |
| `mtd12_rootfs.bin` | 37486592 | physical |
| `mtd13_rootfs1.bin` | 37486592 | physical |
| `mtd14_overlay.bin` | 32243712 | physical |
| `mtd15_rsvd0.bin` | 524288 | physical |
| `mtd16_kernel.bin` | 4317184 | logical UBI volume (kernel) |
| `mtd17_ubirootfs.bin` | 25522176 | logical UBI volume (root filesystem) |
| `mtd18_data.bin` | 0 | logical UBI volume (data); empty export, not a missing partition |
| `ubi1_0_data.bin` | 25649152 | additional direct UBI data backup |

Verification:

- **owner:** all 19 original files passed the SHA-256 manifest check; SBL1 contains
  non-empty binary data, APPSBL contains an ELF signature, ART contains device-specific
  calibration and identification data.
- **local (2026-12-05):** both `SHA256SUMS` manifests are identical and list 20 files (the 19
  originals plus `ubi1_0_data.bin`); `shasum -a 256 -c` reports **20/20 OK** for the original
  set and for the copy; all file sizes match the table above.
- **local:** `ubi1_0_data.bin` is 25649152 bytes (as expected), SHA-256
  `aeaae41720f0e9b410cb9dce1012896cc4d6f97e3a3b53f6d971966f629fe162`.

The other per-file checksums are kept in the local manifests and are not reproduced here.

NAND inspection (owner): `ubi0` and `ubi1` have 0 bad physical eraseblocks; maximum erase
counter `ubi0` 1, `ubi1` 29; all inspected UBI volumes reported OK; the performed `dmesg`
check found no ECC or I/O errors.

**Limitations:**

- The backup is not a pristine pre-unlock factory image (taken after the SSH unlock).
- `ubi1_0_data.bin` was taken from a running filesystem.
- No backup restore and no TFTP recovery has been tested.
- An original vendor recovery image has not yet been prepared.
- OpenWrt changes the original MTD layout; the original stock boot slot must **not** be
  assumed recoverable after the sysupgrade.
- The ART partition contains device-specific identification data: the dumps are sensitive
  and must stay outside Git.
- `xiaomi_02` is **not** recovery-ready (§12).

## 7. OpenWrt images — PASS

Local directory `~/Downloads/xiaomi_02/openwrt/` (outside Git), official release images:

| Image | Size in bytes | SHA-256 |
|---|---:|---|
| `openwrt-25.12.6-qualcommax-ipq807x-xiaomi_ax3600-initramfs-factory.ubi` | 14942208 | `994f415609a058ee44ab4fa92712c0cdb4e754aabb0abb0a70a0d0d9652ec357` |
| `openwrt-25.12.6-qualcommax-ipq807x-xiaomi_ax3600-squashfs-sysupgrade.bin` | 13568268 | `b4d26d71e913a12e9f35a362cc360d8de9e513563b8bbe1e7c8dc43796726729` |

- **owner:** both images passed the official SHA-256 manifest check. The factory image was
  read back over SSH after the transfer to the device and showed the same checksum (the stock
  firmware lacks `sha256sum`).
- **local (2026-12-05):** `shasum -a 256 -c SHA256SUMS.ax3600`: both images **OK**; the
  values above were computed locally and match the supplied factory checksum. The manifest
  also lists two images that were not downloaded (`initramfs-uImage.itb`,
  `squashfs-factory.ubi`); these report "not found", which is expected. The manifest's own
  authenticity (signature) was not verified.

## 8. Temporary physical Lab isolation — PASS (owner, temporary)

Before flashing:

- other Lab clients disconnected;
- `dhcp60-lab` **disabled** on `hap`;
- the admin MacBook set to the temporary static IP `10.69.60.199/24`;
- the physical uplink `hex` `ether3` ↔ `hap` `ether1` **disconnected**;
- `xiaomi_02` remained on `hap` `ether2`.

Isolation verified: MacBook → `hap` 0% loss; MacBook → `xiaomi_02` 0% loss; MacBook → `hex`
100% loss; Docker → `xiaomi_02` HTTP 200.

After the first OpenWrt boot: the `xiaomi_02` cable moved from WAN to `lan2`; the MacBook
temporary static IP changed to `192.168.1.100/24`; `xiaomi_02` reachable at `192.168.1.1`.

The MacBook then lost Internet connectivity when switching Wi-Fi networks because macOS
kept the static Wi-Fi configuration. Returning the Wi-Fi interface to DHCP was instructed;
**successful restoration has not been reported**.

This temporary Lab topology does not replace the documented production topology; the
verified `hap` configuration remains the one in `hap-vlan-ready-7.24.7.rsc`
(`architecture.md` §3.10). No export of the temporary `hap` state was taken.

### Safe restoration order for `hap` (planned 2026-12-05)

1. Disconnect `xiaomi_02` from `hap`, **or** verify that its DHCPv4, DHCPv6 and router
   advertisement services are disabled (otherwise it acts as a rogue DHCP server and router
   in Lab VLAN 60).
2. Remove the temporary static addressing from the MacBook (`10.69.60.199/24`,
   `192.168.1.100/24`) and restore DHCP. `10.69.60.199` lies inside the Lab DHCP pool
   (`.100`–`.199`) and must not remain configured statically.
3. Re-enable `dhcp60-lab` on `hap`.
4. Reconnect `hap` `ether1` to `hex` `ether3`.
5. Verify normal Lab and Management connectivity (Lab lease from `hap`, Lab Internet egress,
   Management access to `hex` and `hap`, `infra_node` SSH path).

### Actual restoration sequence (executed 2026-12-06, owner)

The restoration was not executed in the exact order of the five-step plan above. Actual
sequence:

1. `xiaomi_02` DHCPv4/DHCPv6 (`dnsmasq`, `odhcpd`), DNS and RA services disabled.
2. Temporary `xiaomi_02` `lan2` ↔ `hap` `ether2` connection removed.
3. `xiaomi_02` WAN connected to `hex` `ether2`.
4. MacBook DHCP restored; Management connectivity validated.
5. `hap` `ether1` connected to `hex` `ether3`.
6. `dhcp60-lab` re-enabled on `hap`.
7. Lab and Management connectivity validated.

The safety intent of the plan was preserved: `xiaomi_02` could no longer act as a DHCP server
or router in Lab VLAN 60 before `dhcp60-lab` was re-enabled (steps 1–2), and the MacBook's
static addressing was removed (step 4). Unlike the plan, `hap` was reconnected to `hex`
before `dhcp60-lab` was re-enabled. A MacBook on `Zeon-Lab` later received `10.69.60.196` and
reached the gateway and the Internet (§21). The `infra_node` SSH path was not separately
re-tested in this checkpoint.

## 9. OpenWrt installation — PASS (owner)

Initial installation (initramfs):

- original active slot: rootfs `mtd12`, overlay `mtd14`;
- target: the inactive `mtd13` / `rootfs_1` (37486592 bytes);
- `ubiformat` completed with exit code 0; boot selection switched to the alternative slot;
- the OpenWrt initramfs booted; SSH access verified.

Permanent installation:

- sysupgrade image compatibility check successful;
- clean sysupgrade without preserving configuration;
- booted into the permanent SquashFS + UBIFS overlay; ICMP 0% packet loss;
- SSH access restored after the expected host key change.

The original bootloader was retained. The installed OpenWrt uses an MTD layout different from
the Xiaomi stock firmware.

### OpenWrt configuration at checkpoint 1 (owner, 2026-12-05; temporary defaults, superseded by §15–§20)

| Item | State |
|---|---|
| Hostname | `xiaomi02` |
| LAN | `192.168.1.1/24`; `br-lan` = `lan1`, `lan2`, `lan3`; `lan2` connected to `hap` `ether2` |
| WAN | `wan` DHCP client, `wan6` DHCPv6 client |
| Wireless | all three default wireless interfaces disabled |
| LAN DHCPv4 server | **still configured (active)** |
| LAN DHCPv6 and router advertisements | **still configured (active)** |
| Dropbear | port 22; `PasswordAuth` on; `RootPasswordAuth` on |
| Root password | setup instructed during initial hardening; **not independently verified** |
| SSH keys | not installed yet (Block 25 pending) |

At checkpoint 1, **`xiaomi_02` DHCP had NOT been disabled**; only the `hap` Lab DHCP was
disabled during the physical isolation (§8). Since checkpoint 2 the services are disabled
(§20).

## 10. Topology: temporary, current and target

| Aspect | Temporary (checkpoint 1, 2026-12-05) | Current, interim (checkpoint 2, 2026-12-06) | Target (AD-16, unchanged) |
|---|---|---|---|
| `xiaomi_02` uplink | `lan2` → `hap` `ether2` (Lab access, 100 Mbps) | `xiaomi_02` WAN → `hex` `ether2`, 1000 Mbps full duplex | `xiaomi_02` via `xiaomi_01` (inter-floor gigabit trunk); `xiaomi_01` on `hex` `ether2` |
| Tagging | untagged | tagged 10, 20, 30, 40, 99; no PVID, no untagged membership | tagged 10, 20, 30, 40, 99 |
| `xiaomi_02` address | `192.168.1.1/24` (OpenWrt default) | Management `10.69.99.4/24` on `br-trunk.99` | Management `10.69.99.4/24` |
| `hap` uplink | disconnected from `hex` | `hex` `ether3` ↔ `hap` `ether1` | unchanged |
| Lab DHCP (`dhcp60-lab`) | disabled | enabled | enabled (AD-12) |
| `xiaomi_01` | stock, home router | stock, home router (`10.69.99.3` planned) | OpenWrt Layer 2 AP (roadmap step 7) |

Physical topology at checkpoint 2 (owner, 2026-12-06; state **before the WAN migration** —
current topology: `wan-migration.md` §2):

```text
ZTE MC889 -- xiaomi_01 (stock firmware, production router) -- hex ether1 (WAN)
hex ether2 -- xiaomi_02 WAN   (interim, tagged 10, 20, 30, 40, 99)
hex ether3 -- hap ether1      (tagged 60, 99)
hex ether4 -- infra_node      (access VLAN 50)
```

The direct `xiaomi_02` → `hex` `ether2` connection is **exclusively an interim migration
topology** while `xiaomi_01` remains the stock production router. The AD-16 target topology is
unchanged. The existing addressing and DHCP ownership model is preserved: `hex` DHCP for VLANs
10, 20, 30, 40, 50, 70 and 99, `hap` DHCP for Lab VLAN 60 only; the Xiaomi access points
provide no DHCP, DNS, RA or routing (AD-28).

Update 2026-12-06: the `xiaomi_01` column above describes the state before the WAN migration
(`wan-migration.md` §2) and before the `xiaomi_01` OpenWrt installation. The current temporary
provisioning topology is described in §27.

## 11. Agreed wireless architecture (checkpoint 1; deployed on `xiaomi_02`, §17)

The Xiaomi AX3600 devices operate as VLAN-aware Layer 2 access points (AD-10), using all three
radio modules (AD-25):

| Parameter | `radio0` | `radio1` | `radio2` |
|---|---|---|---|
| Role | Dedicated IoT | Primary | Guest |
| Frequency | 2.4 GHz | 5 GHz | 2.4 GHz |
| Standard | Wi-Fi 4 | Wi-Fi 6 | Wi-Fi 6 |
| MIMO | 1x1 | 4x4 | 2x2 |
| Channel width | HT20 | HE80 | HE20 |

| SSID | VLAN | `radio0` | `radio1` | `radio2` |
|---|---:|---|---|---|
| Work | 10 | No | Yes | No |
| Home | 20 | No | Yes | No |
| IoT | 30 | Yes | No | No |
| Guest | 40 | No | Yes | Yes |
| Management | 99 | No | Yes | No |

Six SSID instances represent five logical SSIDs, consistent with `target-architecture.md` §7
(IoT 2.4 GHz only; Guest 2.4 and 5 GHz; Work, Home and Management 5 GHz; Management visible,
AD-23). Operational SSID names use the `Zeon-` prefix (AD-27, §17).

- **IoT security:** WPA2-PSK AES/CCMP; no WPA3; no 802.11r; 20 MHz channel width.
- **`radio0` band:** the collected PHY capabilities show that `radio0` supports 2.4 GHz and
  5 GHz; it is used as the dedicated IoT radio on 2.4 GHz, HT20 (agreed). Its practical
  coverage, stability and coexistence with `radio2` are **pending validation**.
- **Status 2026-12-06:** channels, regulatory country and transmit power are configured on
  `xiaomi_02` (§17). Roaming (802.11k/v/r, U7) and cross-AP Guest isolation (U8) remain
  pending.

## 12. Recovery status — not recovery-ready

- The stock backup (§6) is local only, not pristine, and has never been restored.
- TFTP recovery is untested; no vendor recovery image has been prepared.
- The stock boot slot is not assumed recoverable after the sysupgrade.
- OpenWrt configuration backups exist locally since 2026-12-06 (§23); **no restore has been
  tested**. No sanitized configuration snapshot exists.
- Since checkpoint 2 the only administrative path is SSH from the Management VLAN (§19); the
  temporary recovery LAN has been removed and LAN1–LAN3 are administratively down (§16). No
  documented or tested recovery path exists for a lost `xiaomi_02` Management VLAN or trunk
  configuration (state at checkpoint 2).
- Recovery documentation and restore validation are pending (`recovery.md`).
- **Update M8c (2026-12-06):** Failsafe **access** on LAN1 via the temporary `hap` Recovery
  Gateway is documented and tested (§26, `recovery.md` Procedure F); configuration repair and
  restore from Failsafe remain untested.

## 13. Pending work (checkpoint 1 list, status 2026-12-06)

1. Block 25: install the existing infrastructure Ed25519 public key `home_infra_wroclaw_01`.
   — **done** (§19).
2. Block 26: disable SSH password authentication after verifying key-based access. —
   **done** (§19).
3. Configure the VLAN-aware bridge and the tagged WAN trunk (10, 20, 30, 40, 99). — **done**
   (§16).
4. Configure the static management IP `10.69.99.4/24`. — **done** (§15).
5. Restrict management services to the authorized management network. — **done** (§19).
6. Disable unnecessary DHCP, DNS, RA and routing services on `xiaomi_02`. — **done** (§20).
7. Configure all three radios and six SSID instances representing five logical SSIDs. —
   **done** (§17).
8. Implement Guest client isolation. — **done on `xiaomi_02`**, validation limited (§18);
   cross-AP open (U8).
9. Restore the temporary `hap` changes and Lab DHCP (§8 order). — **done** (§8).
10. Reconnect `hap` to `hex`. — **done** (§8).
11. Connect `xiaomi_02` to `hex` `ether2` (interim topology). — **done** (§10).
12. Verify VLAN connectivity and firewall isolation. — **partly done** (§21; not a complete
    matrix).
13. Verify wireless security and roaming. — security configured (§17); roaming **open**.
14. Verify configuration persistence after reboot. — **done** for the tested configuration
    (§22).
15. Create sanitized configuration snapshots. — **open**.
16. Complete recovery documentation and backup validation. — backups verified (§23); restore
    and recovery procedure **open**.

## 14. Open risks and missing evidence (checkpoint 1, status 2026-12-06)

- **Rogue DHCP/RA:** resolved — the `xiaomi_02` DHCP, DNS and RA services were disabled and
  the `lan2` ↔ `hap` connection removed before `dhcp60-lab` was re-enabled (§8, §20).
- **Address conflict:** resolved — the MacBook uses DHCP again (Lab lease `10.69.60.196`).
- **SSH exposure:** password and root-password authentication are disabled and key access is
  verified (§19). The root password change is still **not independently confirmed**.
- **`hap` drift:** the temporary isolation is reverted, but the running `hap` configuration now
  differs from `hap-vlan-ready-7.24.7` in its SSIDs and Management password (§24); no new
  export has been taken.
- **Timezone and gigabit link:** resolved — `Europe/Warsaw` with correct time after reboot
  (§15); WAN link 1000 Mbps full duplex (link negotiation only, no throughput measured).
- **Open:** see §25.

## 15. Final configuration (checkpoint 2, owner, 2026-12-06)

Platform and packages (installation evidence in §2–§9 unchanged):

- OpenWrt 25.12.6, r33311-981c978eff, kernel 6.12.112, `qualcommax/ipq807x`,
  `xiaomi,ax3600`, package manager `apk`.
- Additionally installed: `ip-bridge` 6.18.0-r2. Package indexes downloaded with
  `apk update`; **no general package upgrade** was performed.
- Relevant versions: `netifd` 2026.02.26~cbb83a18-r2, `wifi-scripts` 1.0-r1,
  `hostapd-common` 2025.08.26~ca266cc2-r6, `wpad-basic-mbedtls` 2025.08.26~ca266cc2-r6.
- APK cache warnings after reboot were observed; they do not indicate missing installed
  packages.

Management addressing:

| Device | Management IP |
|---|---|
| `hex` | `10.69.99.1` |
| `hap` | `10.69.99.2` |
| `xiaomi_01` | `10.69.99.3` (planned) |
| `xiaomi_02` | `10.69.99.4` (active) |

`xiaomi_02`: hostname `xiaomi02`; `10.69.99.4/24` on logical interface `management`
(L3 device `br-trunk.99`); default gateway and DNS `10.69.99.1`; timezone `Europe/Warsaw`;
NTP client enabled, NTP server disabled; correct local time confirmed after reboot.

Operational role (AD-28): managed Layer 2 access point. `xiaomi_02` performs **no** IP
routing, NAT, DHCP service, DNS service or IPv6 router advertisements. `hex` provides routing,
firewall enforcement, DNS and DHCP for the production VLANs; Lab DHCP stays exclusively on
`hap`.

## 16. VLAN trunk and physical port policy (owner)

Bridge `br-trunk`: type bridge, VLAN filtering enabled, `bridge_empty` enabled, physical
member `wan`.

| VLAN | Purpose | `wan` membership | Logical interface | Device | Protocol |
|---:|---|---|---|---|---|
| 10 | Work | tagged | `work` | `br-trunk.10` | none |
| 20 | Home | tagged | `home` | `br-trunk.20` | none |
| 30 | IoT | tagged | `iot` | `br-trunk.30` | none |
| 40 | Guest | tagged | `guest` | `br-trunk.40` | none |
| 99 | Management | tagged | `management` | `br-trunk.99` | static |

- The default `wan` and `wan6` DHCP client interfaces were removed.
- VLANs 50, 60 and 70 are not configured on the `xiaomi_02` trunk.
- Runtime `bridge vlan show`: `wan` carries exactly VLANs 10, 20, 30, 40 and 99, has no PVID
  and no untagged membership; VLAN 1 is absent; every Wi-Fi interface has its intended access
  VLAN and PVID; the configuration persists after reboot.
- **Not performed:** an active negative test injecting untagged frames into the trunk.

Temporary recovery network removed after Management connectivity was validated: `network.lan`,
the `br-lan` device, the LAN firewall zone and `dhcp.lan`. `192.168.1.1/24` and its route are
absent. The removal ran under a 180-second automatic rollback safeguard; a new Management SSH
session was established and the rollback disarmed.

| Port | Role |
|---|---|
| WAN | tagged VLAN trunk |
| LAN1 | unused, administratively down, outside any bridge |
| LAN2 | unused, administratively down, outside any bridge |
| LAN3 | unused, administratively down, outside any bridge |

Verified after reboot with `ip link show` and `bridge vlan show`. **Not performed:** a
physical cable attachment test on the disabled LAN ports.

> **Update 2026-12-08 (§29, I20, AD-41):** `lan1` and `lan2` are now untagged Home VLAN 20
> access ports in `br-trunk`; `lan3` stays unused. The table above is the state of 2026-12-06. Only **unused** LAN ports are disabled (AD-28); the
tagged inter-AP LAN trunk required on `xiaomi_01` by the AD-16 target is not affected.

## 17. Wireless (owner)

All default OpenWrt wireless interfaces were removed.

| Radio | Band | Configured channel | Width | Country | Role |
|---|---|---|---|---|---|
| `radio0` | 2.4 GHz | 1 | HT20 | PL | IoT (dedicated 1x1) |
| `radio1` | 5 GHz | 36 | HE80 | PL | Work, Home, Guest, Management (main 4x4 Wi-Fi 6) |
| `radio2` | 2.4 GHz | 11 | HE20 | PL | Guest (additional 2x2 Wi-Fi 6) |

| UCI section | Runtime interface | SSID | VLAN |
|---|---|---|---|
| `ap_iot` | `phy0-ap0` | `Zeon-IoT` | 30 |
| `ap_work` | `phy1-ap0` | `Zeon-Work` | 10 |
| `ap_home` | `phy1-ap1` | `Zeon-Home` | 20 |
| `ap_guest5` | `phy1-ap2` | `Zeon-Guest` | 40 |
| `ap_management` | `phy1-ap3` | `Zeon-Management` | 99 |
| `ap_guest24` | `phy2-ap0` | `Zeon-Guest` | 40 |

All six AP interfaces were observed in the correct VLANs. Runtime interface names are
**observed** names; they are not assumed to stay stable across future firmware releases. All
SSIDs are visible (AD-23, AD-27).

**Security:** all six APs use WPA2-PSK with AES/CCMP (UCI `encryption` `psk2+ccmp`); WPS push
button disabled. Credential policy (values never recorded anywhere in the repository):

| SSID | Credential |
|---|---|
| `Zeon-Work` | independent 16-character password |
| `Zeon-Home` | independent 16-character password |
| `Zeon-IoT` | independent 8-character password |
| `Zeon-Guest` | independent 8-character password, shared by both Guest radios |
| `Zeon-Management` | independent, randomly generated 32-character password (AD-18, AD-23); shared with `hap` |

**Regulatory observation (known, not resolved):** all three UCI radios are set to country PL.
After reboot the global regulatory domain is PL / DFS-ETSI and `phy1` and `phy2` report PL,
but `iw reg get` displays US for `phy0`. Kernel log lines show that the ath driver first
loads US (EEPROM regdomain `0x0`) and then applies PL dynamically (regdomain `0x8268`,
"dynamically updated by user"). Effective `phy0` 2.4 GHz restrictions: channels 1–13
available, channel 14 disabled, maximum displayed power 20 dBm; IoT operates on channel 1,
20 MHz, 20 dBm. The PL configuration is retained; EEPROM, ART, calibration data and radio
firmware are not modified. This is a documented display discrepancy, **not** a resolved driver
issue and **not** independently certified regulatory compliance.

**Primary-channel observation:** `radio1` is configured for channel 36; after reboot the
observed primary channel is 40 (80 MHz, center 5210 MHz, 23 dBm). hostapd logged "Switch own
primary and secondary channel to get secondary channel with no Beacons from other BSSes". The
occupied 80 MHz block is unchanged; the behavior is consistent with hostapd reacting to
neighboring BSSes. No corrective change was made. `radio2` operates on channel 11, 20 MHz,
20 dBm.

## 18. Guest client isolation (owner, AD-30)

Both Guest UCI sections set `isolate=1` (client isolation within each BSS) and
`bridge_isolate=1` (Linux bridge port isolation between the Guest radio interfaces).

| Interface | `isolated` | `hairpin` |
|---|---|---|
| `phy1-ap2` (Guest 5 GHz) | on | off |
| `phy2-ap0` (Guest 2.4 GHz) | on | off |
| `wan` | off | off |

**Initial issue:** after the first UCI change and `wifi reload`, both Guest bridge ports
reported `isolated=0`. Diagnostics: `bridge_isolate` is in the installed wireless schema; the
UCI value is preserved; `ubus` `network.wireless status` shows `bridge_isolate: true`; the
installed netifd `wireless-device.uc` maps it to device isolation; the kernel supports bridge
port isolation. A manual runtime diagnostic (writing `1` to
`/sys/class/net/<interface>/brport/isolated` for both ports) applied successfully. After a
full reboot both ports reported `isolated=1` without intervention, and two later
`wifi reload` operations preserved it. The failure is no longer reproducible in the performed
tests; the **root cause remains undetermined**. No hotplug script, netifd patch or startup
workaround was installed.

**Practical test:**

1. A first same-SSID client test gave 100% ping loss and incomplete ARP; the band of each
   client was not verified at that time.
2. The Guest 2.4 GHz SSID was temporarily renamed `Zeon-Guest-Test-24` to force radio
   selection; a phone was observed on Guest 5 GHz; the MacBook joined the 2.4 GHz test SSID
   and received `10.69.40.102`; gateway and Internet worked.
3. Ping from the MacBook to the phone's previously observed address `10.69.40.101`: 100% loss,
   ARP incomplete.
4. The original SSID `Zeon-Guest` was restored; both bridge isolation flags remained 1.

The cross-radio result is consistent with the intended isolation. Limits: the phone's
current IP address and awake state were not independently recorded at the moment of the final
test; this is **not** an exhaustive client isolation validation. Cross-physical-AP Guest
isolation remains unresolved (U8) and must be validated after the `xiaomi_01` migration.

## 19. Management plane (owner, AD-29)

**SSH (Dropbear):**

- Administrative user `root`; the existing project SSH public key is installed in
  `/etc/dropbear/authorized_keys` (duplicates removed, file mode 600). No key material or
  fingerprints are recorded here.
- `PasswordAuth` off, `RootPasswordAuth` off; TCP port 22; key-based authentication
  validated multiple times.
- `DirectInterface` `management`: the runtime arguments show `-l br-trunk.99 -p 22 -s -g`,
  and the system log confirms the interface binding. `netstat` may still show `0.0.0.0:22` and
  `:::22`, because the binding is device-based rather than address-based.
- The binding change ran under a 180-second rollback safeguard; a new SSH session was
  established and the rollback disarmed. After a full reboot Dropbear started automatically
  and bound to Management.
- The root password change is **not independently confirmed**; no rotation is claimed.

**HTTP/HTTPS:** `uhttpd` stopped and disabled; LuCI packages remain installed for possible
future use. After reboot: no listener on TCP 80 or 443; TCP 22 is the only listening TCP
service. From Management: TCP 22 succeeds, TCP 80 and 443 are refused. The administrative
interface is SSH only.

**Local firewall (fw4):**

- Defaults: input REJECT, output ACCEPT, forward REJECT.
- Only explicitly configured zone: `management` (network `management`; input REJECT, output
  ACCEPT, forward REJECT).
- Explicit allow rules from Management: TCP 22; IPv4 ICMP echo-request. No HTTP/HTTPS rule.
  No default WAN masquerading or forwarding remains; the temporary permissive LAN zone was
  removed.
- Runtime nftables: input default policy drop with explicit reject handling; loopback and
  established/related accepted; Management input dispatched from `br-trunk.99`; TCP 22 and
  IPv4 echo-request accepted; other new input rejected; forward default drop with reject
  handling; output accept.
- `fw4 check` passed repeatedly, including after the final reboot.

This firewall protects only `xiaomi_02` itself (Layer 3 input). Client traffic in VLANs 10,
20, 30, 40 and 99 is bridged at Layer 2 to `hex`, which enforces the inter-VLAN and Internet
policy.

## 20. IP forwarding and services (owner, AD-28)

`/etc/sysctl.d/99-l2-ap.conf` sets `net.ipv4.ip_forward=0`,
`net.ipv6.conf.all.forwarding=0` and `net.ipv6.conf.default.forwarding=0`; all three runtime
values are 0 after reboot.

| Service | Boot state |
|---|---|
| `dnsmasq` | disabled (also confirmed stopped) |
| `odhcpd` | disabled (also confirmed stopped) |
| `uhttpd` | disabled |
| `dropbear` | enabled |
| `firewall` | enabled |

IPv6 link-local addresses are present on bridge interfaces, so IPv6 is **not** completely
disabled; no routed IPv6 functionality is intended on `xiaomi_02`.

## 21. Functional and security validation (owner, 2026-12-06)

Tests from the MacBook connected to each Wi-Fi network. Work, Home, IoT and Guest are
broadcast only by `xiaomi_02` (`xiaomi_01` still runs stock firmware with its own SSIDs) and
Lab only by `hap`. `Zeon-Management` is broadcast by both `hap` and `xiaomi_02`, and the serving
access point (BSSID) was **not recorded** for every Management test; the Management results
below therefore do not show that each Management test used `xiaomi_02` Wi-Fi. The Management
IP, SSH and security results remain valid.

| Network | VLAN | Observed client IP | Gateway | Internet ICMP | `xiaomi_02` TCP 22 | TCP 80/443 |
|---|---:|---|---|---|---|---|
| Management | 99 | `10.69.99.101` | PASS | previously PASS | allowed | refused |
| Work | 10 | `10.69.10.100` | PASS | PASS | timeout | timeout |
| Home | 20 | `10.69.20.100` | PASS | PASS | timeout | timeout |
| IoT | 30 | `10.69.30.100` | PASS | blocked | timeout | timeout |
| Guest | 40 | `10.69.40.100` | PASS | PASS | timeout | timeout |
| Lab | 60 | `10.69.60.196` | PASS | PASS | timeout | timeout |

All six operational logical SSIDs passed the performed test set. Additional IoT checks: TCP 443
to `1.1.1.1` timed out; a DNS query to `10.69.30.1` returned NOERROR (34 ms). This matches the
restricted IoT Internet policy (`target-architecture.md` §4) as observed behavior; it is not a
complete policy test.

Earlier tests also showed SSH blocked from Work, Home, IoT, Guest and Lab toward the
Management addresses of `hex`, `hap` and `xiaomi_02` and toward `10.69.50.11`. For
`10.69.50.11` a timeout alone does not prove firewall enforcement unless the service is known
to be online at the time. These tests are **not** a complete inter-VLAN isolation matrix.

Occasional Wi-Fi latency spikes were observed (initial ICMP RTT above 250 ms, higher spikes in
earlier tests); the root cause was not investigated (open, §25).

## 22. Reboot persistence — PASS for the tested configuration (owner)

Two full reboots were performed during configuration and hardening. The final reboot
confirmed: Management IPv4 and default route; key-based SSH; Dropbear bound to Management;
tagged-only WAN trunk; correct Wi-Fi VLAN/PVID mapping; VLAN 1 absent; recovery network
absent; LAN1–LAN3 administratively down; Guest bridge isolation on both ports; IPv4 and IPv6
forwarding disabled; `dnsmasq`, `odhcpd` and `uhttpd` disabled; `dropbear` and `firewall`
enabled; only SSH listening; `fw4 check` passed; correct system time; no uncommitted UCI
changes.

## 23. Configuration backups (AD-31)

Stored locally on the admin MacBook in `~/Downloads/xiaomi_02/config-backups/`, never in Git.
The archives are **sensitive**: they contain wireless passwords, password hashes, SSH host
private keys and HTTPS private keys.

| File | Bytes | SHA-256 | Evidence |
|---|---:|---|---|
| `xiaomi02-pre-reboot.tar.gz` | 9091 | `386820685d2fe8c961a7e0bfeff6a0f0a4eedb6723304a83a9165ee889668149` | owner (source = destination) and local |
| `xiaomi02-pre-reboot-v2.tar.gz` | 9276 | `9a7b972536f86e315c18748521c5891b00b6847af1a2501239ac9128bbef4457` | owner and local |
| `xiaomi02-installed-packages.txt` | 5535 | `eea3684ca00489c752abcf5c2a0f88cd222f1cf6e5dcc19f093e5d1827a7c1c9` | owner and local |
| `xiaomi02-m8-final.tar.gz` (final, 2026-12-06 00:44:46 CET) | 9144 | `418822872b74093c724be91b0e29524209e6247a8fbc7b2299a5ee85d5763b78` | owner (source = destination) and local |
| `xiaomi02-m8-packages.txt` (final) | 5535 | `eea3684ca00489c752abcf5c2a0f88cd222f1cf6e5dcc19f093e5d1827a7c1c9` | owner (source = destination) and local |
| `xiaomi02-hardening.tar.gz` (intermediate) | 9463 | `2c69353ce8348f7da2e467a9e93136ada5cc884690c3a3c8e23c403c08691026` | local only; presumed intermediate backup after initial SSH hardening and before VLAN configuration (owner, from the configuration workflow; archive not inspected, contents unverified) |

Local verification (2026-12-06): all six files have mode 600; the five supplied checksums
match the files; both package inventories are identical. Archive contents were not
inspected. Restore is **NOT TESTED** for every archive, including the intermediate
`xiaomi02-hardening.tar.gz`, whose purpose is presumed from the workflow, not verified.

- The first archive lacked `/etc/sysctl.d/99-l2-ap.conf`. `/etc/sysctl.d/99-l2-ap.conf` and
  `/etc/sysupgrade.conf` were then added to `/etc/sysupgrade.conf`; their inclusion was
  confirmed with `sysupgrade -l` and an archive listing (owner).
- The final archive listing (owner) includes the network, firewall, wireless, DHCP, Dropbear
  and system configuration, the authorized keys, the SSH host keys, `sysctl.conf`,
  `sysctl.d/99-l2-ap.conf` and `sysupgrade.conf`.
- Backup integrity and readability: **PASS**. Restore: **NOT TESTED**.
- The package inventory is a list, not a backup of package binaries. A sysupgrade backup is
  not assumed to preserve every service enable/disable state, every installed package (e.g.
  `ip-bridge`) or full device recovery capability. Explicit restoration steps for service
  states and required packages are future work.
- The stock flash backups and their limitations (§6, §12) are unchanged.

## 24. `hap` integration (owner, 2026-12-06)

- Physical: `hex` `ether3` ↔ `hap` `ether1`; the temporary `xiaomi_02` `lan2` ↔ `hap` `ether2`
  connection is removed. `hap` Management `10.69.99.2`, Lab `10.69.60.2`; `dhcp60-lab`
  re-enabled; Lab DHCP stays exclusively on `hap`.
- SSIDs renamed (AD-27): `wlan1` and `wlan2` `Zeon-Lab`, `wlan-mgmt` `Zeon-Management`.
  Existing security profiles `homelab-security` and `management-security` kept; the Lab
  password is unchanged.
- The `hap` Management password was changed to the shared 32-character `xiaomi_02` Management
  password (operator confirmed the change; no separate length audit recorded). The Management
  SSID and its credential are shared by both access points.
- Channel configuration unchanged.
- **Not implemented or validated:** seamless roaming, fast roaming, 802.11r.
- `hap-vlan-ready-7.24.7.rsc` predates these changes and is **stale for the SSID names**; no
  new export or backup of `hap` has been taken.

## 25. Remaining work (Milestone 8 in progress)

- `xiaomi_01` OpenWrt migration (roadmap step 7) and the transition from the interim
  topology to the AD-16 target topology. Progress 2026-12-06: firmware installation done
  (§27); Layer 2 AP configuration, Failsafe access test, AD-16 cutover and acceptance open.
- Guest isolation between `xiaomi_01` and `xiaomi_02` (U8).
- Full inter-VLAN firewall validation matrix.
- Dedicated negative test of untagged ingress on the trunk.
- Physical attachment test on the disabled LAN ports, if required by acceptance criteria.
- Complete device recovery and configuration restore procedure, incl. validation of service
  state and package restoration. Failsafe **access** independent of the Management VLAN is
  tested (M8c, §26); overlay mounting, configuration repair and archive restore in Failsafe
  are not tested.
- Management Wi-Fi roaming behavior (and 802.11k/v/r evaluation, U7).
- Wi-Fi latency and RF optimization.
- `phy0` regulatory domain display discrepancy.
- Confirmation of the root password rotation.
- More exhaustive same-BSS and cross-radio Guest client tests, if required.
- Sanitized OpenWrt configuration snapshots (requires a reviewed approach; the sanitizer
  handles RouterOS only).
- Fresh `hap` export and backup after the SSID and Management password change. — **done**
  in M8c (`hap-zeon-ready-7.24.7`, §26); `hap` binary backup restore not tested.
- U-Boot/TFTP recovery and full stock firmware restoration (not tested).
- Note (2026-12-06): the direct ZTE WAN migration (roadmap step 8) was executed before step 7
  (`wan-migration.md`); the `xiaomi_01` migration (M8d) is next.

## 26. Backup and recovery validation (M8c, owner, 2026-12-06)

**`xiaomi_02` configuration backup** (§23): final archive `xiaomi02-m8-final.tar.gz`
(9144 bytes, SHA-256 `418822872b74093c724be91b0e29524209e6247a8fbc7b2299a5ee85d5763b78`,
mode 600), created with `sysupgrade -b`; archive readability and matching source/destination
checksums verified (owner); checksum, size and mode re-verified locally. Package inventory
`xiaomi02-m8-packages.txt` (5535 bytes, SHA-256
`eea3684ca00489c752abcf5c2a0f88cd222f1cf6e5dcc19f093e5d1827a7c1c9`, mode 600). Contents (owner):
network, firewall, DHCP, wireless and Dropbear configuration, authorized keys, the custom L2
forwarding sysctl file and `sysupgrade.conf`. The archive is sensitive (credentials, private
host keys, password hashes) and stays outside Git. It is not a firmware or flash image; the
package inventory holds no binaries; package installation and service enablement may need
separate restoration. **Restore NOT TESTED.** Stock firmware backups (§6) remain available;
full stock restoration NOT TESTED.

**`hap` backup and snapshot:** `hap-zeon-ready-7.24.7.backup` (AES-SHA256 requested with a
locally supplied password; creation confirmed; decryption and restore **not tested**) and raw
export `hap-zeon-ready-7.24.7.rsc`, both local only, mode 600, ignored by Git. Sanitized
snapshot `network/hap/observed/hap-zeon-ready-7.24.7.rsc` (SHA-256
`5f9dc16d3d30b2327719bc655e014f5a10431495b03a7261cd89ed3693a2f832`; equal to the sanitizer
output of the raw export, verified locally). Comparing the sanitized exports with
`hap-vlan-ready-7.24.7.rsc`, the only differences are the export timestamp and the SSIDs `wlan1` and `wlan2` `Lab` →
`Zeon-Lab` and `wlan-mgmt` `Management` → `Zeon-Management` (verified locally). Sanitized
exports cannot establish equality or correctness of hidden credentials (e.g. the shared
Management password). Before the recovery test (owner): sanitizer 15/15 files passed, unit
tests 60/60, raw exports and backups ignored by Git.

**Failsafe investigation and test:** the Failsafe parameters were derived from the installed
firmware (preinit scripts, button handlers, board configuration, Device Tree LED aliases, GPIO
button driver). Using `hap` as a temporary SSH jump host (AD-32; `hap` `ether5` ↔ `xiaomi_02`
LAN1, MacBook on a temporary `Zeon-Recovery` SSID), Failsafe was activated by watching for
the preinit UDP broadcast (port 4919) and briefly pressing Reset; root SSH to
`192.168.1.1` succeeded, and the Failsafe state (hostname `OpenWrt-failsafe`,
`/tmp/failsafe`, only `lan1` up, read-only SquashFS root, overlay not mounted, temporary
Dropbear) was confirmed. Full procedure, observations, rollback and manual cleanup:
`recovery.md` Procedure F.

**Post-Failsafe acceptance of `xiaomi_02` (owner):** normal boot and SSH key authentication;
hostname `xiaomi02`; `10.69.99.4/24` with gateway `10.69.99.1`; WAN trunk up with tagged VLANs
10, 20, 30, 40 and 99; LAN1–LAN3 administratively down; all six AP interfaces correctly
mapped (`Zeon-Work`, `Zeon-Home`, `Zeon-IoT`, `Zeon-Guest` 5 GHz and 2.4 GHz,
`Zeon-Management`); no IPv4 address on non-Management VLANs; both Guest bridge isolation flags
1; IPv4 and IPv6 all/default forwarding disabled; `dnsmasq`, `odhcpd`, `uhttpd` disabled;
`dropbear` and `firewall` enabled; only TCP 22 listening; `DirectInterface=management` with
runtime binding to `br-trunk.99`; `PasswordAuth` and `RootPasswordAuth` off; public-key
authentication confirmed in the logs; `fw4 check` PASS; no pending UCI changes; correct date.
These listed checks passed; byte-for-byte equality of the filesystem or configuration archive
is **not** claimed.

**Post-Failsafe acceptance of `hap` (owner):** `wlan-mgmt` restored to `Zeon-Management`; the
MacBook returned to Management (`10.69.99.101`); ping to `hex`, `hap` and `xiaomi_02` 5/5
each, 0% loss; `ether1` tagged trunk, `ether2`–`ether5` access VLAN 60, VLAN 99 unchanged,
`Zeon-Lab` on both radios, no recovery address or route, IP forwarding disabled. The post-test
export `hap-post-failsafe-7.24.7.rsc` (local only, mode 600) differs from `hap-zeon-ready`
only in its timestamp (2026-12-06 13:26:36 → 14:25:17; verified locally on the sanitized
form); the duplicate sanitized post-test snapshot was removed and is not kept.

Wi-Fi latency spikes remain an open observation. Scenario status: `recovery.md`
("Recovery scenario status").

## 27. `xiaomi_01` firmware installation checkpoint (M8d I0, owner, 2026-12-06)

The owner reports the installation, and all facts in this section are labelled **owner**.
Nothing here was verified locally: the I0 documentation checkpoint did not access backup or
image files. This checkpoint records the firmware installation only. The `xiaomi_01` Layer 2 AP
configuration has not started. M8d, M8e and Milestone 8 remain **in progress**.

### 27.1 Stock device (owner)

| Item | Value |
|---|---|
| Model | Xiaomi AX3600 / R3600 |
| Architecture | aarch64 |
| Stock firmware | 3.0.22, region PL |
| U-Boot (as reported by the stock firmware) | 1.0.2; retained |
| Original stock address | `192.168.31.1` |
| Original active firmware slot | 0 |
| Stock flash layout | 16 physical MTD partitions; 3 logical UBI volumes |

### 27.2 Unlock and tooling (owner)

- XMiR-Patcher commit `16a46e3`, run with the existing Docker image `xmir-patcher:local`
  (`linux/arm64`, AD-26) in a separate, clean working directory for `xiaomi_01` (outside Git;
  backups under `~/Downloads/xiaomi_01/xmir-patcher/backups/`).
- The smartcontroller exploit enabled SSH on the stock firmware.
- No firmware downgrade and no bootloader replacement.
- The device was physically isolated from production through `hap` (§27.6).

### 27.3 Stock firmware backup — local integrity PASS, recoverability unknown (owner)

Created after the stock SSH unlock and before installing OpenWrt. Two local directory copies,
never in Git:

- `~/Downloads/xiaomi_01/xmir-patcher/backups/`;
- `~/Downloads/xiaomi_01/xiaomi01-stock-3.0.22-backup/`.

Each directory contains 20 BIN files and a `SHA256SUMS` manifest:

- 16 physical MTD partition dumps;
- 2 successfully exported logical UBI volumes;
- 1 empty placeholder `mtd18_data.bin`: as on `xiaomi_02` (§6), XMiR-Patcher failed to
  export that logical volume;
- the data volume read separately from `/dev/ubi1_0` into `ubi1_0_data.bin`
  (25,649,152 bytes).

All 20 SHA-256 checks passed in each directory (20/20).

| File | Size in bytes | Type |
|---|---:|---|
| `mtd0_0SBL1.bin` | 1048576 | physical |
| `mtd1_0MIBIB.bin` | 1048576 | physical |
| `mtd2_0QSEE.bin` | 3145728 | physical |
| `mtd3_0DEVCFG.bin` | 524288 | physical |
| `mtd4_0RPM.bin` | 524288 | physical |
| `mtd5_0CDT.bin` | 524288 | physical |
| `mtd6_0APPSBLENV.bin` | 524288 | physical |
| `mtd7_0APPSBL.bin` | 1048576 | physical |
| `mtd8_0ART.bin` | 524288 | physical |
| `mtd9_bdata.bin` | 524288 | physical |
| `mtd10_crash.bin` | 524288 | physical |
| `mtd11_crashsyslog.bin` | 524288 | physical |
| `mtd12_rootfs.bin` | 37486592 | physical |
| `mtd13_rootfs1.bin` | 37486592 | physical |
| `mtd14_overlay.bin` | 32243712 | physical |
| `mtd15_rsvd0.bin` | 524288 | physical |
| `mtd16_kernel.bin` | 4317184 | logical UBI volume (kernel) |
| `mtd17_ubirootfs.bin` | 25522176 | logical UBI volume (root filesystem) |
| `mtd18_data.bin` | 0 | logical UBI volume (data); empty export |
| `ubi1_0_data.bin` | 25649152 | additional direct UBI data backup |

The owner compared the first 19 file names and sizes with the `xiaomi_02` backup (§6), and they
match. Their **contents are not assumed to be identical**.

**Limited UBI1 evidence (owner):**
- 0 bad physical eraseblocks;
- maximum erase counter 30;
- logical eraseblock size 126976 bytes;
- data volume size 202 LEBs.

This is not a complete NAND health assessment. No UBI0 values and no ECC or `dmesg` check were
reported for `xiaomi_01`.

**Limitations:**

- The checksum checks establish **local file integrity only**, not that the stock firmware can
  be recovered.
- The backup is not a pristine pre-unlock factory image: it was taken after the SSH unlock.
- Both copies are on the same MacBook storage device, so they are **not** independent
  disaster-recovery copies. An independent copy is a site task in `../TODO.md` (roadmap step
  7). The choice of off-device storage is tracked in the root `/TODO.md` ("Backups").
- No stock firmware restore and no TFTP recovery have been tested. No vendor recovery image
  has been prepared.
- OpenWrt changes the original MTD layout. The original stock boot slot must not be assumed
  recoverable.
- The physical dumps include device-specific partitions such as ART. They are sensitive, stay
  outside Git and are never copied to another device.
- The per-file checksums are not recorded in the repository.

### 27.4 OpenWrt installation — PASS (owner)

Official release images; the file names and SHA-256 values are identical to §7:

| Image | SHA-256 |
|---|---|
| `openwrt-25.12.6-qualcommax-ipq807x-xiaomi_ax3600-initramfs-factory.ubi` | `994f415609a058ee44ab4fa92712c0cdb4e754aabb0abb0a70a0d0d9652ec357` |
| `openwrt-25.12.6-qualcommax-ipq807x-xiaomi_ax3600-squashfs-sysupgrade.bin` | `b4d26d71e913a12e9f35a362cc360d8de9e513563b8bbe1e7c8dc43796726729` |

**Local copies (owner, outside Git):**
- Both images and the `sha256sums` manifest were copied to `~/Downloads/xiaomi_01/openwrt/`,
  and both image hashes were verified after copying.
- The factory image was also copied to `~/Downloads/xiaomi_01/xmir-patcher/firmware/`, and its
  SHA-256 was verified again.
- The authenticity (signature) of the manifest was not reported as verified.

1. XMiR-Patcher installation method 200: the factory image was written to the inactive
   `rootfs_1` (stock `mtd13`).
2. The initramfs boot was verified.
3. The sysupgrade image was transferred to the device, and its SHA-256 was verified on the
   device.
4. `sysupgrade -T` returned exit code 0.
5. Clean installation with `sysupgrade -n`, without preserving configuration.
6. A successful reboot was verified.
7. The SSH host key changed, as expected. The owner accepted the new OpenWrt host key and
   recorded it in a local `known_hosts` file outside Git. The key and fingerprint are not
   recorded here.

### 27.5 Installed system (owner)

| Item | Value |
|---|---|
| Firmware | OpenWrt 25.12.6, revision `r33311-981c978eff` |
| Kernel | 6.12.112 |
| Target / board | `qualcommax/ipq807x` / `xiaomi,ax3600` |
| Package architecture / manager | `aarch64_cortex-a53` / apk-tools 3.0.5 |
| Root filesystem | read-only SquashFS |
| Overlay | writable UBIFS, 174 MiB, 169.3 MiB available; persistent filesystem verified |
| OpenWrt flash layout | 13 physical MTD partitions |
| Configuration | clean installation; no Layer 2 AP configuration yet; reachable at `192.168.1.1` (OpenWrt default LAN address) |
| Root password | the initial root password was set, as confirmed by the owner; password authentication has **not** been independently verified |

No OpenWrt configuration backup, package inventory or sanitized snapshot of `xiaomi_01`
exists yet.

### 27.6 Temporary isolated provisioning topology (owner, temporary)

> **Historical (superseded 2026-12-07, §28.1).** The isolated provisioning topology was
> replaced by the final AD-16 topology. The `hap` restoration was completed and verified on
> 2026-12-07 (owner): temporary recovery cable removed, `hap` `ether1` ↔ `hex` `ether3`,
> Management SSH to `10.69.99.2`, `dhcp60-lab` re-enabled on `vlan60-lab` with `pool60-lab`,
> and a MacBook on `Zeon-Lab` obtained `10.69.60.199`.

```text
Production:
ZTE MC889 -- hex ether1 (WAN)
hex ether2 -- xiaomi_02 WAN   (interim, tagged 10, 20, 30, 40, 99)
hex ether3 -- (disconnected; normally hap ether1)
hex ether4 -- infra_node
hex ether5 -- compute_node    (powered off)

Isolated provisioning network (no production connectivity):
hap ether2 -- xiaomi_01 LAN2
xiaomi_01 WAN: disconnected
hap Lab DHCP server (dhcp60-lab): temporarily disabled
xiaomi_01 reachable at 192.168.1.1 from Zeon-Lab (hap)
```

**MacBook addressing on `Zeon-Lab` (owner):**

1. Before `xiaomi_01` was connected:
   - static `10.69.60.199/24`;
   - `hap` reachable;
   - no default route;
   - `hex` and the Internet unreachable.

   `10.69.60.199` lies inside the Lab DHCP pool (`.100`–`.199`), the same lesson as in §8.
2. With stock `xiaomi_01` connected:
   - DHCP `192.168.31.105/24`, router `192.168.31.1`;
   - ping 5/5;
   - no default route.
3. After the initramfs installation: static `192.168.1.100/24`, accessing OpenWrt at
   `192.168.1.1`.
4. After the persistent installation and the initial root password setup, the MacBook was
   returned to production Wi-Fi. Whether the static Wi-Fi addressing was removed is not
   reported.

- This topology is temporary and is **not** the desired state. It must not be changed
  automatically.

**Consequences, following from the reported topology** (not separately tested):

- `hap` has no uplink. Its Management VLAN 99 and its `Zeon-Management` SSID do not reach
  `hex` or any other infrastructure (`target-architecture.md` §9).
- While this topology is in place, the `hap` Lab DHCP server (`dhcp60-lab`) is disabled. The
  default DHCP/RA services of `xiaomi_01` may still be active on the isolated segment; their
  state is not reported (§27.8). Clients on the isolated network may therefore still receive
  a lease. No production connectivity (`hex`, Internet) is available through the isolated
  topology.
- The running `hap` configuration differs from the `hap-zeon-ready-7.24.7` baseline at least
  in the disabled `dhcp60-lab`. No export of this temporary state has been reported.

**Restoration preconditions** (not executed; the restoration is manual and owner-performed):

1. **Physically disconnect** the `xiaomi_01` LAN2 cable from `hap` `ether2` before `hap` is
   reconnected to `hex`. The current DHCP, RA and DNS service state of `xiaomi_01` has not
   been reported. Until it is verified, treat `xiaomi_01` as a potential DHCP/RA source.
2. Remove any temporary static addressing from the MacBook.
3. Reconnect `hap` `ether1` ↔ `hex` `ether3`.
4. Re-enable `dhcp60-lab`.
5. Verify Lab and Management connectivity.

This follows the lessons from the `xiaomi_02` restoration (§8).

### 27.7 Recovery status — `xiaomi_01` not recovery-ready

- No stock firmware restore, TFTP recovery or OpenWrt configuration restore has been tested.
- OpenWrt Failsafe access has **not** been tested on `xiaomi_01`. Procedure F and AD-32 cover
  `xiaomi_02` only.
- The stock firmware and its home-router configuration are no longer installed. The
  `recovery.md` Procedure G rollback to a stock `xiaomi_01` upstream therefore no longer
  applies.

### 27.8 Evidence gaps

- None of the facts in §27.1–§27.6 were verified locally. Backup and image files were not
  accessed in I0.
- The per-file backup checksums are not recorded in the repository.
- NAND health is covered only by the limited UBI1 values (§27.3). No UBI0, ECC or `dmesg`
  evidence was reported for `xiaomi_01`.
- The authenticity (signature) of the image manifest was not reported as verified.
- The current `xiaomi_01` LAN DHCP/RA/DNS state and radio runtime state were not reported.
  They are not inferred from clean-image defaults.
- Whether the MacBook's temporary static Wi-Fi addressing was removed is not reported.
- Password authentication with the root password was not independently verified.
- No export of the temporary `hap` state was reported.

## 28. `xiaomi_01` deployment and AD-16 cutover (M8d/M8e, owner, 2026-12-07)

Owner-reported. Claude verified nothing on a device; the repository-side facts (desired state,
model, tests) are verified locally. Deployment was **manual**: the owner applied the reviewed
stage configuration by hand instead of the automated I3–I6 plan of the provisioning tool,
which is superseded (AD-38, `architecture.md` §4). The I1/I2 tool was used for the bootstrap,
observation, S0 approval and binding, backups and structural validation up to S3 over the
recovery endpoint (`/docs/openwrt-ap-provisioning.md`).

### 28.1 Final physical topology (owner)

```text
ZTE MC889 -- stock PoE injector -- hex ether1 (WAN)
hex ether2 -- xiaomi_01 WAN        (tagged 10, 20, 30, 40, 99)
xiaomi_01 LAN1 -- xiaomi_02 WAN    (tagged 10, 20, 30, 40, 99; inter-AP trunk)
hex ether3 -- hap ether1           (tagged 60, 99)
hex ether4 -- designated Infrastructure access port (VLAN 50)
hex ether5 -- designated Compute access port (VLAN 70)
```

There is no direct connection between `hap` and `xiaomi_01`. Management addresses: `hex`
`10.69.99.1`, `hap` `10.69.99.2`, `xiaomi_01` `10.69.99.3`, `xiaomi_02` `10.69.99.4`. The
AD-16 cutover is complete. This record makes no statement about Infrastructure or Compute
workloads.

### 28.2 Stage results (OpenWrt 25.12.6)

| Stage | Result |
|---|---|
| S0 | factory baseline observed, validated (approved S0, `d6f19f2`) and backed up |
| S1 | system hardening; structurally validated; backed up |
| S2 | network, VLAN, trunk, firewall and management; runtime checked; structurally validated; backed up |
| S3 | Wi-Fi configured with the radios disabled; structurally validated; backed up |
| S4 | temporary recovery access removed (applied together with S5; no separate S4 checkpoint) |
| S5 | Wi-Fi activated, reboot, Management SSH verified, runtime VLAN membership checked, basic client connectivity tested |

The S5 stage marker is present on the device (`desired_sha256`
`90dd0b9a06f52253e15bc6965893d31be904420f9254be9dfad36a7cf896ec87`, tool version
`0.1.0-i1`). A final S5 structural validation through the provisioning CLI was **not
performed** (§28.6).

### 28.3 Final network configuration (owner)

- `br-trunk` contains `wan` and `lan1`; VLAN filtering enabled; both trunk ports carry VLANs
  10, 20, 30, 40 and 99 tagged only, with no native or untagged VLAN.
- `lan2` and `lan3` administratively disabled in the configuration.
- Temporary recovery configuration removed: `br-lan` recovery bridge, recovery network, DHCP
  section, firewall zone, SSH rule and Dropbear instance.
- Management `br-trunk.99`, `10.69.99.3/24`, gateway and DNS `10.69.99.1`.
- IPv4 and IPv6 forwarding disabled; `dnsmasq`, `odhcpd` and `uhttpd` disabled.
- Management firewall permits SSH and IPv4 ICMP echo requests only.
- SSH public-key authentication only; Dropbear `main` with `DirectInterface='management'`;
  Management SSH tested after the final reboot.

### 28.4 Final Wi-Fi configuration (owner)

| Radio | Band | Channel | Mode | SSID | VLAN | Runtime interface |
|---|---|---|---|---|---|---|
| radio0 | 2.4 GHz | 1 | HT20 | Zeon-IoT | 30 | `phy0-ap0` |
| radio1 | 5 GHz | 36 | HE80 | Zeon-Guest | 40 | `phy1-ap0` |
| radio1 | 5 GHz | 36 | HE80 | Zeon-Home | 20 | `phy1-ap1` |
| radio1 | 5 GHz | 36 | HE80 | Zeon-Management | 99 | `phy1-ap2` |
| radio1 | 5 GHz | 36 | HE80 | Zeon-Work | 10 | `phy1-ap3` |
| radio2 | 2.4 GHz | 11 | HE20 | Zeon-Guest | 40 | `phy2-ap0` |

- Country PL; WPA2-PSK with CCMP; WPS disabled; 802.11r disabled.
- Guest AP isolation and bridge isolation enabled; both Guest bridge ports verified with
  `isolated=1`.
- All six wireless interfaces active after the reboot; all six runtime VLAN memberships
  verified.
- `/etc/config/wireless` mode 600. Wi-Fi keys were entered manually and are not stored in
  Git.

### 28.5 Implementation findings

**Offline APK installation.** `ip-bridge 6.18.0-r2` was installed from an offline local
repository. A direct verification of the individual `.apk` reported `UNTRUSTED signature`.
The official repository index `packages.adb`, downloaded separately, verified successfully
against the device's existing trusted APK key, and the installation through that verified
index succeeded **without** `--allow-untrusted`:

```sh
apk --no-network verify /tmp/packages.adb
apk --no-network --repositories-file /dev/null --repository file:///tmp/packages.adb add --simulate ip-bridge=6.18.0-r2
apk --no-network --repositories-file /dev/null --repository file:///tmp/packages.adb add ip-bridge=6.18.0-r2
```

An individual package without a trusted signature of its own is not a corrupted package: in
APK v3 the trust anchor is the signed index, which carries the package hashes.

**Device tooling limits.** The installed `apk` rejected `--network=false`; BusyBox `ip` does
not support `-br`; `stty` is not available; `setsid` is available, and a detached process
survived the SSH disconnection.

**Dropbear binding conflict.** The temporary configuration combined `main` with
`DirectInterface='management'` and the recovery instance with `Interface='lan'`. After a
reboot the recovery instance failed (`Failed listening on '22': Error listening: Address in
use`) and Management SSH returned `Connection refused`, although Management IP connectivity
and trunk forwarding worked. Changing the recovery instance to `DirectInterface='lan'` made
both instances listen on port 22, each bound to its own Linux interface. The recovery instance
was removed in S4. The provisioning model was corrected afterwards (2026-12-07): the S2/S3
recovery overlay now sets `DirectInterface='lan'` (`/docs/openwrt-ap-provisioning.md` §21).
The deployed S2/S3 used the previous model plus this manual correction.

**Manual rollback for S2.** S2 was applied under a temporary shell-based rollback: local
configuration snapshots, a detached process (`setsid`) with a 300-second timeout, `flock`
synchronization and manual confirmation. Survival of the detached process was verified. S2
applied successfully and the rollback was cancelled after the runtime checks and a fresh
recovery SSH session. **Actual restoration by the rollback mechanism was not tested.** The
persistent transaction engine (I3) was not implemented.

**Management endpoint.** The final `backup create` through `scripts.openwrt_ap` was refused
with exit 3 (`device connections through the management endpoint are not authorized in I2`).
The final backup was created directly over authenticated SSH with `sysupgrade -b -`. This is
a known limitation of the CLI (§28.6).

### 28.6 Status of evidence

| Category | Items |
|---|---|
| Practically verified (owner) | stages S0–S3 structurally validated; S2 runtime checks; Management IP and SSH on `xiaomi_01` after the final reboot; `xiaomi_02` Management SSH through the `xiaomi_01` trunk; six active APs; runtime VLAN membership of all six APs; both Guest bridge ports `isolated=1`; internet on Zeon-Home, Zeon-Work and Zeon-Guest; Zeon-IoT association without internet (intended); administrative SSH over Zeon-Management; detached rollback process survival; final backup creation, gzip integrity and tar readability |
| Configured, not independently verified | final S5 structural state (no CLI validation); client BSSID per SSID; DHCP subnet membership for every SSID; the complete firewall policy matrix; inter-AP Guest isolation |
| Intentionally skipped | practical Failsafe test on `xiaomi_01` (AD-37; Failsafe was tested on `xiaomi_02` only) |
| Not tested | restoration by the S2 rollback mechanism; restore of any configuration backup; full archive membership of the final backup |
| Superseded | automated I3–I6 provisioning (transactions, watchdog, marker writing, automated S1–S5) — AD-38 |

### 28.7 Functional acceptance (owner)

Internet speed tests:

| Network | Download Mbps | Upload Mbps |
|---|---:|---:|
| Zeon-Home | 243 | 7.14 |
| Zeon-Guest | 207 | 6.07 |
| Zeon-Work | 228 | 7.55 |

High latency under load was observed, indicating possible bufferbloat. The bottleneck has not
been established (5G WAN, `hex` queueing or Wi-Fi are not distinguished).

### 28.8 Backups (local only, outside Git; AD-31)

Location `~/Downloads/xiaomi_01/config-backups/`. Contents are sensitive and never copied into
the repository.

| Checkpoint | Set or file | Verification |
|---|---|---|
| S0 | `xiaomi_01-config-s0-verified-20261207T113937Z` | created with `backup create` (provisioning tool, recovery endpoint); reported verified |
| S1 | `xiaomi_01-config-s1-verified-20261207T122430Z` | as S0 |
| S2 | `xiaomi_01-config-s2-verified-20261207T125127Z` | as S0 |
| S3 | label `s3-verified` (stem not reported) | created, exit 0 |
| S5 (final) | `xiaomi01-s5-final.tar.gz`, SHA-256 `56a5f76a37da80f3cc9bcba286714de83fcc7bf417c2d0f68bcdca5fce07df73` | created over SSH (`sysupgrade -b -`); gzip integrity and tar readability verified; full membership not checked |

No restore has been tested. The earlier set `xiaomi_01-config-s0-initial-20261207T110905Z`
(§27, P5) remains a historical record.

### 28.9 Deferred, non-blocking

Tracked in `../TODO.md` ("Network follow-ups"): bufferbloat investigation and queue management
on `hex`; 5G WAN performance; radio channel optimization between `xiaomi_01` and `xiaomi_02`;
inter-AP Guest isolation (U8); the complete firewall policy matrix; the practical Failsafe
test on `xiaomi_01`; backup restore testing; a persistent provisioning transaction engine, if
ever justified; management endpoint support in the provisioning CLI, if needed.

### 28.10 Status

**Milestone 8 is closed (2026-12-07):** M8d (`xiaomi_01` configuration) and M8e (AD-16
cutover, finalization, radio activation, acceptance) are done by manual deployment. The items
in §28.6 and §28.9 are recorded limitations and follow-ups, not reasons to reopen it.
`xiaomi_01` is **not recovery-ready** (no restore or Failsafe test; `recovery.md`). The next
infrastructure milestone is the `infra_node` (Lenovo M715q) infrastructure node; it has not
started.

## 29. `xiaomi_02` wired Home access ports (owner, 2026-12-08)

**Problem.** A television and a PlayStation 5 Pro, connected by Ethernet to `xiaomi_02`, had
no connectivity: its LAN ports were not members of the production bridge (§16).

**Change (owner-executed on `xiaomi_02`, verbatim):**

```sh
uci add_list network.trunk.ports='lan1'
uci add_list network.trunk.ports='lan2'

uci add_list network.vlan20.ports='lan1:u*'
uci add_list network.vlan20.ports='lan2:u*'

uci commit network
/etc/init.d/network reload
```

Resulting port configuration (AD-41):

| Port | VLAN | Mode |
|---|---|---|
| `wan` | 10, 20, 30, 40, 99 | tagged trunk (uplink to `xiaomi_01` `lan1`) |
| `lan1` | 20 | untagged, PVID (Home access) |
| `lan2` | 20 | untagged, PVID (Home access) |
| `lan3` | — | unused, outside any bridge |

Note: `xiaomi_02` `lan1` is a Home access port, whereas `xiaomi_01` `lan1` is the inter-AP
trunk; the port names are device-specific. `xiaomi_01` was not changed.

**Verification (owner):**

- `bridge vlan show`: `lan1` and `lan2` carry only VLAN 20, PVID, egress untagged; `wan`
  kept all five tagged VLANs; the Wi-Fi VLAN memberships are unchanged.
- Management SSH stayed available after the network reload.
- Both LAN ports were administratively up and members of `br-trunk`, initially NO-CARRIER;
  after the Ethernet cables were moved to the intended ports, the connected devices worked.
- No change on `hex`, DHCP, DNS or firewall was needed (wired devices use the existing Home
  VLAN services).

**Not tested:** reboot persistence of this change; an untagged-ingress negative test on `wan`.
How `lan1` and `lan2`, previously administratively down (§16), came up is not separately
recorded beyond the commands above.

**Backups and desired state.** The `xiaomi_02` configuration backups (§23) predate this
change. A fresh backup was created on 2026-12-10 (`xiaomi02-2026-12-10.tar.gz`, via
`sysupgrade -b -` over SSH; owner-verified checksum and archive readability; restore not
tested; `recovery.md`). `xiaomi_02` has no desired-state file in the
repository (it was configured manually, I14); the provisioning tool manages only
`xiaomi_01`, and its port model knows only the roles `trunk` and `disabled`
(`/docs/openwrt-ap-provisioning.md`). No tooling change was made. If `xiaomi_02` is ever
brought under the tool, the smallest correction is an additional per-device port role for an
untagged access VLAN (e.g. `lan1 = "access:20"`), validated against the approved VLANs and
rendered as bridge port plus `vlan20` `:u*` membership.
