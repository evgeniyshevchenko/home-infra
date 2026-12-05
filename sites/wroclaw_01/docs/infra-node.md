# wroclaw_01 — Infrastructure Node (`infra_node`): provisioning and hardware acceptance

Record of the provisioning and hardware acceptance of the Lenovo ThinkCentre M715q
(`infra_node`) on 2026-12-04 (§1–§9), of its baseline hardening and bootstrap network
connection on 2026-12-05 (§10, §11), and of its migration to Infrastructure VLAN 50 on
2026-12-05 (§12). Target role and network placement: `target-architecture.md`
(§6, §9, §10); inventory summary: `../inventory.yaml`; open tasks: `../TODO.md` ("Servers").

Categories used below:

- **Observed:** seen by the owner on the device (Linux tools, SMART, BIOS setup screens)
  during provisioning and testing, and reported to this repository.
- **Configured, not revalidated:** set in BIOS setup; not independently confirmed afterwards.
- **Owner decision.**
- **Pending:** tracked in `../TODO.md`.

No serial numbers, MAC addresses, UUIDs or SSH fingerprints are recorded here.

## 1. Acceptance decision

**Owner decision (2026-12-04): keep the hardware.** Overall status: **ACCEPTED WITH
OBSERVATIONS AND FOLLOW-UP ITEMS.**

- No serious hardware failure was identified during the performed tests.
- Passed: CPU stress, the tested RAM range, SSD health and extended self-test, SSD
  performance and data integrity (short test), cooling under sustained load, kernel stability
  during the tests, reboot.
- Full offline RAM testing: intentionally skipped (owner decision).
- Thermal paste replacement and cooling maintenance: deferred (owner decision, §8).
- SSD replacement: not currently planned.
- Pending: Gigabit Ethernet operation (validation deferred until final placement, §7.8).
- Automatic power-on after power restoration: pending at acceptance; verified 2026-12-05 (§3).
- Deferred: BIOS maintenance and Secure Boot compatibility investigation.

The tests were targeted acceptance tests. The hardware is **not** exhaustively validated.

## 2. Hardware (observed)

| Item | Value |
|---|---|
| Model | Lenovo ThinkCentre M715q Tiny, machine type 10RAS00C00 |
| Purchase price | 265 PLN (reported) |
| CPU | AMD PRO A10-9700E, four integer cores (Excavator), AMD-V available, Linux-reported frequency range 800–3000 MHz |
| RAM | 8 GB: 2 × 4 GB A-DATA DDR4 SO-DIMM, 2400 MT/s, single rank, non-ECC, channels A and B |
| SSD | SK hynix SC311 SATA 256 GB |
| Ethernet | Realtek RTL8111/8168/8411 Gigabit Ethernet |
| Wi-Fi | Realtek RTL8822BE, not connected |
| Physical inspection | Interior and cooling system relatively clean |

Not independently verified: Bluetooth, the additional M.2 slot (both seller-reported),
maximum supported RAM capacity and Gigabit Ethernet operation (§7.8). Automatic power-on
after power restoration was verified on 2026-12-05 (§3).

## 3. BIOS and firmware

Installed BIOS: M11KT39A, dated 2017-09-18.

**Confirmed by runtime observation:**

- UEFI boot mode (the OS boots in UEFI mode).
- AMD-V available (confirmed through Linux).
- Secure Boot disabled: with Secure Boot enabled, the Ubuntu boot failed with
  `import_mok_state() failed: Volume Full` and related MOK variable errors; after disabling
  Secure Boot the system booted.

**Configured in BIOS setup, not independently revalidated:**

- CSM disabled.
- SATA mode AHCI.
- UMA framebuffer 256 MB.
- Power After Power Loss: Power On. Practically verified on 2026-12-05 (owner-reported): after
  a graceful shutdown and removal of external power, the node powered on when power was
  restored.
- Since 2026-12-05: Onboard Audio Controller and Internal Speaker enabled.

