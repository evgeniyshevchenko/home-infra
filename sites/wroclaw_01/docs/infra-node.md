# wroclaw_01 — Infrastructure Node (`infra_node`): provisioning and hardware acceptance

Record of the provisioning and hardware acceptance of the Lenovo ThinkCentre M715q
(`infra_node`) on 2026-12-04 (§1–§9), of its baseline hardening and bootstrap network
connection on 2026-12-05 (§10, §11), of its migration to Infrastructure VLAN 50 on
2026-12-05 (§12), and of the container runtime and AdGuard Home deployment on 2026-12-07
(Milestone 9, in progress; §13, §14). Target role and network placement: `target-architecture.md`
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

The base Ubuntu system services and OpenSSH Server are present. Installed and enabled
services were reviewed on 2026-12-05 (§10). Since 2026-12-07: Docker Engine (§13) and AdGuard
Home (§14). Since 2026-12-08: Ookla Speedtest CLI (§15, diagnostic tool, not a service). Monitoring, centralized logging and the other infrastructure services are not
deployed (roadmap step 10, `../TODO.md`).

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
- Update 2026-12-07 (owner-reported, observed on `hex` `ether4`): link 1 Gbps, full duplex.
  The Gigabit link is confirmed; network throughput (`iperf3`) is still not tested.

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
| Gigabit Ethernet validation until final placement with short patch cables (2026-12-05) | link resolved 2026-12-07 (1 Gbps full duplex); throughput test deferred |
| Automatic security updates without automatic reboot (2026-12-05) | approved, implemented |
| Docker Engine from the official Docker APT repository; `evg` not in the `docker` group, administrative Docker commands through `sudo` (2026-12-07, §13) | approved, implemented |
| AdGuard Home as the first infrastructure service, behind the `hex` DNS relay (2026-12-07, §14; `architecture.md` AD-39) | approved, implemented |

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

## 13. Container runtime — Docker (2026-12-07)

Owner-reported. Docker Engine was installed from the official Docker APT repository for
Ubuntu `noble`; the existing Ubuntu 24.04 installation and baseline hardening (§10, §12) were
kept.

Packages: `docker-ce`, `docker-ce-cli`, `containerd.io`, `docker-buildx-plugin`,
`docker-compose-plugin`.

| Component | Version (observed) |
|---|---|
| Docker Engine | 29.10.1 |
| Docker Compose | v5.8.1 |
| containerd | 2.4.2 |
| runc | 1.5.3 |
| Architecture | linux/amd64 |

Verified by the owner: Docker client–daemon communication; image download from Docker Hub;
`hello-world` container run; `docker` and `containerd` enabled in systemd.

- The user `evg` is **not** in the `docker` group (membership is root-equivalent);
  administrative Docker commands are run with `sudo`.
- `/etc/docker/daemon.json` — repository copy
  `../servers/infra_node/desired/docker/daemon.json`: `local` log driver, 10 MB per file,
  3 files. `dockerd --validate --config-file=/etc/docker/daemon.json` returned
  `configuration OK`; Docker restarted successfully.
- No `default-address-pools` are set; Docker uses its default bridge pools. The address range
  for Docker networks is still open (U12, `/docs/addressing.md` decision 6).

