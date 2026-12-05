# Security

This document describes principles and requirements. It does not claim that any control is
implemented; the current state of each site is documented in `sites/<site>/docs/architecture.md`.

## Principles

- Default deny between networks; allow only explicitly required flows.
- Least privilege for users, services and management access.
- Production services are independent from experimental workloads.
- Management access is restricted, but a reliable recovery path always exists.
- IPv4 and IPv6 are designed together; IPv6 stays disabled for forwarding until it has its own
  policy.

## Trust boundaries (target)

| Zone | Trust | Intended access |
|---|---|---|
| Management | highest | administrators only; reachable only through approved management paths (per site, e.g. a dedicated hidden management Wi-Fi, a wired recovery workstation) |
| Infrastructure (production servers) | high | serves approved services to other zones |
| Work | high (separate) | internet; explicitly approved services only |
| Home | medium | internet; household services |
| Compute (AI) | low–medium | must not be a dependency of production |
| IoT | low | internet and/or local controller only, as approved per device |
| Guest | untrusted | internet only, client isolation |
| Lab | untrusted | internet per site policy; no access to other zones except approved services; offline isolation by physical disconnection where applicable |

Zone list, VLAN IDs and subnets are defined per site; for `wroclaw_01` they are approved and
partly implemented (`sites/wroclaw_01/docs/target-architecture.md`, incl. the directional
policy matrix; implementation record: `sites/wroclaw_01/docs/vlan-migration.md`). Addressing convention: `addressing.md`.

## Management access

- Separate management network; device management reachable from it only.
- Restrict RouterOS services (`/ip service`) to required ones with source-address limits.
  RouterOS 7.24.7 shows this limit as the `available-from` field in `/ip service print`
  (older documentation uses `address=`); a printed field name is not necessarily the writable
  parameter, so verify the exact configuration syntax for the version in use before applying.
- A service source-address limit is a **source-address filter**, not interface binding: the
  service still listens on all interfaces and addresses of the device. Which interfaces can
  reach a service must be enforced separately, by input firewall rules per interface list
  and by the interface lists of MAC server, MAC-WinBox and neighbor discovery. Whether a
  given service supports binding to a specific interface must be verified for the RouterOS
  version in use before relying on it.
- Consider IP-level (WinBox/SSH) and MAC-level (MAC-Telnet, MAC-WinBox, neighbor discovery)
  access separately; MAC-level access bypasses IP firewall rules.
- Management Wi-Fi: a hidden SSID is **not** a security boundary (the name is discoverable);
  security relies on encryption, strong credentials, VLAN isolation and firewall
  enforcement. Use an independent, randomly generated password (never in Git) and disable
  WPS.
- SSH key-based authentication is mandatory for administrative SSH access.
- Keep at least one independent recovery path (see site `docs/recovery.md`).

### SSH keys

- Administrative SSH keys are dedicated to home infrastructure (one key per site is
  acceptable and may be shared across that site's devices) and separate from corporate and
  unrelated personal keys.
- Private keys never enter Git. Public-key contents, fingerprints and other authentication
  material are not copied into documentation.
- Future automation on infrastructure servers uses its own dedicated keys and separate
  accounts with permissions restricted to its task.
- Client-side host aliases must be updated when management addresses change.
- Target SSH policy: public-key authentication only (password authentication disabled) and
  strong cryptography. Disabling password authentication is a separate owner-approved change
  that requires verified key-only login and an independent management and recovery channel
  (e.g. WinBox), verified before and after the change.
- Restoring an older binary backup can also restore an older SSH policy, accounts and keys;
  re-verify management access and reapply hardening after any restore.

## Firewall design requirements

- Input chain (traffic to the router itself): established/related; then explicitly authorized
  infrastructure and control-plane traffic per zone, not only administrative management —
  e.g. DHCP from clients served by the router, DNS to the router's resolver where it serves
  that zone, required ICMP and ICMPv6 (including neighbor discovery and path MTU discovery),
  and NTP or other services only where the router provides them; then management services
  only from the approved admin source; then drop. A rule set that allows only management
  breaks DHCP, DNS and IPv6.
- Forward chain: established/related, drop invalid, then explicit inter-zone allows, then
  drop (default-deny inter-VLAN forwarding).
- WAN: deny unsolicited inbound connections; UPnP disabled.
- Traffic between devices in the same VLAN does not normally pass through the router's
  inter-VLAN firewall; Layer 2 isolation (e.g. client isolation) is a separate control.
- Upstream networks (e.g. the existing home router subnet and modem management interfaces) are
  untrusted from lab and guest zones; the exact rule set is part of the firewall design.
- DNS: clients use the approved resolver; prevent unintended bypass and unintended access
  through DNS, routing, management services or alternative protocols.
- DNS filtering and internet access authorization are separate concerns: an unfiltered DNS
  policy never implies unrestricted internet access, and DNS fail-open never changes firewall
  or isolation policy.
- Firewall policies are never weakened automatically when infrastructure services fail.
- Logging is selective and rate-limited.
- Every rule set must be validated by tests for both allowed and denied flows.

## IPv6

IPv6 forwarding, router advertisements acceptance and redirects are disabled during bootstrap.
Before enabling IPv6: define per-zone policy, RA/DHCPv6 behavior, firewall rules equivalent to
IPv4, and tests.

Disabled IPv6 forwarding only stops routing between networks. It does **not** provide Layer 2
or management isolation: hosts in the same bridge or VLAN still reach each other directly
(including over link-local IPv6), the router itself remains reachable on its link-local
addresses subject to the IPv6 input chain, neighbor discovery still operates, and MAC-level
services are unaffected. Layer 2 isolation requires separate VLANs, bridge filtering or
client isolation, and management isolation requires input rules for IPv4 and IPv6.

## Secrets

- Never in Git: passwords, Wi-Fi keys, private keys, API tokens, credentials of any kind.
- Device identifiers (serial numbers, software IDs, MAC addresses) are kept out of Git as well;
  tracked RouterOS snapshots are sanitized (`docs/conventions.md`).
- Secrets are held by the owner (password manager). Future automation must read them from the
  environment or an approved secret store, never from tracked files.
- If a secret is ever committed: treat it as compromised, rotate it, then clean history.

## Change safety

- Follow the workflow in `README.md`; explicit approval before any deployment.
- Disruptive changes need preconditions, validation, rollback and recovery steps.
- Use RouterOS Safe Mode where suitable, but not as the only rollback mechanism; see its
  limitations in the site `docs/recovery.md`.
- Verify configuration persistence after every reboot and firmware update.

## Configuration validation

Before committing snapshots: run the local validation in `README.md`, then review manually.
Automated network tests (connectivity, isolation, DNS, persistence) are planned; requirements
are tracked in `TODO.md`.