**Observations:** several ACPI, IOMMU, CPU power-management, graphics and audio
initialization warnings appear in the kernel log. They are firmware/driver initialization
warnings, not confirmed hardware failures. No new kernel warnings appeared during the CPU and
memory stress tests (§7.9). Update 2026-12-05 (owner-reported): after enabling the onboard
audio controller, the previously observed AMD ACP initialization error no longer appears; the
status of the other warnings was not re-assessed.

**Owner decisions:**

- Secure Boot stays disabled. Investigation of Secure Boot compatibility is deferred.
- BIOS update deferred until after hardware acceptance; reviewing update options is a
  separate maintenance task. A BIOS update is not assumed to resolve the warnings above.

## 4. Operating system

**Owner decision:** Ubuntu Server 24.04 LTS is the final OS for `infra_node` (Debian is no
longer planned for this node).

**Observed:**

| Item | Value |
|---|---|
| Distribution | Ubuntu Server 24.04.4 LTS, minimized installation; upgraded to 24.04.5 LTS on 2026-12-05 (§10) |
| Kernel | 6.8.0-151-generic (at acceptance, and reported again after the VLAN migration, 2026-12-05) |
| Hostname | `infra` (inventory identifier `infra_node`) |
| Administrative user | `evg` |
| Boot mode | UEFI |
| Disk layout | Internal SSD fully repartitioned (previous Windows installation replaced); EFI partition ~1 GiB; root partition ~237.4 GiB, ext4; no LVM |
| Disk encryption | None |
| Swap | 4 GiB |
| Memory | 7.5 GiB available to Linux; ~559 MiB used after installation |
| Skipped during installation | Ubuntu Pro, optional server snaps |

**Owner decision:** no disk encryption, so that the node boots unattended (24/7 operation,
power restoration). Accepted consequence: data on the SSD is readable by anyone with physical
access to the disk.

**SSH:** OpenSSH Server is installed. The SSH host key fingerprint was manually verified on
first access (value not recorded). At installation, password authentication was temporarily
enabled; since 2026-12-05 SSH accepts public keys only (§10).

**Target DNS name:** `infra.wroclaw-01.home.arpa` (target configuration,
`target-architecture.md` §12; not a deployed DNS record). Primary address `10.69.50.11`
(AD-24; implemented 2026-12-05, §12).

## 5. Temporary connectivity at acceptance (observed, 2026-12-04)

Superseded on 2026-12-05 by the bootstrap connection in §11 and then by the VLAN 50
connection in §12.


- Interface `enp2s0f0`, connected directly to the existing Xiaomi production (Home) network.
- DHCP address `192.168.31.15/24`. **Temporary**; it is not the target address and must not
  be used as a static reference.
- Target placement unchanged: `hex` `ether4`, Infrastructure VLAN 50, `10.69.50.11`
  (proposed, not final; U11).
- Not yet connected to `hex` `ether4`; the recovery access path is not prepared or validated
  (U1). No VLAN migration has taken place.
- At the same time, the `hex` WAN uplink is temporarily disconnected because of a shortage of
  patch cables (`architecture.md` §1).

## 6. Installed software

Diagnostic packages from the Ubuntu repositories: `smartmontools`, `lm-sensors`, `stress-ng`,
`memtester`, `fio`, `ethtool`, `iperf3`, `dmidecode`, `pciutils`, `usbutils`. Automatic
startup of the `iperf3` daemon was declined.

The base Ubuntu system services and OpenSSH Server are present. No infrastructure
applications (containers, monitoring, logging, DNS or AdGuard Home) are deployed; those
follow in roadmap step 10. Installed and enabled services were reviewed on 2026-12-05 (§10).

## 7. Hardware acceptance tests (2026-12-04)

### 7.1 CPU — PASSED

```
stress-ng --cpu 4 --cpu-method all --verify --timeout 30m --metrics-brief
```

