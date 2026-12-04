# wroclaw_01 — Maintenance access and recovery

Procedures here are documented for future use. Nothing in this file is active configuration.
Every use requires owner approval and must follow the change workflow in `/README.md`.

## Constraints

- The owner's MacBook has no Ethernet adapter; normal access is via Homelab Wi-Fi
  (`192.168.88.0/24`).
- Losing Homelab Wi-Fi (e.g. a wireless or bridge change on `hap`) removes the normal path to
  both devices.
- Lenovo mini PCs (`infra_node`, `compute_node`) have Ethernet and can serve as a wired
  maintenance station or Netinstall host. `infra_node` is provisioned but not yet connected
  to `hex` `ether4`; its recovery access path is not prepared or validated (U1).

## Target management and recovery (approved, not implemented)

In the target architecture (`target-architecture.md` §9), administrative access uses a
hidden Management Wi-Fi on VLAN 99, broadcast by both Xiaomi access points (5 GHz) and `hap`
(2.4 GHz). WireGuard is deferred. Each Management SSID reaches `hex` only through its access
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
credentials. The exact recovery authorization mechanism is open (U1).

`ether4` is **not** inherently independent of bridge, VLAN or firewall configuration failures
on `hex` and does not guarantee recovery from every configuration failure. Netinstall may
require physically reconnecting the Recovery Workstation to the appropriate RouterBOOT boot
port of the target device (model-specific; see Procedure E); the exact device-specific
procedure is part of U1.

The exact recovery access policy, the procedure and its practical validation are unresolved
(U1 stays open until practically validated); the mechanism is a **mandatory prerequisite**
before VLAN filtering or restrictive management rules (incl. H6, H7) are enabled. The
procedures below describe the current bootstrap network.

## Recovery points

Before any disruptive change: export plus binary backup on the device, copied off the device
(see `/docs/backup-and-recovery.md`). Current recovery points: the `*-hardened-7.24.7` backups
of both devices (2026-12-03, after hardening I1–I8; stored locally). **Restore has not been
tested.** Encryption with a password was requested by the owner when they were created; it has
not been independently verified (backup contents are never inspected). The older backups
(`*-baseline-7.24.7` and earlier) are pre-hardening: restoring them would revert I1–I8
(see `architecture.md` §3.6). All earlier binary backups of this site were created with a
password (reported by the owner, 2026-12-03; not independently verified).

Current recovery point checksums (files in `network/<device>/`, local only). Checksums verify
file integrity only, not encryption or recoverability.

| File | Device | Collected | RouterOS | SHA-256 | Encryption requested | Encryption verified | Restore tested |
|---|---|---|---|---|---|---|---|
| `hex-hardened-7.24.7.backup` | `hex` | 2026-12-03 | 7.24.7 | `c993218a9056a10cee2b33e2e9abaa25a6d8b6c6200bce1bf9b71eb0e39ed37e` | AES-SHA256 | no | no |
| `hap-hardened-7.24.7.backup` | `hap` | 2026-12-03 | 7.24.7 | `979622d39cb8b476e4eac6b78e5d6e8f974c5fe27f672e93bdc623e3ace00923` | AES-SHA256 | no | no |

Verify before use, from the repository root:
`shasum -a 256 sites/wroclaw_01/network/{hex,hap}/*-hardened-7.24.7.backup`
(or `shasum -a 256 network/{hex,hap}/*-hardened-7.24.7.backup` from `sites/wroclaw_01`).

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

## Procedure B — Temporary WinBox access to hap via the home network

Used once during the `hap` firmware update; all rules were removed afterwards and the removal
was verified. Pattern (do not recreate without approval):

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

Connect a Lenovo mini PC to a free LAN port of `hex` (or to `hap`), obtain a DHCP lease or set
a static address in `192.168.88.0/24`, and use WinBox/SSH or MAC-WinBox. Useful when Wi-Fi is
unavailable. Not yet tested on this site.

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
   (`*-hardened-7.24.7.rsc`) as reference material. Sanitized exports are **not** directly
   deployable configuration scripts: they omit secrets, users and SSH keys and contain
   redaction placeholders. A rebuild requires re-entering secrets from the password manager,
   recreating `netadmin`, importing its SSH public key, disabling `admin`, and replacing
   redacted values (e.g. the bridge `admin-mac`) with appropriate device-specific values.

Not yet tested on this site. Exact reset and Netinstall steps per device must be verified
against MikroTik documentation before use.

## Post-recovery checks

- Identity, RouterOS version, update channel.
- Bootstrap isolation rule present; IPv6 settings (`forward=no`, RA and redirects disabled).
- Management hardening present: only SSH and WinBox enabled; SSH key login as `netadmin`
  works and SSH password authentication is disabled; `admin` disabled; bandwidth server and
  automatic SMB/media sharing disabled; on `hap`, IPv4 forwarding disabled and no DHCP/NAT.
- DHCP lease from `hex`, DNS resolution, internet and HTTPS from a Homelab client.
- No ICMP from Homelab to `192.168.31.1`.
- NTP synchronized.
- No temporary maintenance rules left.
- Persistence after a normal reboot.