> **Warning — published ports, UFW and security boundaries.**
>
> - Ports published by Docker (`ports:`) are handled by Docker's own iptables rules and can
>   bypass ordinary UFW filtering. UFW is therefore not the access control for container
>   services. No UFW rule for DNS was reported for AdGuard Home.
> - Binding a published port to a specific host IP (e.g. `10.69.50.11:53`) controls the
>   **destination address** it listens on, not which **source networks** may connect.
>   Every future published port must still be bound to a specific address (never `0.0.0.0`
>   by default) and its reachability reviewed.
> - Three separate boundaries apply, and none replaces another: (1) the RouterOS inter-VLAN
>   firewall on `hex` (which sources can reach `infra_node` at all); (2) the Docker host-level
>   firewall behavior (Docker's iptables rules, not UFW); (3) application-level access control
>   (e.g. AdGuard Home allowed clients, administrator authentication).
> - AdGuard Home `allowed_clients` is an additional application-level restriction, not a
>   replacement for network firewall policy. It currently allows only `10.69.50.1` (`hex`).
>
> No Docker, UFW or RouterOS configuration was changed for this record.

Startup of Docker and its containers after a host reboot has **not** been practically
verified.

## 14. AdGuard Home (2026-12-07)

AdGuard Home is the first infrastructure service on `infra_node`. Deployment and
configuration are owner-reported; the functional checks below were practically performed by
the owner. Architecture and DNS policy: `architecture.md` AD-39 and I18.

**Deployment**

| Item | Value |
|---|---|
| Directory | `/opt/home-infra/adguardhome`, owner `evg:evg`, mode `700` |
| Compose file | repository copy `../servers/infra_node/desired/adguardhome/compose.yaml` (deployed configuration, unchanged) |
| Image | `adguard/adguardhome:latest` — exact version and digest **not collected**; collection and pinning are deferred |
| Restart policy | `unless-stopped` |
| DNS | published on `10.69.50.11:53` TCP and UDP |
| Web UI | container port 3000, published on `127.0.0.1:3000` only; not published to the LAN |
| Persistent data | `/opt/home-infra/adguardhome/work`, `/opt/home-infra/adguardhome/conf` (outside Git) |

The generated `AdGuardHome.yaml` (contains the administrator password hash), the persistent
data and the query logs never enter Git. Administrator authentication is configured; the
credentials are kept outside the repository.

**Reproducibility.** The repository Compose file accurately records the deployed
configuration, including the unpinned `latest` tag, which is kept unchanged. It is **not** a
fully reproducible, version-pinned deployment: a later `docker compose pull` or a rebuild on
other hardware may obtain a different image. Collecting the deployed version/digest and
pinning it are deferred (`../TODO.md`). Repository checks only confirm YAML syntax; actual
Docker Compose validation (`sudo docker compose config`) runs on the server.

Manage the service on the host (from the deployment directory): `sudo docker compose up -d`,
`sudo docker compose ps`, `sudo docker compose logs adguardhome`.

### 14.1 AdGuard Home dashboard access (SSH tunnel)

The Web UI listens on `127.0.0.1:3000` on `infra_node` only; it is reached through an SSH
tunnel (practically verified 2026-12-07):

1. Connect the MacBook to `Zeon-Management`.
2. Open the SSH tunnel:

   ```bash
   ssh -N -L 127.0.0.1:3000:127.0.0.1:3000 infra
   ```

3. Open `http://localhost:3000` in the browser.
4. Authenticate with the existing administrator credentials (kept outside the repository).
5. Keep the SSH terminal open while using the dashboard.
6. Close the tunnel with Ctrl+C when finished.

AdGuard Home keeps processing DNS independently of the SSH tunnel.

Available in the dashboard: DNS query statistics; blocked requests and blocking percentage;
the Query Log; most queried and most blocked domains; DNS processing latency; blocklist
management. Behind the `hex` relay all queries appear from `10.69.50.1`; per-client
statistics are not available (AD-39). Convenient internal access under an internal name is a
deferred improvement (`../TODO.md`); it is not implemented.

### 14.2 DNS configuration, findings and verification

**DNS settings** (configured in the Web UI; recorded without exporting application data):

| Setting | Value |
|---|---|
| DNS listen interface | All container interfaces |
| DNS port | 53 |
| Upstream mode | Load balancing |
| Primary upstream | `https://1.1.1.1/dns-query` |
| Fallback upstream | `https://1.0.0.1/dns-query` |
| Bootstrap DNS | `1.1.1.1`, `1.0.0.1` |
| Private reverse DNS resolvers | Disabled |
| Upstream timeout | 10 seconds |
| Rate limit | 0 |
| Rate-limiting allowlist | Empty |
| IPv4 subnet prefix | 24 |
| IPv6 subnet prefix | 56 |
| Blocking mode | Default |
| EDNS Client Subnet | Disabled |
| DNSSEC | Enabled |
| IPv6 resolution | Enabled |
| DNS cache | Enabled |
| DNS cache size | 4 MB |
| Minimum TTL override | 0 |
| Maximum TTL override | 0 |
| Optimistic caching | Disabled |
| Allowed clients | `10.69.50.1` (`hex`) |
| Disallowed clients | Empty |

- The AdGuard Home DHCP server is not used.
- Blocklists: **AdGuard DNS filter** enabled (200,675 rules after a successful update on
  2026-12-07); AdAway Default Blocklist disabled; no other lists.

**Implementation finding — bootstrap DNS.** The initial upstream was
`https://cloudflare-dns.com/dns-query` with Quad9 as fallback. The AdGuard DNS filter could
not be downloaded: bootstrap DNS requests to `1.1.1.1:53` and `1.0.0.1:53` timed out
(`upstream_type=bootstrap ... i/o timeout`). This is consistent with the Infrastructure VLAN
egress policy on `hex` (TCP 80/443, UDP 123 and ICMP only). Resolved by using the Cloudflare
DoH endpoints addressed by IP (`https://1.1.1.1/dns-query`, `https://1.0.0.1/dns-query`),
which need no bootstrap resolution; the blocklist then downloaded successfully. No `hex`
firewall change was made; the Infrastructure egress restrictions stay as they are. The
hostname-based configuration was not the final working configuration.

**DNS availability and dependencies.**

- The IP-addressed DoH endpoints remove the bootstrap dependency for the **upstream
  hostname** only. They do not make the host independent of AdGuard Home.
- `infra_node` itself uses `hex` (`10.69.50.1`) as its DNS server (§12), and `hex` forwards
  to AdGuard Home on this same node. If AdGuard Home or Docker is down, name resolution on
  `infra_node` (e.g. package updates, image pulls) depends on the untested ZTE dynamic server
  or on the manual rollback (`recovery.md` Procedure H).
- Retaining the ZTE dynamic DNS server on `hex` does **not** establish a verified automatic
  fail-open mechanism; its behavior when AdGuard Home is unavailable is not tested. The AD-14
  availability requirements (automatic fail-open and recovery, health checks, hysteresis)
  remain unverified and unresolved (U9).
- Independent infrastructure DNS (Infrastructure, Compute and Management on MikroTik DNS,
  not AdGuard) remains a requirement of the agreed future direct-DNS architecture (AD-39).
- No DNS redundancy was implemented and the resolver configuration is unchanged by this
  record.

**Functional verification** (owner, from `hex`, first directly against AdGuard Home, then
through the normal `hex` resolver after the relay change, AD-39):

- `google.com` → `142.250.109.138`;
- `doubleclick.net` → `0.0.0.0` (blocked).

Dashboard afterwards: 22 queries, 4 blocked (18%), client `10.69.50.1` 100% of the queries;
protection enabled.

**Not verified or not tested:** that all client DNS traffic is enforced through AdGuard Home
(it is not, AD-39); per-device filtering (not implemented; no client attribution behind the
relay); the DNS fallback through the ZTE dynamic server; corporate VPN compatibility;
restore of the AdGuard Home backup (backup created 2026-12-10, §14.3); start of Docker and
AdGuard Home after a host reboot. Rollback of the relay: `recovery.md` Procedure H. Follow-ups:
`../TODO.md` ("Infrastructure services follow-ups").

### 14.3 Configuration and data backup (2026-12-10)

Owner-executed cold backup of the AdGuard Home service directory (`/opt/home-infra/adguardhome`).
Before the backup the container had been running for about three days; `conf` was 8 KiB and
`work` 35 MiB.

Executed on `infra_node`. The first block ran in the home directory, the second in the
service directory:

```bash
mkdir -p ~/config-backups/adguardhome/2026-12-10
chmod 700 ~/config-backups/adguardhome/2026-12-10
sudo -v
```

```bash
(
    set -e
    umask 077
    trap 'sudo docker compose start' EXIT

    sudo docker compose stop

    sudo tar -czf - compose.yaml conf work \
      > ~/config-backups/adguardhome/2026-12-10/adguardhome-2026-12-10.tar.gz
)
```

The container is stopped for a consistent copy, and the `EXIT` trap starts it again even if
`tar` fails. The container stopped and started successfully; `sudo docker compose ps`
confirmed it was running afterwards (owner). DNS through `hex` is interrupted while the
container is stopped (the ZTE fallback is not tested, §14.2). According to the archive
command, the archive contains the Compose file, the configuration (`conf`) and the working
data (`work`). Its member list was not separately recorded.

**Locations and files** (outside the repository):

| Copy | Location |
|---|---|
| `infra_node` | `~/config-backups/adguardhome/2026-12-10/` |
| Admin MacBook | `~/Downloads/infra/config-backups/adguardhome/2026-12-10/` |

Each location holds `adguardhome-2026-12-10.tar.gz` (about 6.7 MiB) and `SHA256SUMS`. The
checksum value is not recorded in the repository.

**Owner-verified:**

- The archive and the SHA-256 manifest were transferred from `infra_node` to the MacBook with
  SCP.
- Local permissions on the MacBook are 600.
- SHA-256 verification against the manifest transferred from `infra_node` passed.
- The gzip integrity and tar readability checks on the MacBook passed.
- Both copies are retained.

**DNS check after the backup** (owner, MacBook on Management; `dig` is not installed on
`infra_node`, and no package was installed):

```bash
dig @10.69.99.1 google.com +short
dig @10.69.99.1 doubleclick.net +short
```

`google.com` returned valid IPv4 addresses; `doubleclick.net` returned `0.0.0.0`. This
confirms resolution and the expected blocking response after the restart. It does not
establish uncached resolution or an automatic DNS fallback during the downtime.

**Confidentiality.** The archive is **sensitive**. It contains `AdGuardHome.yaml`, with the
administrator password hash, and the `work` data, which may include DNS query history and
statistics. It is **not encrypted**. It never enters Git and must not be copied to
unencrypted shared or cloud storage.

**Limitations.**

- Restore **not tested**; the backup is not considered restorable until then.
- The archive contents were not compared with the running configuration.
- Both copies are unencrypted. The MacBook copy is the only off-host copy; there is no
  encrypted redundant storage and no retention policy (root `/TODO.md` "Backups").
- The image is unpinned (`latest`): a restore with a later image is not guaranteed to
  reproduce the backed-up version.
- No backup automation exists or was introduced.

## 15. Ookla Speedtest CLI (2026-12-08)

Owner-installed diagnostic tool for wired Internet throughput measurements
(`wan-migration.md` §14). It is not a service and runs only on demand.

| Item | Value |
|---|---|
| Version | Ookla Speedtest CLI 1.2.0.84, Linux x86_64 (official) |
| Source | `https://install.speedtest.net/app/cli/ookla-speedtest-1.2.0-linux-x86_64.tgz` |
| Installed as | `/usr/local/bin/speedtest` (manual install; not updated by APT) |
| Check | `speedtest --version` ran successfully |

**Network restriction.** The Infrastructure WAN policy on `hex` permits TCP 80/443, UDP 123
and ICMP only; Speedtest servers use TCP 8080, so the CLI does not work under the permanent
policy. On 2026-12-08 temporary TCP and UDP 8080 exceptions were used first; a later test
showed that **TCP 8080 alone was sufficient** for download and upload measurements against
server 37249. With TCP-only access the CLI could not measure packet loss; whether UDP 8080 is
required for that is not conclusively established. All temporary Speedtest rules were
removed after testing and their absence was explicitly verified (owner). **No permanent
Speedtest permission exists, and none is part of the desired state.**

**Temporary access — owner-executed commands** (2026-12-08, on `hex` over Management SSH;
verbatim). The TCP 8080 exception for `infra_node` only, placed before the default deny by
comment:

```routeros
/ip firewall filter add chain=VLAN-FORWARD action=accept protocol=tcp src-address=10.69.50.11 in-interface=vlan50-infrastructure out-interface-list=WAN dst-port=8080 comment="TEMP: Infra Speedtest TCP" place-before=[find where chain="VLAN-FORWARD" and comment="FORWARD: default deny"]
```

The upstream isolation rule stays earlier in the chain, so the exception cannot reach the
ZTE or other upstream networks. Measurement on `infra_node`:

```bash
speedtest --server-id=37249
```

Final cleanup and absence verification (the `print` returned empty output):

```routeros
/ip firewall filter remove [find where comment="TEMP: Infra Speedtest TCP"]
/ip firewall filter print detail where comment~"^TEMP: Infra Speedtest"
```

The commands for the earlier temporary UDP 8080 rule were not supplied; its removal is
covered by the owner's verification that no temporary Speedtest rules remain. For a future
session, repeat the same add, test, remove and absence-check sequence with owner approval;
it remains a temporary procedure, not a permanent permission.

**Future monitoring considerations** (deferred, `../TODO.md`): periodic measurements consume
mobile data (each full test transfers a substantial amount of data), so any schedule must
control data usage; a permanent permission would need to be narrow (source `10.69.50.11`,
TCP 8080, ideally fixed servers) and approved as a firewall change; results could feed the
planned Prometheus/Grafana monitoring. Nothing of this is implemented.