- Duration 1800 s; all four logical CPUs at 100% utilization.
- Workers passed 4, failed 0; untrustworthy metrics 0.
- Total bogo operations 5,351,338; 2972.96 bogo ops/s (real time).

### 7.2 Cooling — PASSED

| Measurement | Value |
|---|---|
| CPU idle | 46.0 °C |
| CPU after ~25 min sustained full load | 54.2 °C (+8.2 °C) |
| GPU, same load | 54.0 °C |
| CPU sensor high threshold | 70 °C |

No overheating observed. The `fam15h_power` readings appear unreliable and are **not** used
as CPU or system power consumption; actual power consumption has not been measured.

### 7.3 RAM — PASSED within the tested range

```
sudo memtester 5G 1
```

- 5 GiB tested, 1 loop completed, all 18 checks passed, no errors.
- Not all physical RAM was tested. Full offline testing (e.g. Memtest86+) was
  **intentionally skipped** (owner decision); it is neither pending nor completed.

### 7.4 SSD health (initial SMART) — PASSED

| Item | Value |
|---|---|
| Model / firmware | SK hynix SC311 SATA 256 GB / 70000P10 |
| SATA link | 6.0 Gb/s |
| Power-on hours | 55,827 |
| Power cycles | 180 |
| Remaining write endurance (estimate) | 88% |
| Percentage Used Endurance Indicator | 12% |
| Temperature | 34 °C |
| Lifetime host writes / reads | ~52.72 TB / ~56.84 TB |
| SMART overall health | PASSED |
| Retired blocks, reallocated events, reported uncorrectable, offline uncorrectable, SATA CRC errors | 0 |
| SMART extended error log | no errors logged |

Lifetime host read/write totals were calculated from the standardized logical-sector
counters with a 512-byte logical sector size, not from the vendor-specific SMART attribute
names, which are misleading on this model.

### 7.5 SSD extended self-test — PASSED

```
sudo smartctl -t long /dev/sda
```

Expected duration 40 minutes. The extended offline self-test completed without error
(remaining 00%), recorded at 55,828 power-on hours.

### 7.6 SSD performance and data integrity — PASSED

```
fio --name=ssd-test --filename="$HOME/fio-test.tmp" --size=2G --rw=write --bs=1M --direct=1 --ioengine=libaio --iodepth=16 --verify=crc32c --do_verify=1 --verify_fatal=1 --end_fsync=1 --unlink=1 --group_reporting
```

- Sequential write 473 MiB/s (496 MB/s); sequential read 536 MiB/s (562 MB/s), reported by
  fio for the verification read of the written data.
- 2 GiB written; 2 GiB read and verified (CRC32C).
- I/O errors 0; verification errors 0.

Limitation: a short sequential performance and integrity test; not a sustained-write or
random-I/O benchmark.

### 7.7 SSD SMART comparison before/after load — PASSED WITH OBSERVATIONS

| Attribute | Before | After |
|---|---:|---:|
| Retired Block Count | 0 | 0 |
| Program Fail Count | 0 | 0 |
| Erase Fail Count | 762 | 762 |
| Command Timeout | 30 | 30 |
| Phy Error Count | 50813717 | 50813717 |
| Reallocated Event Count | 0 | 0 |
| Offline Uncorrectable | 0 | 0 |
| UDMA CRC Error Count | 0 | 0 |
| Soft ECC Correction | 8 | 21 |
| Remaining write endurance (%) | 88 | 88 |

Observations and limitations:

- Several historical vendor-specific counters are non-zero; the precise meaning of some
  vendor-specific attributes is not confirmed.
- Soft ECC Correction increased from 8 to 21 during the tests.
- The selective self-test log reported an invalid checksum.
- The historical SCT maximum temperature of 127 °C is inconsistent with the other
  temperature statistics.
- These observations require monitoring but do not establish an active SSD failure.

