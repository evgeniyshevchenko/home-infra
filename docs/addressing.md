# Multi-site IP addressing and naming

> **Status: convention approved by the owner (2026-12-03).** `wroclaw_01` (network site ID
> `69`) is the first site with an approved target design that uses it
> (`sites/wroclaw_01/docs/target-architecture.md`); the scheme is **not deployed** there yet,
> and no site has implemented it. VLAN IDs and subnets must not change
> without documented reasoning and owner approval.

## Rationale

The preliminary `wroclaw_01` plan used `192.168.<vlan>.0/24`. That works for one site, but:

- future sites would reuse the same ranges, so site-to-site routing (WireGuard) would overlap;
- `192.168.x.0/24` is the most common range of home routers, hotels and guest networks, which
  conflicts with remote access from such networks;
- the current home network already uses `192.168.31.0/24`.

## Convention

```
10.SITE.VLAN.HOST
```

- Each site gets one `/16`: `10.<network_site_id>.0.0/16`.
- `network_site_id` is a globally unique number (1–254) recorded in each site's
  `inventory.yaml`. It is **independent** of the directory suffix (`wroclaw_01` does not imply
  site ID 1), so sites can be renamed or added in any order.
- The third octet equals the VLAN ID, which keeps addresses readable. This limits VLAN IDs to
  1–254, which is sufficient for a home site.
- Standard VLAN subnet size: `/24`.

### Standard host allocation (per `/24`)

| Range | Purpose |
|---|---|
| `.1` | Default gateway |
| `.2`–`.9` | Network infrastructure |
| `.10`–`.49` | Static addresses |
| `.50`–`.99` | DHCP reservations |
| `.100`–`.199` | Dynamic DHCP pool |
| `.200`–`.254` | Reserved |

`.0` (network) and `.255` (broadcast) are not assignable.

### Assigned site IDs

| Site | `network_site_id` | Site network | Site design |
|---|---|---|---|
| `wroclaw_01` | 69 | `10.69.0.0/16` | `sites/wroclaw_01/docs/target-architecture.md` |

## Local DNS naming

- Namespace: RFC 8375 `home.arpa`.
- Fully qualified names: `<hostname>.<site-label>.home.arpa`.
- The site label is the site directory name with `_` replaced by `-`, because `_` is not
  valid in host names (approved, 2026-12-03). Example: `wroclaw_01` → `wroclaw-01`, so
  `hex.wroclaw-01.home.arpa`.
- DNS name resolution does not grant network access.

## Overlap considerations

- **Corporate VPNs** often route large parts of `10.0.0.0/8`. For `wroclaw_01`, no explicit
  overlap with the currently observed corporate VPN routes has been identified; this is not a
  guarantee, and compatibility must be verified during migration. Corporate network details
  are not recorded in this repository.
- Avoid low and "popular" second octets (`10.0`, `10.1`, `10.10`, `10.8`, `10.100`) that
  appear frequently in other networks.
- **Docker** allocates bridge and Compose networks from default address pools
  (`172.17.0.0/16` through `172.31.0.0/16`, then `192.168.0.0/16` split into `/20`
  networks). A Docker network that overlaps a LAN subnet shadows the route to that subnet on
  the Docker host, so the host and its containers lose connectivity to those clients.
  - `10.SITE.VLAN.HOST` does not overlap the default bridge pools. Docker Swarm overlay
    networks (not planned) default to `10.0.0.0/8` and would.
  - Docker hosts should set explicit `default-address-pools`, and Compose networks should use
    explicitly defined subnets from a range reserved for that purpose. The reserved range is
    not decided (decision 6).
- **Upstream networks**: the Xiaomi network (`192.168.31.0/24`) and the modem network stay
  outside the site plan during migration.

## Decisions

| # | Decision | Status |
|---|---|---|
| 1 | Adopt `10.SITE.VLAN.HOST` with `/24` per VLAN | approved 2026-12-03 |
| 2 | `network_site_id` for `wroclaw_01`: `69` | approved 2026-12-03 |
| 3 | Home VLAN gets a new subnet (`10.69.20.0/24`) instead of keeping `192.168.31.0/24`; household devices and reservations are re-addressed during migration | approved 2026-12-03 |
| 4 | Separate Compute VLAN (ID 70) | approved 2026-12-03 |
| 5 | Reservations for VPN/transit (WireGuard tunnel addressing deferred with WireGuard, `wroclaw_01` AD-19) | open |
| 6 | Address range reserved for Docker networks on servers | open |
| 7 | Standard host allocation and `home.arpa` naming convention | approved 2026-12-03 |
