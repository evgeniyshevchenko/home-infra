# Multi-site IP addressing — proposal

> **Status: proposal, not approved.** Nothing here is implemented. VLAN IDs and subnets must
> not change without documented reasoning and owner approval.

## Problem

The preliminary `wroclaw_01` plan uses `192.168.<vlan>.0/24`. That works for one site, but:

- future sites would reuse the same ranges, so site-to-site routing (WireGuard) would overlap;
- `192.168.x.0/24` is the most common range of home routers, hotels and guest networks, which
  conflicts with remote access from such networks;
- the current home network already uses `192.168.31.0/24`.

## Proposed convention

```
10.<network_site_id>.<vlan_id>.0/24
```

- Each site gets one `/16`: `10.<network_site_id>.0.0/16`.
- `network_site_id` is a globally unique number (1–254) recorded in each site's
  `inventory.yaml`. It is **independent** of the directory suffix (`wroclaw_01` does not imply
  site ID 1), so sites can be renamed or added in any order.
- The third octet equals the VLAN ID, which keeps addresses readable. This limits VLAN IDs to
  1–254, which is sufficient for a home site.
- Gateway: `.1` of each subnet (on `hex` for `wroclaw_01`).

Example for a hypothetical `network_site_id = 21` (illustrative only):

| VLAN | Name | Subnet |
|---|---|---|
| 10 | Work | 10.21.10.0/24 |
| 20 | Home | 10.21.20.0/24 |
| 30 | IoT | 10.21.30.0/24 |
| 40 | Guest | 10.21.40.0/24 |
| 50 | Servers | 10.21.50.0/24 |
| 60 | Lab | 10.21.60.0/24 |
| 70 | Compute (option) | 10.21.70.0/24 |
| 99 | Management | 10.21.99.0/24 |

Possible reservations (to be decided): one `/24` per site for VPN/transit, and a separate `/16`
(e.g. `10.255.0.0/16`) for inter-site tunnel addresses.

## Overlap considerations

- **Corporate VPNs** often route large parts of `10.0.0.0/8` (sometimes all of it). The owner's
  work VPN routes must be checked before choosing site IDs. If the VPN claims all of
  `10.0.0.0/8`, consider `172.16.0.0/12` instead (same structure, fewer IDs available).
- Avoid low and "popular" second octets (`10.0`, `10.1`, `10.10`, `10.8`, `10.100`) that
  appear frequently in other networks.
- **Docker** allocates bridge and Compose networks from default address pools
  (`172.17.0.0/16` through `172.31.0.0/16`, then `192.168.0.0/16` split into `/20`
  networks). A Docker network that overlaps a LAN subnet shadows the route to that subnet on
  the Docker host, so the host and its containers lose connectivity to those clients.
  - The `10.<network_site_id>.<vlan_id>.0/24` proposal does not overlap the default bridge
    pools. Docker Swarm overlay networks (not planned) default to `10.0.0.0/8` and would.
  - The `172.16.0.0/12` variant **does** overlap them, and so does the preliminary
    `192.168.<vlan>.0/24` plan in `sites/wroclaw_01/docs/architecture.md`.
  - Whatever scheme is chosen, Docker hosts should set explicit `default-address-pools` and
    Compose networks should use explicitly defined subnets from a range reserved for that
    purpose. The reserved range is not decided.
- **Upstream networks**: the Xiaomi network (`192.168.31.0/24`) and the modem network stay
  outside the site plan during migration.

## Migration notes

- The preliminary plan keeps the Home VLAN at `192.168.31.0/24` to ease migration from the
  Xiaomi router. Under this proposal Home would get a new subnet; the trade-off (re-addressing
  of household devices and static reservations vs. long-term consistency) needs an owner
  decision.
- A separate **Compute** VLAN for the AI node is an option, to keep experimental workloads
  out of the production Servers VLAN.

## Decisions required

1. Adopt `10.<network_site_id>.<vlan_id>.0/24` (or the `172.16.0.0/12` variant).
2. Numeric `network_site_id` for `wroclaw_01`.
3. Home VLAN: new subnet vs. keeping `192.168.31.0/24`.
4. Compute VLAN: yes/no, and its ID.
5. Reservations for VPN/transit.
6. Address range reserved for Docker networks on servers.