**Owner decision:** SSD replacement is not currently planned. Given the high accumulated
operating hours, periodic SMART monitoring and data backups remain important.

### 7.8 Ethernet — 100 Mbps PASSED; Gigabit PENDING

- Both endpoints advertise 1000baseT/Full. Observed: 100 Mbps, full duplex, auto-negotiation
  on, link detected.
- The kernel reported a downshift from negotiated 1 Gbps to 100 Mbps and suggested checking
  the cabling. The temporary patch cable is Cat 5e.
- Interface statistics: TX 697,116 packets, RX 152,606 packets; TX/RX errors 0, RX missed 0,
  collisions 0, TX aborted 0, TX underrun 0.
- A faulty cable or connector is suspected, not confirmed. Retest with the ordered Cat 6A
  patch cables before concluding that the adapter is fully functional.
- Network throughput testing (`iperf3`) has **not** been performed.
- Update 2026-12-05: `infra_node` now connects to `hex` `ether4`, still over a long temporary
  cable. Gigabit validation is **deferred** until final physical placement with new short
  patch cables (owner decision). The cable is not confirmed defective, and Gigabit operation
  and throughput remain unvalidated.

### 7.9 Kernel stability — PASSED within the observed period

Kernel warnings were compared before and after the CPU and RAM tests:

```
sudo journalctl -k -b -p warning --no-pager
```

No new warnings or errors appeared.

### 7.10 Reboot — PASSED

A normal reboot completed successfully after all load tests.

## 8. Owner decisions (summary)

| Decision | Status |
|---|---|
| Keep the Lenovo M715q as `infra_node` | approved |
| Ubuntu Server 24.04 LTS as the final OS; Debian no longer planned | approved |
| Target FQDN `infra.wroclaw-01.home.arpa` (hostname `infra`) | approved, not deployed |
| Static address `10.69.50.11/24` on Infrastructure VLAN 50 (AD-24, 2026-12-05) | approved, implemented |
| No disk encryption (unattended boot) | approved |
| Secure Boot stays disabled; compatibility investigation | deferred |
| BIOS update | deferred (separate maintenance review) |
| Full offline RAM test | intentionally skipped |
| Thermal paste replacement and cooling maintenance — only when justified by temperature measurements, increased noise or other evidence of degraded cooling | deferred |
| SSD replacement | not planned; monitor SMART |
| Gigabit Ethernet validation until final placement with short patch cables (2026-12-05) | deferred |
| Automatic security updates without automatic reboot (2026-12-05) | approved, implemented |

## 9. Follow-up

Open tasks are tracked in `../TODO.md` ("Servers" and U1): Gigabit Ethernet and throughput
tests (deferred), reboot and kernel-update handling, BIOS review, SMART monitoring over time,
power consumption measurement, the UFW routed-policy discrepancy (§12), and the remaining
recovery items (`recovery.md`).

## 10. Baseline hardening (2026-12-05)

Changes made by the owner on `infra_node` (owner-reported; command output not supplied unless
stated). This was the host baseline for the bootstrap network. The UFW SSH rule and the
Netplan addressing below were replaced during the VLAN migration (§12); the other items still
apply.

**Operating system and maintenance**

- Upgraded to Ubuntu Server 24.04.5 LTS; system packages upgraded; reboot completed
  successfully.
- Automatic security updates enabled; automatic reboot disabled
  (`/etc/apt/apt.conf.d/99-home-infra`). Kernel and library updates therefore need a manual
  reboot; how pending reboots are noticed and scheduled is open (`../TODO.md`).
- Timezone `Europe/Warsaw`; NTP synchronization verified.
- SMART monitoring active; weekly `fstrim` timer active.
- Installed: `iputils-ping`, `vim`, `ufw`.
- No failed systemd units after reboot.

**Services**

- Disabled (packages retained): multipath, iSCSI, LVM monitoring, `wpa_supplicant`.
- AppArmor retained.

