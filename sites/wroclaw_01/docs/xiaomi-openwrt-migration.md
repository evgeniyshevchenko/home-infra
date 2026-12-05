# wroclaw_01 — `xiaomi_02` OpenWrt migration (Milestone 8 checkpoint, 2026-12-05)

Intermediate record of the OpenWrt migration of `xiaomi_02` (Xiaomi AX3600). This is an
**implementation checkpoint, not milestone completion**. Change record: `architecture.md`
§3.6 I13; decisions: §4 (AD-25, AD-26); recovery status: `recovery.md`; open work:
`../TODO.md` (roadmap steps 5 and 6).

Evidence labels used in this document:

- **owner** — reported in the owner's checkpoint (incl. summarized device and tool output;
  raw output not supplied);
- **local** — verified by Claude on the admin MacBook with read-only checksum and size
  checks of local files (file contents never inspected);
- **agreed** — agreed design, not configured on any device;
- **temporary** — temporary migration state, to be reverted;
- **pending** — not yet done.

No OpenWrt configuration snapshot exists yet. Raw firmware dumps, images, tool working
directories and device output stay outside Git (`/docs/conventions.md`).

## 1. Summary

**Status: in progress.** OpenWrt is installed permanently on `xiaomi_02` with its default
configuration (owner); roadmap step 5 is in progress, step 6 (VLAN trunk, Management IP,
wireless, validation) has not started. `xiaomi_01` still runs stock firmware and serves the
existing home network. `xiaomi_02` is disconnected from the home network and temporarily
connected to the Lab on `hap`, which is itself temporarily isolated from `hex` (§8).

`xiaomi_02` is **not recovery-ready** (§12), and its current configuration is a temporary
default state that must not be mistaken for the target (§9).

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

### Safe restoration order for `hap` (pending, not yet performed)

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

### Current OpenWrt configuration (owner, temporary defaults)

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

**`xiaomi_02` DHCP has NOT been disabled.** Only the `hap` Lab DHCP was disabled during the
physical isolation (§8).

## 10. Topology: temporary vs. production

| Aspect | Temporary (now, 2026-12-05) | Interim production (`xiaomi_02` validation) | Target (AD-16, unchanged) |
|---|---|---|---|
| `xiaomi_02` uplink | `lan2` → `hap` `ether2` (Lab access, 100 Mbps) | `xiaomi_02` WAN → `hex` `ether2` | `xiaomi_02` via `xiaomi_01` (inter-floor gigabit trunk); `xiaomi_01` on `hex` `ether2` |
| Tagging | untagged | tagged 10, 20, 30, 40, 99; no untagged traffic | tagged 10, 20, 30, 40, 99 |
| `xiaomi_02` address | `192.168.1.1/24` (OpenWrt default) | Management `10.69.99.4/24` | Management `10.69.99.4/24` |
| `hap` uplink | disconnected from `hex` | `hex` `ether3` ↔ `hap` `ether1` | unchanged |
| Lab DHCP (`dhcp60-lab`) | disabled | enabled | enabled (AD-12) |
| `xiaomi_01` | stock, home router | stock, home router | OpenWrt Layer 2 AP (roadmap step 7) |

The direct `xiaomi_02` → `hex` `ether2` connection is **exclusively an interim migration
topology** while `xiaomi_01` remains the stock production router. The AD-16 target topology is
unchanged. The existing addressing and DHCP ownership model is preserved: `hex` DHCP for VLANs
10, 20, 30, 40, 50, 70 and 99, `hap` DHCP for Lab VLAN 60 only; the Xiaomi access points
provide no DHCP, DNS, RA or routing.

## 11. Agreed wireless architecture (agreed, not deployed)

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
AD-23).

- **IoT security:** WPA2-PSK AES/CCMP; no WPA3; no 802.11r; 20 MHz channel width.
- **`radio0` band:** the collected PHY capabilities show that `radio0` supports 2.4 GHz and
  5 GHz; it is used as the dedicated IoT radio on 2.4 GHz, HT20 (agreed). Its practical
  coverage, stability and coexistence with `radio2` are **pending validation**.
- **Pending:** final channel allocation, regulatory configuration, transmit power, roaming
  (802.11k/v/r, U7) and cross-AP Guest isolation (U8).

## 12. Recovery status — not recovery-ready

- The stock backup (§6) is local only, not pristine, and has never been restored.
- TFTP recovery is untested; no vendor recovery image has been prepared.
- The stock boot slot is not assumed recoverable after the sysupgrade.
- No OpenWrt configuration backup or sanitized snapshot exists yet.
- Recovery documentation and backup validation are pending (`recovery.md`).

## 13. Pending work

1. Block 25: install the existing infrastructure Ed25519 public key `home_infra_wroclaw_01`.
2. Block 26: disable SSH password authentication after verifying key-based access.
3. Configure the VLAN-aware bridge and the tagged WAN trunk (10, 20, 30, 40, 99).
4. Configure the static management IP `10.69.99.4/24`.
5. Restrict management services to the authorized management network.
6. Disable unnecessary DHCP, DNS, RA and routing services on `xiaomi_02`.
7. Configure all three radios and six SSID instances representing five logical SSIDs.
8. Implement Guest client isolation.
9. Restore the temporary `hap` changes and Lab DHCP (§8 order).
10. Reconnect `hap` to `hex`.
11. Connect `xiaomi_02` to `hex` `ether2` (interim topology).
12. Verify VLAN connectivity and firewall isolation.
13. Verify wireless security and roaming.
14. Verify configuration persistence after reboot.
15. Create sanitized configuration snapshots.
16. Complete recovery documentation and backup validation.

## 14. Open risks and missing evidence

- **Rogue DHCP/RA:** the active OpenWrt LAN DHCPv4, DHCPv6 and RA on `lan2` would serve Lab
  VLAN 60 if `hap` is reconnected or `dhcp60-lab` re-enabled while `xiaomi_02` is still
  attached (§8 step 1).
- **Address conflict:** the MacBook static `10.69.60.199` lies inside the Lab DHCP pool.
- **SSH exposure:** password and root-password authentication are enabled; the root password
  change is not independently verified; no SSH key installed yet.
- **`hap` drift:** the running `hap` state temporarily differs from the verified
  `hap-vlan-ready-7.24.7` baseline; whether the disabled `dhcp60-lab` persists across a reboot
  is not verified.
- **MacBook:** restoration of Internet connectivity (Wi-Fi back to DHCP) not reported.
- **Not verified:** timezone; gigabit link (only 100 Mbps via `hap` so far); six-VAP
  operation, roaming and Guest isolation; persistence after reboot.
- **Not available in the checkpoint:** raw device and tool output; the vendor recovery image.
