# wroclaw_01 — Maintenance access and recovery

Procedures here are documented for future use. Nothing in this file is active configuration.
Every use requires owner approval and must follow the change workflow in `/README.md`.

## Constraints

- The owner's MacBook has no Ethernet adapter; normal access is via Homelab Wi-Fi
  (`192.168.88.0/24`).
- Losing Homelab Wi-Fi (e.g. a wireless or bridge change on `hap`) removes the normal path to
  both devices.
- Lenovo mini PCs (`compute_node`, later `infra_node`) have Ethernet and can serve as a wired
  maintenance station or Netinstall host.

## Recovery points

Before any disruptive change: export plus binary backup on the device, copied off the device
(see `/docs/backup-and-recovery.md`). Current recovery points: the `*-baseline-7.24.7` backups
of both devices (stored locally, not yet restore-tested). All existing binary backups of this
site were created with a password (reported by the owner, 2026-12-03; not independently
verified, contents are never inspected).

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
3. Restore the binary backup (Procedure D) or rebuild from the observed baseline as a
   reference; re-enter secrets from the password manager.

Not yet tested on this site. Exact reset and Netinstall steps per device must be verified
against MikroTik documentation before use.

## Post-recovery checks

- Identity, RouterOS version, update channel.
- Bootstrap isolation rule present; IPv6 settings (`forward=no`, RA and redirects disabled).
- DHCP lease from `hex`, DNS resolution, internet and HTTPS from a Homelab client.
- No ICMP from Homelab to `192.168.31.1`.
- NTP synchronized.
- No temporary maintenance rules left.
- Persistence after a normal reboot.