**SSH**

- Public-key authentication configured and tested.
- Password authentication, keyboard-interactive authentication and root login disabled, in
  `/etc/ssh/sshd_config.d/00-home-infra-hardening.conf`.
- Client alias `infra` on the admin MacBook, tested. Key contents, file paths and fingerprints
  are not recorded.

**Host firewall (UFW)** — bootstrap state, superseded by §12

- Enabled; default policy: deny incoming, allow outgoing, deny routed (forwarding).
- Only allowance: SSH, TCP 22, from `192.168.88.0/24` (the bootstrap LAN, which includes all
  Homelab Wi-Fi clients). The earlier temporary allowance from `192.168.31.0/24` was removed.
- IPv4 and IPv6 policies verified.
- After the VLAN migration this source range no longer matches the management path; the rule
  must be revised together with the target addressing (`../TODO.md`). The local console stays
  available if SSH is blocked.

**Network configuration** — bootstrap state, superseded by §12

Netplan (as supplied by the owner):

```yaml
network:
  version: 2
  ethernets:
    enp2s0f0:
      dhcp4: true
      accept-ra: false
```

Cloud-init network management disabled with
`/etc/cloud/cloud.cfg.d/99-disable-network-config.cfg`:

```yaml
network:
  config: disabled
```

Verified after reboot (owner-reported): the Netplan settings apply; IPv6 stays enabled for
loopback and link-local communication only; no IPv6 ULA address and no default IPv6 route
were observed; IPv4 and IPv6 forwarding are disabled.

## 11. Bootstrap network connection (2026-12-05) — superseded by §12

- Connected to `hex` `ether4` on the flat bootstrap LAN (no VLANs). Link speed not validated
  (§7.8).
- Address `192.168.88.254/24` (until the VLAN migration) from a static DHCP reservation on `hex` (`architecture.md` §3.6
  I10); default gateway and DNS `192.168.88.1`.
- Connectivity results (SSH from the MacBook, HTTPS to `archive.ubuntu.com`, ICMP to `hex`,
  `hap` and the Xiaomi gateway): `architecture.md` §3.9. The blocked ICMP to `192.168.31.1` is
  a limited isolation check, not a comprehensive one.
- Recovery Workstation preparation (local console, recovery SSH key, aliases `hex` and
  `hap`): `recovery.md`, readiness **partial** (U1 open).

## 12. VLAN 50 connection (2026-12-05)

Migrated with the VLAN segmentation (`architecture.md` §3.6 I12; full record including the
Netplan file and the migration procedure: `vlan-migration.md` §10). Owner-reported.

- `hex` `ether4`, untagged access VLAN 50; static `10.69.50.11/24`, gateway and DNS
  `10.69.50.1`, `dhcp4: false`, `accept-ra: false` (`/etc/netplan/50-cloud-init.yaml`; the
  bootstrap version is kept locally as `/root/50-cloud-init.yaml.bootstrap`).
- UFW: active; default deny incoming, allow outgoing; SSH only from `10.69.99.0/24`; the
  bootstrap SSH allowance was removed. The final status reported routed firewalling as
  **disabled**, whereas §10 recorded "deny routed". This discrepancy is open (`../TODO.md`);
  it is not equated with enabled IP forwarding, and no security regression is claimed.
- Final observations: IPv4 static configuration confirmed; only link-local IPv6 on Ethernet;
  Wi-Fi interface down; DNS through `10.69.50.1`; clock synchronized; no failed systemd
  units; point-in-time resources in `vlan-migration.md` §14.
- SSH: from the Management VLAN to `infra_node` (TCP 22 and ICMP are the only inter-VLAN
  permissions toward it); from `infra_node` to `hex` (`10.69.50.1`) as recovery path. The old
  `hap` alias on `infra_node` is not migrated, and `hap` cannot be administered from VLAN 50.
- Link speed on `ether4` still not validated (§7.8).
