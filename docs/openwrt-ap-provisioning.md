# OpenWrt AP provisioning tool (`scripts/openwrt_ap`)

**Current status (2026-12-07): `xiaomi_01` is deployed and the network is operational
(Milestone 8 closed).** The deployment was **manual** (AD-38): the owner applied the reviewed
stage configuration S1–S5 by hand. The tool (I1, I2) was used for the bootstrap, observation,
S0 approval and binding, structural validation of S0–S3 and the S0–S3 backups. The automated
milestones **I3–I6 (transactions, watchdog, rollback, marker writing, automated S1–S5 and
acceptance) are superseded and were not implemented**; they are not to be built unless a
concrete future need justifies them. Deployment findings and known limitations: §21. The
status paragraphs below are historical.

Status (2026-12-07): **I2.1–I2.7 implemented offline; reviewed and approved offline by the
owner** (I2 final review, including the targeted corrections F1–F5 and the F2 follow-up). The
approval covers the offline implementation only. The I2 device commands (§13–§21) were built
and tested with synthetic data and local fake executables only.
**No I2 command has been run against a device.** I2.8 (practical bootstrap on the isolated
recovery link) and I2.9 (owner approval and binding of the real S0 baseline) are not authorized
and have not started. I2 is not closed.

Previous status (2026-12-06): **milestone I1 completed and reviewed: offline foundation only.** It was
corrected after the I1 full code review (I1-R1 to I1-R11) and approved in the I1 final review.
AD-34 to AD-37 (`sites/wroclaw_01/docs/architecture.md` §4) are approved as architectural
decisions; their implementation and runtime verification statuses are recorded there.

I1 test evidence:

| Source | Result |
|---|---|
| Repository test suite, run locally by Claude Code (`python3 -m unittest discover -s tests`, Python 3.12) | 217/217 passed (60 sanitizer + 157 tool tests) |
| Owner's independent review: the 22 new files reconstructed in a separate Python 3.13 environment | 157/157 tool tests passed |

**Status (2026-12-07):** I2.8 and I2.9 are completed (§21). The real S0 baseline is approved
(`d6f19f2`) and bound, and S0 validation MATCHes. Owner decision O3 (NTP) is approved (§9).
No device mutation beyond enrollment and backup has occurred; I3 and later are not
implemented.
`check` and `render` still have no device capability. They do not import the runner, the
transport or `subprocess`, and that is tested. The I2 commands can reach a device only over
the system OpenSSH client under the policy in §15, and only after the preconditions in §14
are met. M8d, M8e and M8 remain open.

## 1. Scope

The tool turns a reviewed TOML desired state into staged OpenWrt configuration for a Xiaomi
AX3600 used as a Layer 2 access point (AD-28 to AD-31).

| Category | Statement |
|---|---|
| Approved design (AD-34) | Manual, owner-run, one device at a time; Python standard library only; no unattended, CI or GitOps deployment; credentials entered interactively and never stored in Git, persistent controller state, logs or review artifacts (they necessarily exist in the device's protected wireless configuration and in sensitive backups under AD-31) |
| Implemented (I1) | Strict configuration model; site-architecture validation; S0–S5 stage model with lifecycle overlays and mandatory gates; deterministic offline previews; `check` and `render` CLI; unit tests |
| Implemented offline (I2.1–I2.7, not run on a device) | Bounded runner and SSH transport; tool-local trust store; key enrollment; read-only probes and bracketed observation; safe presentation; expected, approved and stage comparisons; baseline proposal and binding; read-only plan; configuration backup; local package manifest (§13–§21) |
| Used live (2026-12-07) | I2 bootstrap, observation, S0 approval and binding, structural validation S0–S3 and backups over the recovery endpoint (§21) |
| Superseded, not implemented (AD-38) | Transactions, watchdog, rollback, marker writing (I3); automated configuration changes and acceptance (I4–I6). The stages were applied manually |
| Not implemented | A reviewed device-side APK verification procedure in the tool (the manual offline-index procedure is recorded in §21); device connections through the management endpoint (§14, §21) |
| Pending validation | Runtime effects listed in §10 beyond those checked during the manual deployment (`sites/wroclaw_01/docs/xiaomi-openwrt-migration.md` §28.6) |

## 2. Files

| Path | Content |
|---|---|
| `scripts/openwrt_ap/model.py` | TOML loading, generic schema validation, site-architecture validation (`APPROVED_SITES`), deeply immutable model, `desired_sha256`, credential policy checks |
| `scripts/openwrt_ap/stages.py` | Stages, overlays, stage targets (present, absent, marker), gates, S0 expectations |
| `scripts/openwrt_ap/uci.py` | UCI name/value validation, quoting, narrow `uci export` parser (fixtures only in I1) |
| `scripts/openwrt_ap/render.py` | Operation model, phase deltas, ownership, preview formatting |
| `scripts/openwrt_ap/output.py` | The only stdout/stderr writer; redaction registry; control-character escaping |
| `scripts/openwrt_ap/__main__.py` | CLI, sanitized argument errors, exit codes; I2 commands dispatched lazily |
| `scripts/openwrt_ap/cli_args.py`, `cli_i2.py` | I2 argument definitions (pure); I2 command handlers |
| `scripts/openwrt_ap/runner.py` | The only `subprocess` user: bounded, timed child execution (§15) |
| `scripts/openwrt_ap/sshargs.py`, `transport.py`, `remote_commands.py` | SSH argument policy and `ssh -G` check; sessions and failure classification; every fixed remote command (§15) |
| `scripts/openwrt_ap/paths.py`, `trust.py`, `controller.py` | Safe local paths; trust store; controller settings (§16) |
| `scripts/openwrt_ap/localnet.py`, `enroll.py` | Endpoint network preconditions (§14); key enrollment (§17) |
| `scripts/openwrt_ap/probes.py`, `observed.py`, `observe.py`, `compare.py`, `binding.py` | Probe parsers, observed model and presentation, bracketed observation, comparisons and plan, baseline binding (§18, §19) |
| `scripts/openwrt_ap/backup.py`, `packages.py` | Configuration backups (§20); local package manifests (§21) |
| `sites/<site>/network/openwrt-ap-controller.toml` | Controller (transport) settings: identity path and key type. Not desired state; not part of `desired_sha256` |
| `sites/<site>/network/openwrt-ap.toml` | Site profile: platform, VLANs, SSIDs, VAPs, credential policies, security, SSH, firewall, services, sysctl, ownership, packages, sysupgrade |
| `sites/<site>/network/<device>/desired/ap.toml` | Device final state: hostname, port roles, radios, recovery port |
| `tests/test_openwrt_ap_*.py`, `tests/fixtures/openwrt_ap/` | Unit tests, synthetic S0 fixture, golden previews |

## 3. Configuration schema

Both files are `schema = 1` and are read with `tomllib`. Validation fails closed:

- unknown and missing keys are rejected at every level, and types are exact (`true` is not
  an integer, `0` is not a boolean);
- `site` and `device` must match the CLI arguments;
- error messages contain a key path and a fixed reason, never a value. A key name that is not
  a schema field or an approved name is shown as `<key>`, because an unknown key name could
  itself be sensitive;
- anywhere in either file the tool rejects the keys `key`, `psk`, `password`,
  `passphrase`, `secret`, `private_key`, `wpa_psk` and `sae_password`. It also rejects PEM or
  private-key text, MAC addresses, control or non-ASCII characters, and long mixed-case
  alphanumeric tokens that look like secrets.

**Canonical order (I1-R5).** TOML tables are unordered:
- every table-derived mapping iterates by sorted key;
- VAPs are ordered by section name and radios by UCI radio name;
- VLAN interfaces are rendered by VLAN ID.

So reordering keys in either file changes neither `desired_sha256` nor any target or preview
(tested). Arrays keep their order where order is meaningful (ports and DNS lists, service and
ownership lists, bridge VLANs) and are compared exactly.

Validation has two layers, which are kept separate:

1. **Generic validation** (`model.build_model`). It checks internal consistency:
   - VLANs are 2–4094 and unique, VLAN 1 is forbidden, and the bridge VLANs equal the
     `vlan_interfaces` values;
   - management addresses are host addresses inside the management subnet, are unique, and
     include the gateway;
   - every physical port has exactly one role (`trunk`/`disabled`), and at least one port is a
     trunk;
   - the recovery port's final role is `disabled`, and the recovery subnet does not overlap
     management;
   - radio roles are exactly the roles used by the VAPs, with one UCI radio per role and a
     matching band;
   - 2.4 GHz channels are 1–13 at HT20/HE20; 5 GHz channels are non-DFS (36, 40, 44, 48) with
     at most 80 MHz;
   - final radios have `enabled = true`;
   - `psk2+ccmp` only, with WPS, WPA3, 802.11r, hidden SSIDs and DFS all off;
   - password SSH login is off;
   - ownership lists are exact;
   - the NTP decision state is consistent (`unresolved` without servers, or `approved` with
     servers).
2. **Site-architecture validation** (`model.check_architecture`). This layer compares the
   model with `APPROVED_SITES` and rejects any syntactically valid deviation:
   - firmware and board;
   - ports: `wan` and `lan1` trunk, `lan2` and `lan3` disabled (AD-16, AD-35);
   - recovery port `lan2` with `192.168.1.1/24`;
   - management: VLAN 99, `10.69.99.0/24`, gateway and DNS `10.69.99.1`, `xiaomi_01` at
     `.3`;
   - bridge VLANs exactly 10, 20, 30, 40, 99;
   - SSID names and VLAN mappings (AD-27), Guest isolation flags (AD-30), AD-25 radio roles,
     the D4/AD-36 radio baseline and the R16 credential policies;
   - services (AD-28), sysctl, firewall and SSH policy (AD-29), and the sysupgrade list
     (AD-31);
   - **the O3 decision state** (I1-R8): the approved architecture records O3 as approved,
     with the exact server list (§9). A TOML edit alone cannot change it; the reviewed
     architecture and the TOML are updated together.

   Only `wroclaw_01`/`xiaomi_01` has an approved architecture. A change to the approved values
   is an owner decision and needs a reviewed code change.

SSH key-file paths and host-key settings (`host_key_alias`, `host_key_type`) are not part of
the I1 schema (deferred to I2, owner decision 2026-12-06).

## 4. CLI

```sh
python3 -m scripts.openwrt_ap --site wroclaw_01 --device xiaomi_01 check
python3 -m scripts.openwrt_ap --site wroclaw_01 --device xiaomi_01 render --stage S1
python3 -m scripts.openwrt_ap --site wroclaw_01 --device xiaomi_01 render --stage S3 --target
```

| Command | Output |
|---|---|
| `check` | validation result, stage summary, credential policies (values not handled) |
| `render --stage S0` | the S0 expectations, the properties unknown until I2 (no operations) |
| `render --stage S1`…`S5` | the phase preview S(n-1)→S(n) (§6) |
| `render --stage Sn --target` | the complete target of stage n: present sections and options, required-absent sections and options, files, services, gates, marker |

| Exit code | Meaning |
|---|---|
| 0 | success, no unresolved owner decision |
| 2 | usage, identifier or configuration error |
| 4 | internal error (no traceback, no exception text) |
| 7 | success, but owner decisions are unresolved: the output is a valid offline preview and **not deployable** |

While an owner decision is unresolved, `check` and every `render` (S0–S5, phase delta and
`--target`) exit **7**, including stages whose phase delta has no NTP operation (I1-C2). Since
O3 was approved (2026-12-07), no decision is unresolved for `wroclaw_01`/`xiaomi_01`, so they
exit 0. The exit-7 path is tested with a synthetic architecture.

Argument errors print only the static usage line and a fixed message. argparse messages,
which quote the rejected value, are suppressed, and option abbreviations are disabled. Help
(`--help`) works normally. Configuration paths are built only from validated identifiers.
They must resolve inside the repository and must not be symbolic links.

**Filesystem writes.** The tool writes no files itself. Ordinary Python module invocation may
create bytecode caches (`scripts/openwrt_ap/__pycache__/`, ignored by Git). For strictly
write-free execution, use `python3 -B -m scripts.openwrt_ap ...` or set
`PYTHONDONTWRITEBYTECODE=1`. The test suite verifies the strict mode with `python3 -I -S -B`:
the repository tree (including caches) and a temporary `HOME` stay unchanged, and no
network- or process-capable module is newly imported.

## 5. Final state, overlays and stages

The device file describes only the **final** state (S5). Temporary conditions are lifecycle
overlays defined in reviewed code (`stages.OVERLAYS`):

| Overlay | Meaning | Stages |
|---|---|---|
| `recovery_lan` | `network.lan` `192.168.1.1/24` on `br-lan` with `lan2` only | S2–S3 (in S1 the original, untouched factory LAN is the recovery path) |
| `recovery_zone` | firewall zone `recovery` with an SSH-only rule | S2–S3 |
| `recovery_ssh` | second Dropbear instance `dropbear.recovery` bound with `DirectInterface='lan'` (`Interface` required absent), key-only | S2–S3 |
| `vaps_off` | no active VAP: the default `wifi-iface` sections are `disabled '1'` and no wireless interface exists (on the real S0 the radios themselves are **not** disabled, I2.8 P4) | S2 (asserted, not written: P-VAPS-OFF) |
| `radios_off` | all radios disabled | S3–S4 (written, before any production VAP exists) |

| Stage | Phase | Content of the phase delta |
|---|---|---|
| S0 | — | expected factory baseline; not a target; no operations |
| S1 | base | hostname and time zone; `system.ntp` client on and server off, with the approved server list (O3, `REPLACE_LIST`); the existing named `dropbear.main` set in place (never renamed; I2.8 P4) with password login off; sysctl file, sysupgrade list, marker package file; service states. The factory LAN is untouched |
| S2 | network | `br-trunk` (`wan`, `lan1`; `vlan_filtering`, `bridge_empty`); `bridge-vlan` 10/20/30/40/99 tagged on `wan` and `lan1`; VLAN interfaces with management `10.69.99.3/24`; `lan3` disabled; `wan`, `wan6` and `dhcp.wan` deleted; `br-lan` claimed as `br_lan` with `lan2` only; `network.lan` `ipaddr` owned as the exact list `['192.168.1.1/24']` (`REPLACE_LIST`, unchanged from S0) and `netmask` required absent; firewall defaults, default zones, forwardings and rules replaced by the management zone and rules plus the recovery overlay; `dropbear.main` bound to management (`DirectInterface`, `Interface` required absent); `dropbear.recovery` |
| S3 | wireless | default `wifi-iface` sections deleted; band, channel, width and country per radio (radio0 changes from the S0 default 5g to 2g), radios disabled; the six `ap_*` VAPs with credential references |
| S4 | finalize | recovery LAN, `br_lan`, `dhcp.lan`, recovery zone, rule and listener deleted and **required absent** from now on; `lan2` disabled |
| S5 | radios | `disabled` removed from the three radios (required absent). No credential operation, no recovery operation (R16, I1-R2) |

**Target semantics (I1-R2).** A stage target lists:
- the owned sections and options that must be present;
- the named sections that must be absent (`absent`, e.g. all recovery sections in S4 and S5);
- the options that must be absent (`Section.absent_options`): `dropbear.main.Interface` from
  S2, `dropbear.recovery.Interface` in S2–S3, `network.lan.netmask` in S2–S3, `disabled` on the radios in S5, and
  `isolate`/`bridge_isolate` on non-Guest VAPs.

**List and scalar options (I2.8 P4).** The real S0 holds `list ipaddr '192.168.1.1/24'` on
`network.lan` (CIDR, no `netmask`). `REPLACE_LIST` means: delete the option whatever its
current form (list or scalar of the same name), then add the items in order, so no stale
address survives a form change. `SET` replaces a list of the same name completely. The S2
recovery address is the exact existing S0 address, so recovery access is unchanged; an extra
or different address, a scalar `ipaddr` or a remaining `netmask` is a stage deviation.
`network.lan` is deleted and required absent from S4. The management interface is created by
the tool with scalar `ipaddr`/`netmask` (no prior form).

Everything else is **unmanaged** (the NTP server list is managed since O3 was approved). The
renderer refuses a target in which a previously owned section or option disappears without a
declared absence. This allows a future observed-state comparison (I2) to detect reintroduced
recovery configuration.

The S5 target equals the final model with no overlay (tested). The only legal transitions are
S0→S1→…→S5. Rendering never advances a stage.

A phase delta contains only operations of its own phase (`render.PHASE_SCOPE`, enforced). In
particular, the network phase contains no wireless and no credential operation.

## 6. Preview format, operations and marker

The preview is labelled `OFFLINE DESIRED-STATE PREVIEW -- not a live-device diff, not an
approved deployment script`. It is deliberately not `uci batch` syntax and **not an executable
sequence**. A phase preview has four groups (I1-R9). The line order is presentation:

1. `PREREQUISITE`: **mandatory** conditions. A future applier refuses the phase unless all
   of them hold.
2. Configuration changes, applied by the future transaction mechanism (I3) as one change set.
3. `VERIFY`: runtime verification and independent access checks.
4. `CONFIRM_MARKER`: the confirmed stage marker (`ap_provision.state`: stage,
   `desired_sha256`, tool version; no credentials and no digests).
   - The package file `/etc/config/ap_provision`, created by the S1 change set, must exist
     before the marker is written (V-MARKER-PACKAGE, a verification gate, not a
     prerequisite, because the phase itself creates the file).
   - The marker is written only when the future transaction completes successfully after
     groups 2 and 3.
   - It records a confirmation and is **never proof** that the changes or verifications
     succeeded.
   - The marker is not a configuration operation; the renderer refuses any other operation on
     `ap_provision`.

| Operation | Semantics |
|---|---|
| `SECTION` | create a named section of a type (the section must not pre-exist; the approved S0 baseline contains none of them) |
| `SET` / `SET_UNIQUE` | set a scalar option on a named section / on the single anonymous section of a type (`@system`, `@defaults`); never an index such as `@type[0]` |
| `REPLACE_LIST` | **complete, ordered, duplicate-free replacement** of a list option; a future applier deletes the list and adds the items in order, so applying twice gives the same result |
| `ADD_LIST_ITEM` | optional single-item addition; never emitted for an owned list and rejected there by `check_ops` |
| `DELETE_OPTION` | remove a scalar or a whole list option; "deleted only if present" for options of sections the tool did not create |
| `DELETE_SECTION` | delete a named section; sections not created by the tool are "deleted only if present" |
| `CLAIM_UNIQUE` | rename the single matching anonymous section (requires a PREREQUISITE observation) |
| `DELETE_OBSERVED_DEFAULTS` | delete anonymous default firewall sections, only if all match the approved S0 baseline |
| `FILE` / `SERVICE` | complete file content or required lines; enable/disable and running state |
| `PREREQUISITE` / `VERIFY` / `UNRESOLVED` / `CONFIRM_MARKER` | gates, open decisions and the confirmation marker |

Operations are grouped by a fixed package order (system, dropbear, network, dhcp, firewall,
wireless, files, services). Within a package they follow the reviewed target order. Repeated
rendering is byte-identical. Values are single-quoted (`'` becomes `'\''`). Control
characters, newlines and non-ASCII values are rejected.

## 7. Ownership

- **UCI packages:** `system`, `dropbear`, `network`, `dhcp`, `firewall`, `wireless`,
  `ap_provision`.
- **Files:** `/etc/sysctl.d/99-l2-ap.conf`, `/etc/sysupgrade.conf` (required lines only) and
  `/etc/config/ap_provision`.
- **Services:** `dnsmasq`, `odhcpd`, `uhttpd` (disabled); `dropbear`, `firewall`, `sysntpd`
  (enabled).

Every section the tool may create, set, claim or delete is listed in `render.OWNED_SECTIONS`.
An operation on any other section is an internal error. The tool never owns hardware-specific
options (`path`, `macaddr`, `ula_prefix`, `cell_density`): it never asserts, copies or renders
them.

## 8. Credentials (R16)

| Property | I1 behavior |
|---|---|
| Reference | each SSID has a `secret_ref`; both Guest VAPs share `zeon-guest` |
| Policy | Work 16, Home 16, IoT 8, Guest 8, Management 32 characters (printable ASCII); Management `random_required` (documented; randomness cannot be proven from a value) |
| Presence / policy compliance | `model.check_credential` checks only these two properties; I1 uses it only in tests with synthetic values |
| Exact equality / cross-AP parity | always `NOT VERIFIED` |
| Storage | Never in Git, persistent controller state (including the stage marker), logs or review artifacts; no digests and no secrets files. Previews show `<secret:ref>`. Values necessarily exist in the device's protected wireless configuration and in sensitive configuration backups (AD-31) |
| Radios phase | S5 contains no credential operation, so no credential prompt is needed |

An empty final-state plan (a future I2+ feature) must be qualified with "credential equality
not verified" unless equality was actually checked.

## 9. Radio baseline (D4, AD-36) and owner decision O3

**Radio baseline.**
- Settings: channel 1 HT20 (IoT, `radio0`), channel 36 HE80 (Work, Home, Guest, Management;
  `radio1`), channel 11 HE20 (Guest, `radio2`), country PL.
- These are the `xiaomi_02` values, so the two APs are co-channel. This is deliberately
  unoptimized.
- No DFS, HE160, WPA3 or 802.11r.
- RF measurement and channel planning are future work.
- Real S0 (I2.8 P4, owner-reported): `radio0` 5g channel 36 VHT80, `radio1` 5g channel 36
  HE80, `radio2` 2g channel 1 HE20; no `disabled` option on the radios; the three default
  `wifi-iface` sections `disabled '1'`. Runtime: all radios up, zero wireless interfaces. phy0
  supports 2.4 and 5 GHz, phy1 5 GHz HE, phy2 2.4 GHz HE. The approved assignment is kept:
  `radio0` 2g HT20 channel 1 (IoT), `radio1` 5g HE80 channel 36, `radio2` 2g HE20 channel 11.
  `band` is therefore owned from S3. The observed radio-to-PHY mapping is consistent with these
  roles; final verification is the practical gate P-RADIO-MAPPING (S3, I4).

**O3 (NTP server selection) is approved (owner decision, 2026-12-07).**
- NTP client enabled, NTP server disabled.
- Approved servers, exactly and in this order: `0.pl.pool.ntp.org`, `1.pl.pool.ntp.org`
  (the same servers the `hex` baseline uses as a client).
- `servers_decision = "approved"` with this list is recorded in both the TOML and
  `APPROVED_SITES`. Any other list is refused (I1-R8).
- S1 renders `REPLACE_LIST system.ntp.server` with the complete list, and S1–S5 own it. The
  S0 pool servers are not compared in the approved S0 (names only).
- `check` and `render` no longer report `UNRESOLVED O3` and exit 0. The desired state digest
  changed to `90dd0b9a06f52253e15bc6965893d31be904420f9254be9dfad36a7cf896ec87`.

## 10. Baselines, prerequisites and runtime verification (I1-C6, I1-R1, I1-R3, I1-R4)

**Baselines** carry a provenance:

| Provenance | Meaning | I1 |
|---|---|---|
| `EXPECTED_DOCUMENTED` | `stages.EXPECTED_S0`: partial expected-property assertions from documented OpenWrt 25.12 defaults | printed by `render --stage S0` |
| `RECONSTRUCTED_TEST` | `tests/fixtures/openwrt_ap/s0_reference_uci_export.txt`: the reference S0 shape reconstructed from the owner-reported live exports (I2.8 P4), withheld identifiers replaced by synthetic values; not an observed export, not approved | compared in tests |
| `SYNTHETIC_TEST` | `tests/fixtures/openwrt_ap/synthetic_s0_uci_export.txt`, hand-written from documented defaults; superseded by P4 and kept only as a negative fixture | refused shape in tests |
| `OBSERVED` | a real device export (I2, owner review required) | **refused** |

`check_expected_s0` reports two separate results:

1. **Expected-property match** (layer 1, partial): the `EXPECTED_S0` assertions. For example,
   firewall rule names must come from the documented default list.
2. **Exact reference match** (layer 2): an exact comparison with
   `stages.reference_s0_baseline()`, the complete reference S0 shape (I2.8 P4). Every section,
   option and list is listed and every value is compared, except hardware- or device-specific
   options, the NTP server list (O3) and the default SSID (names only). It reports:
   - missing sections and rules;
   - unexpected sections (including additional `system` sections) and unexpected packages;
   - duplicates;
   - missing or different security-relevant options (firewall policies and rule
     source/protocol/target, zone networks, masquerading, Dropbear authentication and port,
     DHCP `ignore`, NTP server mode, radio band, default interface encryption and
     `disabled`, LED sections);
   - any option that the baseline does not list.

Neither result is an **approved baseline match**. That requires the owner-approved observation
of the real device in I2 (P-S0-BASELINE), and the first observation is never adopted as trusted
automatically. `S0Result.authorizes_mutation` is always false.

Deviations name sections and option names, never values, and are never normalized away. The
properties that remain unknown until I2 are listed in `stages.UNKNOWN_UNTIL_I2` and printed by
`render --stage S0`:
- the exact S0 baseline itself: only the owner-approved observation (I2.9) is
  authoritative;
- the NTP server list (O3);
- hardware- and device-specific values and the default SSID (never compared);
- the final radio-to-PHY mapping (P-RADIO-MAPPING);
- the exact APK feed list.

**PREREQUISITE gates are mandatory.** They are recorded in the offline model, and enforcement
against the actual device state belongs to I2/I3.

| Stage | Prerequisites |
|---|---|
| S1 | approved real S0 baseline; exactly one `dropbear` section, the named `dropbear.main` (P-DROPBEAR-UNIQUE); exactly one anonymous `system` section; `system.ntp` present; key-only login verified before password login is disabled (R5) |
| S2 | exactly one `br-lan` device; firewall defaults exactly as approved; `wan`/`wan6`/`dhcp.wan` observed; no active VAP (P-VAPS-OFF: default `wifi-iface` sections disabled and zero wireless interfaces; a radio that is up is not evidence of broadcasting); `ip-bridge` prepared offline from a trusted source with verified integrity in I2, and installed on the isolated device only in an authorized I4 operation (P-IP-BRIDGE-READY) |
| S3 | default `wifi-iface` names observed; radio-to-PHY mapping verified (P-RADIO-MAPPING) |
| S4 | **P-TRUNK-VLAN-VERIFIED** (V-BRIDGE-VLAN passed while isolated); **P-FAILSAFE-TEST** (AD-37, R17, before the production cutover); **P-TOPOLOGY** (approved AD-16 cabling, authorized cutover M8e); **P-MGMT-ACCESS-VERIFIED**, a fresh SSH connection to `10.69.99.3` through Management VLAN 99 with the trusted host identity and the administrative key, independent of the `lan2` recovery connection |
| S5 | **P-S4-CONFIRMED**, **P-MGMT-ACCESS-VERIFIED**, **P-TOPOLOGY** |

**Kernel VLAN validation before cutover (I1-R3).**
- V-BRIDGE-VLAN is a practical verification on the **isolated** device after S2 (I4), using
  `ip-bridge`. It checks:
  - `wan` and `lan1` are tagged members of exactly VLANs 10, 20, 30, 40 and 99;
  - there is no PVID or untagged/native VLAN, and no VLAN 1.
- No production cutover may occur before it passes (P-TRUNK-VLAN-VERIFIED).
- The check is repeated after the cutover (V-BRIDGE-VLAN-PRODUCTION, S4).
- Nothing is downloaded or installed in I1.

**VERIFY gates** are runtime effects that the offline preview cannot establish. They are
printed as `NOT VERIFIED; runtime effect not claimed`:
- port disabling via device `enabled=0` (`lan3` in S2, `lan2` in S4);
- renaming of the claimed anonymous `br-lan` section, and a single key-only Dropbear
  instance after S1 (V-DROPBEAR-SINGLE; `dropbear.main` is not renamed);
- the firewall state after the defaults are removed;
- bridge VLAN membership (isolated and after the cutover);
- recovery and management Dropbear listener binding, and key-only methods (R18.4);
- runtime sysctls after reloads (R18.3);
- service states;
- radios off while isolated;
- recovery removal and Management access afterwards;
- radio activation via removing `disabled`;
- runtime Guest port isolation, where transient exposure is not excluded (R18.10);
- client acceptance.

## 11. Milestones and review gates

| Milestone | Content | Gates |
|---|---|---|
| I0 | documentation checkpoint | done (`fadc3cb`) |
| I1 | offline model, stages, previews, CLI | completed and reviewed 2026-12-06 (I1 final review); offline only |
| I2 | SSH transport, trust enrollment from the owner-accepted `known_hosts`, read-only probes, observed and owner-approved S0, configuration backup, offline `ip-bridge` preparation | R15 (strictly read-only commands); R18.1, R18.5, R18.9. I2.1–I2.7 implemented offline and reviewed and approved offline by the owner 2026-12-07; I2.8 and I2.9 completed 2026-12-07 (§21); O3 approved 2026-12-07 |
| I3 | transactions, snapshots (`/etc/ap-txn/`), 300 s watchdog, rollback, marker confirmation | **Superseded (AD-38), not implemented.** Planned gates: R13, R14, R15; R18.2, R18.6–R18.8 |
| I4 | isolated rollback acceptance tests, then S1–S3 while isolated; `ip-bridge` installation (authorized) and V-BRIDGE-VLAN; practical Failsafe test (AD-37, R17) | **Superseded (AD-38).** S1–S3 applied manually and structurally validated; `ip-bridge` installed from a verified offline index; Failsafe test intentionally skipped |
| I5 | AD-16 cutover (M8e), S4, S5; VLAN verification repeated | **Superseded (AD-38).** Cutover, S4 and S5 applied manually; runtime VLAN membership checked; final S5 CLI validation not performed |
| I6 | acceptance tests, backups, documentation | **Superseded (AD-38).** Manual functional acceptance and final backup (`xiaomi-openwrt-migration.md` §28) |

R18 items handled in I1:
- **R18.5:** the S0 fixture is reviewed against the expected and exact synthetic baselines,
  and observed input is refused.
- **R18.9 (partial):** the managed package list, named-section ownership and required absence
  are validated offline. Refusing out-of-band mutations needs I2/I3.
- **R18.3, R18.4, R18.10:** recorded as VERIFY gates.

Requirements carried from the I1 final review into later review gates (in addition to all
R13–R18 obligations):
- **I2:** sanitize untrusted observed UCI package, section and option identifiers before they
  appear in diagnostics; never use the synthetic baseline for device approval.
- **I2/I3:** revalidate prerequisites and the observed state before every phase; a stage
  marker alone is insufficient evidence.
- **I3:** separate the transaction-critical S5 verification from the extended I6 client
  acceptance tests.

## 12. UCI export parser and limitations

The parser (`uci.parse_export`) supports a narrow grammar:
- `package`, `config`, `option`, `list` and `#` comments;
- single- and double-quoted or backslash-escaped values, printable ASCII only.

It rejects ambiguous input instead of normalizing it:
- a name used both as an option and as a list;
- duplicate options;
- duplicate named sections in a package;
- repeated package declarations;
- content outside a section.

Repeated anonymous sections and repeated list entries are accepted. In I1 it is used only on
synthetic fixtures, and compatibility with every OpenWrt export is not claimed.

Further limitations:
- The S0 expectations are derived from documentation and a synthetic fixture. They have not
  been compared with a real `xiaomi_01` export.
- The UCI shape mirrors the `xiaomi_02` reference (`sites/wroclaw_01/docs/xiaomi-openwrt-migration.md`
  §15–§19). Its option-level correctness on OpenWrt 25.12.6 is not validated by the tool.
- The preview does not prove syntax, deployability or runtime behavior. It cannot detect
  out-of-band changes on a device.
- The secret-material heuristic in the TOML loader is defense in depth, not a secret
  scanner. Manual review and leak scans remain mandatory.
- `xiaomi_02` has no desired file and is not managed by the tool.

## 13. I2 commands and exit codes

All I2 commands take `--site SITE --device DEVICE`.

**Mutating-command authorization (I2 plan §8, I2-C6).** Every mutating command requires all
four of the following, in every run. Nothing is stored, so there is no retry state.
1. The flag `--confirm`. Without it the command refuses with exit 3 before doing anything.
2. An interactive terminal on stdin. Without one: exit 3.
3. A printed summary of what will change. It is printed after the read-only preconditions
   and immediately before the mutation, and it contains no key material.
4. The typed phrase, entered exactly. A wrong phrase refuses with exit 3; nothing was
   changed.

| Command | Phrase |
|---|---|
| `trust import` | `trust <device> <last 8 characters of the displayed fingerprint>` |
| `enroll-key` | `enroll <device>` |
| `baseline bind` | `bind <device>` |
| `backup create` | `backup <device>` |
| `backup discard-remote-temp` | `discard <device>` |
| `package manifest` | `manifest <device>` |

Correction (2026-12-07): an earlier I2.1–I2.7 draft used a single flag,
`--authorize-mutation`, and a two-step `--confirm-fingerprint` import. It was replaced by
the approved mechanics above (I2 plan §8, I2-C6).

| Command | Contacts device | Writes | Notes |
|---|---|---|---|
| `localnet --endpoint E [--owner-confirms-cabling]` | no | nothing | local preconditions of an endpoint (§14) |
| `trust show` | no | nothing | trust store state; key and fingerprint not printed |
| `trust import --endpoint recovery --from PATH --confirm` | no | local trust store | prints alias, key type and fingerprint for comparison with the independent I0 record; the same key reports `already-trusted` without the phrase; a different key refuses (exit 6) |
| `auth-methods --endpoint E` | yes, no credentials | nothing | offered methods; success without credentials is unsafe (exit 10); only approved method names (`publickey`, `password`, `keyboard-interactive`, `hostbased`, `gssapi-with-mic`, `gssapi-keyex`) are ever printed, and any other offered token is withheld and refused (exit 10) |
| `enroll-key --endpoint recovery --confirm` | yes, password once | device `authorized_keys` | §17 |
| `verify-key --endpoint E` | yes, key only, plus one probe without credentials | nothing | four separate properties (a)–(d), §17 |
| `preflight --endpoint E` | yes, key only | nothing | trust, `ssh -G` policy, platform identity, pending changes, transaction and residue; baseline and binding reported, missing is not an error (I2-C2) |
| `observe --endpoint E` | yes, key only | nothing | bracketed observation and presentation (§18) |
| `baseline propose --endpoint E` | yes, key only | nothing | proposal text for owner review (§19) |
| `baseline bind --endpoint E --confirm` | yes, key only | local binding | needs an approved baseline (§19) |
| `validate --endpoint E --stage Sn` | yes, key only | nothing | needs approved baseline, binding and a stable observation; refuses any `/etc/ap-txn` residue (R18.2) |
| `plan --endpoint E --stage Sn` | yes, key only | nothing | read-only plan to the adjacent next stage; never executed |
| `backup create --endpoint E --label L --confirm` | yes, key only | device `/tmp` file (removed after transfer); local backup set | §20; `L` matches `[a-z0-9-]{1,32}` |
| `backup discard-remote-temp --endpoint E --confirm` | yes, key only | removes the fixed device `/tmp` archive | only after type, owner, size and SHA-256 are re-verified (§20) |
| `backup status` | no | nothing | local sets |
| `package manifest --dir D --manifest M --confirm` | no | manifest file | §21 |
| `package verify --dir D --manifest M` | no | nothing | §21 |

Exit codes: 0 ok; 2 usage/configuration; 3 refused (authorization or precondition; nothing
changed); 4 internal; 5 transport; 6 identity/trust/binding; 7 valid desired-state result with
unresolved owner decisions (`check`, `render`, `validate` S1+, `plan` only, never observation
commands); 8 authentication; 9 remote, protocol or inconsistent observation; 10 deviation or
unsafe condition; 11 indeterminate; 130 interrupted.

**Indeterminate (I2-C1).**
- A remote mutation "may have started" from the moment the tool is about to spawn `ssh` for
  a mutating command (`enroll`, `backup_create`, `backup_remove`).
- From then on, the following all end with exit 11, never 130 or 4:
  - every outcome that does not prove the command never ran;
  - Ctrl-C, and internal errors;
  - an `ssh` 255 caused by anything other than a host-key or authentication rejection;
  - a trust-store change, or an unreadable trust store, detected by the revalidation after
    each connection (final review F3). After a mutation may have run, this is reported as
    "host identity and mutation outcome are both uncertain" and is never an ordinary
    identity failure (exit 6). The same applies to a failed identity or trust check on the
    key-only verification that follows an enrollment reported as ADDED.
- Read-only commands keep normal identity-failure semantics: a trust-store change detected
  after a read-only session is exit 6.
- There is no persistent retry journal. A retry is a new invocation: it runs the operation's
  fresh precondition checks (preflight, residue, observation) and needs a new explicit
  authorization. It is not refused because of a previous run.

## 14. Bootstrap order, endpoints and local network preconditions

**Bootstrap order (I2-R2).** No step depends on a later one:

1. `localnet`
2. `trust import`
3. `auth-methods`
4. `enroll-key`
5. `verify-key`
6. `preflight`

`observe` and `baseline propose` follow. Initial `preflight`, `observe` and `baseline propose`
work without an approved baseline or binding (I2-C2).

**Endpoints** come from the reviewed desired model, never from the command line:
- recovery: 192.168.1.1, the factory LAN;
- management: the device's management address, 10.69.99.3.

Each device command checks the preconditions of its endpoint first. Device connections
through the management endpoint are refused in I2: management exists only from S2. Its
preconditions are implemented and testable with `localnet`.

**Recovery preconditions (I2-C5).** Collected with fixed local commands: `route -n get`,
`route -n get -inet6 default`, `netstat -rn` and `ifconfig -a`.
- The route to 192.168.1.1 is on-link through exactly one interface.
- That interface has exactly one address in 192.168.1.0/24. The address is not .1 and not in
  the factory DHCP pool .100–.249; 192.168.1.10/24 is proposed.
- No other interface has an address in that subnet.
- There is no IPv4 default route and no usable IPv6 default route (L-NO-DEFAULT6). There is
  one exception, I2.8 practical finding P1. An IPv6 default route is accepted only if all of
  the following hold:
  - it is interface-scoped (`I` flag);
  - it is on a tunnel interface (`utunN`);
  - its gateway is link-local with a scope equal to its interface;
  - that interface is listed with only link-local IPv6 addresses (at least one) and no IPv4
    address;
  - `route -n get -inet6 default` finds no effective unscoped default route (`not in
    table`).

  An accepted route is reported as an explicit `NOTE L-NO-DEFAULT6 exception` naming the
  interfaces, never addresses. The following still fail:
  - unscoped defaults, and scoped defaults on physical interfaces;
  - non-link-local gateways or tunnel addresses, scope mismatches and unknown interfaces;
  - any effective unscoped default route.

  Unreadable or ambiguous route facts are refused (exit 3).
- There is no route overlapping 10.0.0.0/8.
- No other interface has a non-loopback, non-link-local IPv4 address.
- The owner confirms the cabling with `--owner-confirms-cabling`.

The cabling confirmation is reported as "owner-confirmed (not tool-verified)", separately
from the observed facts.

**Practical finding P1 (I2.8, 2026-12-07; base commit b353939; owner-reported).**
- The first live `localnet --endpoint recovery` run on the isolated xiaomi_01 recovery
  network passed 9 of 10 checks. Only L-NO-DEFAULT6 failed (exit 3).
- Facts:
  - Wi-Fi `en0` had the static 192.168.1.10/24;
  - there was no IPv4 default route and no DNS;
  - ping to xiaomi_01 succeeded 5/5;
  - IPv6 was disabled on Wi-Fi.
- `netstat -rn -f inet6` still listed eight macOS system tunnel routes,
  `default fe80::%utunN UGcIg utunN` (utun0–utun7). All were interface-scoped (`I`).
- Lookups:
  - `route -n get -inet6 default` and `route -n get -inet6 2606:4700:4700::1111` both
    returned "not in table";
  - `scutil --nwi` reported no IPv6 state;
  - `scutil --nc list` reported no connected service;
  - the utun interfaces carried only fe80::/64 addresses.
- Fix: the scoped-tunnel exception above. It is fail-closed, utun is not blanket-ignored,
  and all other isolation checks are unchanged. Regression tests use the observed route
  format.

**Management preconditions.** Kept separate from the recovery checks:
- an on-link route through one interface with exactly one management-network address, which
  is not a device address;
- no address or route in 192.168.1.0/24;
- a default route is allowed.

**Topology for I2.8 (I2-R1).** Owner-reported, not tool-verified:
- ZTE → hex `ether1`;
- hex `ether2` → xiaomi_02 WAN;
- the hex `ether3` ↔ hap `ether1` link is disconnected;
- hap `ether2` → xiaomi_01 `lan2`;
- xiaomi_01 WAN is disconnected;
- hap Lab DHCP is disabled.

The controller (MacBook, no Ethernet adapter) reaches xiaomi_01 only over its Wi-Fi:
MacBook Wi-Fi → hap `Zeon-Lab` → hap `ether2` → xiaomi_01 `lan2`.
- The MacBook Wi-Fi interface has the static address `192.168.1.10/24`, with no gateway and
  no DNS.
- Unrelated network paths are disabled: other interfaces, VPNs, tethering and Thunderbolt
  bridges. The Wi-Fi interface itself is required and stays enabled.

Never reconnect hap to hex while xiaomi_01 is attached. `localnet` observes the route,
addresses and default routes of the Wi-Fi interface. The path through hap, hap's disabled
Lab DHCP and the absence of DNS servers are owner-confirmed (`--owner-confirms-cabling`),
not tool-verified.

## 15. SSH transport and runner

**Runner (`runner.py`, I2-R4).** It is the only module that imports `subprocess`.
- **Process start:** absolute executable, `close_fds`, scrubbed environment
  (`PATH=/usr/bin:/bin`, `HOME`, `LC_ALL=C`, `LANG=C`; no askpass or display variables),
  `cwd=/`. `SSH_AUTH_SOCK` is added only for KEY_ONLY children, after validation (agent
  policy below).
- **Process groups:**
  - batch children run in a new session and are terminated as a process group;
  - the interactive enrollment child stays in the terminal's group and only its PID is
    signalled, never the owner's terminal process group.
- **I/O:** bounded stdout, stderr and stdin through reader and writer threads.
- **Cancellation:** timeout, output overflow, thread failure and Ctrl-C share one locked
  cancellation path. SIGTERM is followed by SIGKILL after 2 s.
- **Cleanup:**
  - joins are bounded;
  - a descendant holding a pipe is killed with the group while the group still exists, and is
    otherwise reported as PIPE_HELD;
  - the child is always reaped;
  - descriptors are closed by their owning threads only.
- **Status:** the local outcome (`ok`, `timeout`, `output-limit`, `thread-failed`,
  `interrupted`, `pipe-held`, `spawn-failed`) is separate from the exit status.
  `Result.remote_status()` is `None` unless the outcome is `ok` and the child was reaped. The
  transport never reads `exit_code` otherwise.

**SSH policy (`sshargs.py`).**
- `/usr/bin/ssh -F /dev/null -T -e none`, with the following options:
  - host key: `StrictHostKeyChecking=yes`, `UserKnownHostsFile=<tool known_hosts>`,
    `GlobalKnownHostsFile=/dev/null`, `HostKeyAlias=<device>.<site>.home-infra`,
    `HostKeyAlgorithms=<pinned>`, `CheckHostIP=no`, `UpdateHostKeys=no`;
  - agent: `IdentityAgent` per profile (agent policy below); `ForwardAgent=no` and
    `AddKeysToAgent=no` in every profile;
  - multiplexing: `ControlMaster=no`, `ControlPath=none`;
  - proxies and forwarding: `ProxyCommand=none`, `ProxyJump=none`, `ClearAllForwardings=yes`,
    `PermitLocalCommand=no`;
  - destination: explicit port 22, user `root`, `--`, and the IPv4 literal.
- Profiles:
  - KEY_ONLY: BatchMode, IdentitiesOnly, the configured identity, public key only; the
    existing SSH agent may provide that identity;
  - PASSWORD_ENROLL: `PreferredAuthentications=password`, keyboard-interactive off, one
    prompt, public key off;
  - METHOD_PROBE: no credentials at all.
- Before the first connection of each profile, `ssh -G` (which does not connect) prints the
  effective configuration. It is checked against the policy, and any violation refuses
  (exit 10). The check covers `identityagent`, `identitiesonly`, `addkeystoagent` and
  `forwardagent` per profile; an explicit socket path in `identityagent` is a violation.

**Agent policy (I2.8 practical finding P2; supersedes the earlier "no agent in any
profile" policy).**
- KEY_ONLY uses `IdentityAgent=SSH_AUTH_SOCK`: OpenSSH reads the socket path from the child
  environment, so the path never appears in argv or `ssh -G` output. `IdentitiesOnly=yes`
  with the configured `IdentityFile` restricts the agent to that one identity;
  `BatchMode=yes` and `PreferredAuthentications=publickey` remain.
- PASSWORD_ENROLL and METHOD_PROBE use `IdentityAgent=none` and get no `SSH_AUTH_SOCK` in
  their environment. The method probe therefore works without an agent.
- `ForwardAgent=no` and `AddKeysToAgent=no` in every profile.
- Socket validation (`transport.agent_socket`), before any process is started for a
  KEY_ONLY session. `SSH_AUTH_SOCK` must be:
  - absolute, without newline or NUL, at most 103 bytes;
  - a socket (checked with `lstat`, so a symlink is refused) owned by the current user;
  - in a directory owned by the user or root that is not writable by group or others.

  Anything else refuses with exit 3 and a fixed message that names neither the path nor
  the reason detail.
- Two separate questions, checked separately:
  - a valid socket only shows that an agent endpoint of the current user exists. It does
    **not** prove that an agent listens there or that the configured key is loaded;
  - whether the configured key is available is decided only by the SSH authentication
    itself. A KEY_ONLY authentication failure gives exit 8 with a fixed hint to load the key
    manually; raw ssh stderr is never shown.
- Residual limitation: the validation is a point-in-time check (time-of-check to time-of-
  use). Between the check and the `ssh` start, a process running as the same user could
  replace the socket or the agent behind it. The tool does not defend against the owner's
  own account being compromised; host-key pinning and the fixed remote commands still
  apply in that case.
- The tool never starts an agent, loads keys, asks for passphrases, or reads or changes
  private keys. Diagnostics never contain the socket path, key material or ssh stderr.

**Manual agent procedure (owner, outside the tool).** If the configured administrative key
is passphrase-protected and not in the agent:
1. `ssh-add <configured private key file>`; ssh-add asks for the passphrase itself.
2. `ssh-add -l`: confirm that the configured key's fingerprint is listed (do not record
   the fingerprint in the repository).
3. Rerun the key-only command, for example `verify-key`.

This matches the earlier note in `sites/wroclaw_01/docs/architecture.md` (`ssh-add`, then
`BatchMode=yes`).

**Practical finding P2 (I2.8, 2026-12-07; owner-reported).**
- Evidence:
  - localnet PASS 10/10 after P1; trust import PASS; method probe PASS
    (publickey, password);
  - enrollment returned ENROLLED_UNVERIFIED (exit 8);
  - independent inspection: `authorized_keys` exists, root-owned, mode 0600, one ED25519
    entry; the SHA-256 of the public key's Base64 representation matches between
    controller and device;
  - direct OpenSSH with the configured identity, `IdentitiesOnly=yes` and `BatchMode=yes`
    succeeds through the existing agent; the identical command with `IdentityAgent=none`
    fails;
  - `ssh-keygen -y` shows the administrative private key is passphrase-protected.
- Conclusion: enrollment succeeded on the device; the failure was the controller-side
  no-agent policy, which cannot use an encrypted key in BatchMode.
- Fix: the agent policy above.
- Status: implemented and tested offline with synthetic sockets (commit 7e51b80).
  Practically verified by the owner on xiaomi_01 (owner-reported, 2026-12-07): with the key
  loaded in the existing agent, `verify-key` and `preflight` both returned exit 0.

**Transport (`transport.py`).**
- Only commands from `remote_commands.REMOTE_COMMANDS` are sent: fixed strings in one
  reviewed module, split into READ_ONLY and MUTATING sets.
- Data a script needs (the public key line, the expected backup digest and size) goes on
  stdin and is validated by the script.
- `ssh` exit status 255 is classified from bounded stderr into identity (6), authentication
  (8) or transport (5). Stderr is never printed.
- The trust store is validated before and re-read after each connection; a change gives
  exit 6.

## 16. Local state, trust store and controller settings

**Controller settings (I2-R11).** `sites/<site>/network/openwrt-ap-controller.toml` (schema 1)
holds `admin_identity = "~/.ssh/<name>"` and `admin_key_type = "ssh-ed25519"`.
- It is read only by device commands, never by `check` or `render`, and it does not affect
  `desired_sha256`, the desired TOMLs, `SCHEMA_VERSION` or the golden previews.
- The private key is only checked with `stat`: regular file, owned by the user, no group or
  other access. It is never opened.

**Local state.** `~/.local/state/home-infra/<site>/<device>/` with `home-infra` and below at
mode 0700.

Path safety (I2-R3):
- The home directory comes from the password database.
- Ancestors above home must be root- or user-owned and not group/other writable. Home and
  every component below must be user-owned, not symlinks and not group/other writable.
- Access is directory-relative: `O_DIRECTORY|O_NOFOLLOW`, `fstat` on each descriptor,
  `O_CREAT|O_EXCL` for new 0600 files, and links and renames relative to directory
  descriptors.
- Nothing is chmodded, repaired or deleted.
- Residual risk: a process running as the same user already controls the account and is
  out of scope.

**Trust store (I2-R3, I2-C4).**
- `trust.json` is the authoritative record: alias, algorithm, base64 blob, source and time.
  `known_hosts` is derived from it as exactly one line.
- The store is CONSISTENT only if both files exist with mode 0600, both parse strictly,
  they correspond, and there is no residue (`*.new` or `trust-import.lock`). Otherwise it is
  INCONSISTENT and every device command refuses with exit 6. Read-only commands never
  repair it.
- Import:
  1. Create `trust-import.lock` exclusively. A held or stale lock refuses and is never
     removed by the tool.
  2. Refuse a different existing key. The same key reports `already-trusted`.
  3. Write `known_hosts.new` and `trust.json.new` exclusively, rename `known_hosts` first
     and `trust.json` second, then fsync the directory.
  4. Remove the lock only if it is still the lock this import created.
- Candidates come only from an owner known_hosts file (owner-owned, not group/other
  writable). Plain and hashed entries are supported. Wildcard, negated and marker entries for
  the host refuse.
- **Manual recovery** after an interrupted import:
  1. Inspect the directory.
  2. Remove `*.new`, the lock and any partial `trust.json`/`known_hosts`.
  3. Import again.

## 17. Administrative key enrollment (I2-R5, I2-C3)

**Local side.**
- The public key `<admin_identity>.pub` is read only by an authorized `enroll-key`. It must
  be exactly one `ssh-ed25519` line, and the blob is parsed strictly: the type string, a
  32-byte key and nothing after it.
- The line sent is `ssh-ed25519 <blob> home-infra-<site>`, built in memory. The source
  comment is ignored, and no file is modified locally.
- `password` must be offered (method probe). OpenSSH prompts for the root password on the
  terminal; the tool never handles it.

**Remote side.** A fixed POSIX `sh` script (BusyBox) receives the line on stdin.
1. Lock: `mkdir /tmp/home-infra-enroll.lock`. It is cooperative only, and removed only if it
   holds the script's PID.
2. Refuse when:
   - the directory or the file is a symlink, foreign-owned or group/other writable (checked
     also when the key is already present), or the file is not a regular file;
   - a temp file exists (residue, never removed);
   - any line contains CR or is neither blank, a comment nor `<known type> <base64>
     [comment]` (lines with options are UNSUPPORTED).
3. If the blob is already present on an option-free line: ALREADY_PRESENT.
4. Otherwise create the temp file exclusively (`set -C`), copy the original with checked
   steps, add a newline if the original lacks one, append the line and `chmod 600`.
   Whether the original existed is recorded once, before validation, and every later step
   uses that record.
5. Immediately before replacement, re-check the recorded state (final review F5):
   - if the original existed, it must still be a regular file, not a symlink, with the
     same size and copied prefix (`cmp`);
   - if it was absent, it must still be absent.
   A disappearance, an unexpected appearance or a change refuses before the commit point
   with `ENROLL_FAILED` (a symlink: `ENROLL_UNSAFE`). Our temp file is removed, and
   whatever is at the path is left untouched. The cooperative lock covers only cooperating
   enrollments; an external writer between this check and `mv` remains a documented
   limitation.
6. Print `ENROLL_COMMITTING`, then `mv` (the commit point), then `sync`.

**Outcomes.**

| Outcome | Exit | Meaning |
|---|---|---|
| ADDED | 0 | committed and synced, then verified with a key-only no-op |
| ALREADY_PRESENT | 0 | no change |
| BUSY | 3 | lock held; no change |
| RESIDUE, UNSUPPORTED, UNSAFE | 10 | no change |
| FAILED | 9 | before the commit point; original untouched; temp file removed |
| ENROLLED_UNVERIFIED | 8 | committed, but `sync` or key-only access not confirmed |
| INDETERMINATE | 11 | the commit point may have been reached; the original file is **not** claimed unchanged |

**Verification (`verify-key`, R5).** Four properties are reported separately. Success of
BatchMode is never reported as the server's key-only policy.
- (a) Key-based authentication: a KEY_ONLY session runs the identity probe, and the host key
  is verified against the tool trust store.
- (b) The client is configured key-only: argv construction plus the `ssh -G` self-check.
- (c) The server is configured to reject passwords: from UCI dropbear `PasswordAuth` and
  `RootPasswordAuth`. Expected NO at S0, because password login stays enabled until the S1
  transaction.
- (d) The methods the server actually offers: a method probe without credentials. Expected
  `publickey, password` at S0 and `publickey` alone after S1.

The script was tested locally with `/bin/sh` and macOS userland. Not yet verified on the
device's BusyBox: `ls -ldn` field layout, `head -c`, `tail -c`, `cmp` and `wc` (§21
limitations; I2.8).

## 18. Observation, presentation and comparison

**Probes (I2.3).**
- They are read-only commands from the READ_ONLY set:
  - board and release identity, boot id and uptime, `/etc/config` listing;
  - `uci changes` (count only) and `uci export` of network, dhcp, firewall, system, dropbear,
    wireless and the marker;
  - interface dump, port carriers, route tables, wireless status (counts only);
  - enabled flags and running services (names and counts; command lines dropped);
  - TCP listeners (ports only), installed packages (name and version; see practical
    finding P3 in §21), apk version, key names and feeds;
  - forwarding sysctls, nftables summary, system info, `/etc/ap-txn`, clock,
    `sysupgrade.conf`, `authorized_keys` line count, residue flags.
- Parsers are strict. JSON rejects duplicate keys and NaN and has size and depth caps. Errors
  carry fixed, value-free categories.

**Bracketed observation (I2-R6).**
- These items are read at the start and again at the end:
  - boot id;
  - `uci changes` output;
  - `/etc/ap-txn`;
  - every managed export and the marker.
- Their SHA-256 digests are held only in memory for the run. Any difference makes the
  observation INCONSISTENT (exit 9).
- The overall deadline is 300 s.
- The result is a "stable observed snapshot, not atomic": a change made and reverted between
  the brackets is not detected.
- **Pending changes:** non-empty `uci changes` block every operation that needs a clean
  state (eligibility, bind, plan, backup), even when identical at both brackets.

**Presentation (I2-R7)** has four layers: parse, internal state (`repr` withheld),
allowlisted presentation, eligibility.
- A value is printed only if its section name, option name and value pass allowlists (known
  names; fixed enums; strict IPv4, number or `htmode` shapes). Otherwise `<unexpected-name>`,
  `<unexpected-option>` or `<value withheld>` is printed.
- Section types are printed only from the approved list: the reviewed S0 baseline types,
  the I1 target types and the default-deletion types. Any other type is printed as
  `<unexpected-section-type>` (final review F2). The same placeholders are used in every
  comparison diagnostic (approved and stage blocks).
- Hostnames are printed only when they equal `OpenWrt` or the desired hostname.
- Keys, SSIDs, NTP servers, command lines, feed URLs and unknown packages are counted, never
  printed.

**Comparisons (I2-R12).** Three blocks, never merged:
- expected: documented defaults, partial;
- approved S0: exact;
- stage E(Sn): the approved S0 with the I1 target of Sn applied.

NOT_COMPARED properties are hardware-specific options, credential values and
baseline-`other` names. They are listed and never count as equal. Unowned baseline options
**and lists** must still be present at every stage (a missing unowned list is a deviation,
final review F4).

Every comparison block states its scope: a structural configuration comparison only, **not**
a full device validation. Runtime state, hardware-specific, credential and approved-excluded
values are not compared.

**Effect on source-stage detection.**
- Detection needs a unique exact match on compared properties.
- Stages that differed only in excluded properties would be ambiguous and refused. S0–S5
  differ from their neighbours in compared properties.
- The marker is a cross-check only.
- Runtime facts are a separate block and never decide the stage.

**`plan`.**
- Requirements: an approved S0, a valid binding, a stable observation, a clean state and a
  detected source stage.
- `--stage` must be the adjacent next stage.
- The output is the I1 operation format marked "NOT EXECUTED; not deployment authorization",
  with unverified gates (and UNRESOLVED markers while an owner decision is open).

## 19. S0 baseline approval and binding (I2-R8)

- `stages.APPROVED_S0` is empty. Approval is a reviewed Git change by the owner (I2.9) that
  fills it with the structural specification from `baseline propose`.
- The proposal carries values where the presentation allowlist prints them unchanged.
- An option or list becomes a name-only `other` entry (NOT_COMPARED) only if it is an
  explicitly approved exclusion (final review F4). The exclusions are:
  - `compare.APPROVED_EXCLUSIONS`: per section type, exactly the name-only entries of the
    reviewed reference S0 shape (pinned by a test). Since I2.8 P4 these are only the NTP
    server list (O3) and the default SSID, plus the hardware/device-specific names below;
    all other S0 values (dnsmasq, odhcpd, DHCP pool and RA, hostname and time zone, LED
    sections, radio channel and width, every firewall option) are compared;
  - hardware- or device-specific options (`path`, `macaddr`, `ula_prefix`, `cell_density`,
    `dhcp_default_duid`): their values stay on the device and are never printed, compared
    or committed. `dhcp_default_duid` is the device-generated DHCP unique identifier in
    `network.globals` (P4);
  - credential options.
- Any other comparison-relevant value the allowlists cannot print makes the proposal
  refuse ("not proposable until reviewed"). The diagnostic names the section and option
  with approved identifiers only, never the value. Such a value is reviewed by the owner,
  and the allowlists or exclusions are extended in a reviewed change before a proposal is
  possible.
- Unexpected section types, section names or option names also make the observation not
  proposable, with a fixed, value-free diagnostic.
- The local binding `baselines/S0.binding.json` (0600, in the state directory) holds the
  approved baseline digest, the SHA-256 of the trusted host-key blob (local only, never
  printed, never in Git), identity facts and the creation time.
- Only `baseline bind --confirm` (with the typed phrase) creates it, exclusively, and only for an
  eligible observation that matches the approved baseline exactly.
- Missing binding:
  - `preflight`, `observe` and `baseline propose` report it;
  - `validate`, `plan` and (once an approved baseline exists) `backup create` refuse.
- A mismatch (digest, host key or identity facts) refuses with exit 6.
- The binding is structural. It excludes hardware-specific options, credential values,
  runtime state, hardware addresses and unmanaged packages, which are listed by name only.

## 20. Configuration backups (I2-R9, I2-C7)

**Preconditions.** The binding check passes when an approved baseline exists. The
observation is stable and clean: no pending changes, no `/etc/ap-txn`, no residue.

**Procedure.**
1. A fixed script creates `/tmp/home-infra-cfg.tar.gz` with `sysupgrade -b` under a
   cooperative lock, refusing any residue. It reports the `sysupgrade -l` listing, the size
   and the SHA-256. The listing is checked against the required entries (I2.8 P5):
   - `/etc/config/{network,dhcp,dropbear,system,wireless,firewall}`;
   - at least one `/etc/dropbear/dropbear_*_host_key`;
   - `/etc/dropbear/authorized_keys` when the observation saw it;
   - `/etc/sysupgrade.conf`, subject to the S0 exception below;
   - with a stage marker present (S1+): `/etc/sysupgrade.conf` always, plus every
     `site_profile.sysupgrade.include` path (for example `/etc/sysctl.d/99-l2-ap.conf`).

   Listed paths are never printed. If a required entry is missing, the set stays complete,
   but the result reports `MISSING: ...` and exits 10.
2. The archive is streamed only if it is a regular, root-owned, non-symlink file. The
   received size and SHA-256 must equal the device's values; otherwise nothing is written
   locally and the remote file stays.
3. The set is written to `~/Downloads/<device>/config-backups/` (0700), with the stem
   `<device>-config-<label>-<UTC timestamp>`: the archive, its
   `.sha256`, the package list, its `.sha256`, and `<stem>.complete.json` last. Each file is
   written exclusively as `.partial`, fsynced and then linked to its final name; nothing is
   overwritten.
4. Only after that, a fixed script removes the remote file. It removes it only if the file's
   type, owner, size and SHA-256 still match.

**`/etc/sysupgrade.conf` S0 exception (I2.8 P5).** `sysupgrade -l` lists the file only when
it has active entries. On the factory S0 it holds only comments, so it is neither listed nor
archived. Its omission is accepted only if ALL of these hold:
- no stage marker;
- an exact structural match on compared properties with the documented expected S0
  (layer 1, `compare_expected`) and with the reference S0 shape (layer 2). No approved
  baseline is needed, and the absence of a marker alone is never sufficient;
- the observed content is `comments-only` under sysupgrade's rule (blank lines and lines
  with `#` in column 0). The file was read successfully by the observation; an absent or
  unreadable file fails the observation and is never treated as empty;
- a read-only re-read (`sysupgrade_conf`) right after the archive was created has the
  identical SHA-256 (memory only, never printed or stored).

Otherwise the file stays required and the backup fails closed (exit 10). This covers active
entries, `ambiguous` content (leading whitespace before content), an unknown class, a changed
or failed re-read, no model, a stage marker, or any expected-S0 deviation. The result names
the reason with a fixed text. The device file is never modified.

**Local archive validation (I2.8 P5).** The received bytes are validated in memory with the
standard library only (`zlib`, `tarfile`). Nothing is extracted, nothing is written except
the set itself, and no member name or content is printed or recorded.
- Gzip: full decompression to the end of the stream (CRC32 and ISIZE verified), capped at
  64 MiB decompressed. Trailing data or a second gzip member is refused.
- Tar:
  - headers only, at most 4096 members;
  - member data must lie inside the stream;
  - the archive must end with the end-of-archive marker: at least two 512-byte zero blocks,
    and only zero bytes after the last member's data. An archive cut right after its final
    member is refused, even inside a valid gzip stream.
- Names:
  - a leading `./` is removed;
  - absolute paths, `..`, `.` or empty components, backslashes, and control or non-ASCII
    characters are unsafe;
  - only regular files, directories and symbolic links are allowed;
  - any duplicate normalized name is ambiguous.
- Membership: every listed and every required path must be a regular-file member.
  Additional members (for example `etc/uci-defaults/10_disable_services`) are allowed and
  counted only.
- A failed validation keeps the written set (exit 10). Remote cleanup is unchanged.

**Reported states (kept separate).**
- transfer integrity: PASS;
- archive readability: PASS or FAILED (fixed category);
- listing coverage: required entries all listed, or `MISSING: ...`;
- archive membership: PASS (with the count of additional members), FAILED, or NOT VERIFIED
  when the archive is unreadable;
- `/etc/sysupgrade.conf`: listed, S0 exception applied, or exception not applicable (reason);
- restore: NOT TESTED (never claimed).

New records are `"version": 2` and carry these keys separately. Version-1 records (including
the first live set) are read but never rewritten.

**Status vocabulary.** incomplete / complete / complete with failed or indeterminate remote
cleanup. A complete verified local set stays complete when cleanup fails:
- exit 9 when cleanup failed or the file was absent;
- exit 10 on a mismatch;
- exit 11 when the cleanup outcome is indeterminate.

**Remote residue.**
- `backup discard-remote-temp` first reads the archive identity read-only
  (`backup_stat`). It reports:
  - ABSENT: exit 0;
  - UNSAFE (not a regular, root-owned file): exit 10; it is never removed;
  - unreadable: exit 9.
- Otherwise, after the typed phrase, the same verified removal script runs as in step 4.
- An unexpected replacement is never deleted.

`backup status` lists sets read-only and verifies complete sets locally. It checks the
integrity and re-verifies archive readability. Membership is not re-verified, because the
listing is not stored. Sibling files such as stock firmware backups are never opened.

## 21. Packages, APK v3 verification and I2 limitations

**Local manifest (I2-R10).**
- `package manifest` records name, size and SHA-256 of every `*.apk` plus the approved
  release and target. It is created exclusively at mode 0600 and never overwritten.
- `package verify` is read-only and needs that manifest. It never creates one. It checks:
  - every entry against the files;
  - no extra, symlinked or non-regular files;
  - release and target.
- PASS means **local integrity only, not authenticity**. The manifest is unsigned (I0
  limitation).

**APK v3 verification layers.**

| Layer | Status |
|---|---|
| Signed repository index (`packages.adb`), verified by `apk` against `/etc/apk/keys` | done by `apk` on the device; procedure not yet reviewed |
| Package payload integrity via index hashes | done by `apk` when installing from a repository; local-file behavior to be established |
| Package signature handling of local files | **to be established**; `--simulate` is not assumed to verify payloads |
| Local manifest integrity | implemented (`package verify`) |
| Compatibility (release, target, architecture) | manifest release/target check only |
| Dependency simulation | not implemented; device-side, reviewed procedure |

Package verification is incomplete until a reviewed device-side procedure is authorized (I2.8,
otherwise before I4). `--allow-untrusted` is forbidden. Payload authenticity is not claimed.

**Installed package records.** `apk --no-network list --installed` (offline, read-only)
prints one record per line: `<name>-<version> <arch> {<origin>} (<license>) [installed]`.
- Every non-empty line must be a complete record; a malformed record refuses the observation
  (exit 9). Records are never skipped.
- `<name>-<version>` is split as apk-tools splits it (`apk_pkg_parse_name`): from the end,
  the version starts after the last `-` followed by a digit, passing at most one other `-`
  (the `-rN` revision).
- The name must match `[a-z0-9][a-z0-9._+-]*`. The version must match the APK version
  grammar `digits{.digits}[letter]{_suffix[digits]}[~hexhash][-rN]`, suffixes `alpha`,
  `beta`, `pre`, `rc`, `cvs`, `svn`, `git`, `hg`, `p`. The revision is optional.
- Bounds: at most 4096 records and 1024 characters per line; duplicate names refuse. The
  result is sorted. Diagnostics are fixed strings without values.

**Practical finding P3 (I2.8, 2026-12-07; base commit 7e51b80; owner-reported).**
- Device: OpenWrt 25.12.6, apk-tools 3.0.5, aarch64. P1 and P2 were verified on the device;
  `verify-key` and `preflight` returned exit 0.
- The first live `observe` returned exit 9, `remote/protocol: packages: unexpected line`.
  The parser required every version to end in `-rN`. Real records include versions without
  a revision, for example `attendedsysupgrade-common-10`, `base-files-1718~981c978eff`, and
  names with hyphens and digits, such as `ath11k-firmware-ipq8074-2024.10.14~15f05012-r1`.
- Format review:
  - apk-tools 3 also offers `apk query` with selectable fields and output formats, and the
    installed database `/lib/apk/db/installed` has separate `P:` (name) and `V:` (version)
    fields. Either would avoid splitting `<name>-<version>`.
  - Neither format is verified on apk-tools 3.0.5 on this device. Switching would change a
    reviewed remote command and need device verification.
  - Minimal correction chosen: keep the existing command and parse it with apk's own split
    rule plus a strict version grammar. The remaining ambiguity (a name ending in
    `-<digit>…` that is also a valid version) is resolved the same way apk itself resolves
    it.
  - A machine-readable format is a candidate for later review, not adopted.
- Regression tests use the five owner-reported records verbatim, with exact expected
  name/version pairs.
- Status: fixed (770152b) and practically verified by the owner: the next live `observe`
  returned exit 0 (STABLE; 183 installed packages parsed).

**Practical finding P4 (I2.8, 2026-12-07; base commit 770152b; owner-reported).**
- Live results: `verify-key` and `preflight` exit 0; `observe` exit 0, STABLE, 14.4 s.
  Platform `xiaomi,ax3600`, OpenWrt 25.12.6 r33311-981c978eff, `qualcommax/ipq807x`;
  apk-tools 3.0.5, 183 installed packages, `ip-bridge` absent. Pending UCI changes 0;
  `/etc/ap-txn`, stage marker, enrollment and backup residue absent; `authorized_keys` one
  entry. `baseline propose` correctly refused (exit 3, unexpected option names);
  `APPROVED_S0` remains empty.
- Port mapping: the cable was on logical `lan1`; the owner moved it to `lan2` (the recovery
  port). Verified afterwards: carriers `lan1=0`, `lan2=1`, `lan3=0`, `wan=0`. The target
  topology is unchanged.
- The real S0 configuration (owner-executed read-only UCI exports, identifiers withheld)
  differs from the documented-default model:
  - `network`: `list ipaddr` with CIDR on `loopback` and `lan` (no `netmask`);
    `globals` holds `dhcp_default_duid` and `ula_prefix`;
  - `dhcp`: complete dnsmasq, odhcpd, DHCP pool and RA options;
  - `dropbear`: one section, already **named** `main`, with `enable '1'`;
  - `system`: `ttylogin`, `log_size`, `urandom_seed`, time zone `GMT0`, four pool NTP servers
    and five LED sections;
  - `wireless`: radios without `disabled` (radio0 5g VHT80), default `wifi-iface` sections
    `disabled '1'`;
  - `firewall`: `syn_flood`, wan zone `forward DROP`, nine default rules including ICMPv6,
    MLD, IPsec ESP and ISAKMP.
- Runtime facts: no wireless interfaces (radios up, `disabled=no`, interfaces 0); LAN
  `192.168.1.1/24`; no default routes; dnsmasq, odhcpd, dropbear, sysntpd and uhttpd enabled
  and running; firewall enabled with `inet fw4` (28 chains, 47 rules; a zero procd
  running-instance count does not by itself show a firewall failure); TCP listeners 22, 53,
  80, 443 (IPv4 and IPv6); forwarding sysctls all 1; desired `sysupgrade.conf` entries absent;
  device clock stale (no upstream). APK: 8 feeds, 1 official-shaped.
- Corrections (offline, tested):
  - reference S0 shape `stages.reference_s0_baseline()` and fixture
    `s0_reference_uci_export.txt` (reconstructed; synthetic replacements for withheld
    identifiers; not approved);
  - exact value allowlists for the new options (no new exclusions except
    `dhcp_default_duid`, a device-specific identifier);
  - `dropbear.main` is used in place (`Origin.EXISTING`), never renamed;
    P-DROPBEAR-UNIQUE requires exactly that one section; V-CLAIM-RENAME replaced by
    V-DROPBEAR-SINGLE; all authentication gates unchanged;
  - `network.lan` list semantics as described in §5;
  - LED sections and unrelated system options are compared unchanged in every stage and
    never owned;
  - S2 asserts `vaps_off` (P-VAPS-OFF) instead of disabled radios; radios are disabled in
    S3 before production VAPs are created, which become active only in S5; `band` owned;
    P-RADIO-MAPPING added;
  - firewall: every stock zone, forwarding and rule (including masquerading and the wan
    rules) is removed by the S2 default deletion and its absence is compared in S2–S5;
  - a pre-existing fail-open in `compare_stage` was fixed: an extra section of a package whose
    S0 entries are all owned (for example a second Dropbear instance from S1 or an extra
    firewall section from S2) was dropped as `X-PACKAGE`; it is now `X-UNEXPECTED`.
- APK feed classification (`observed.FEED_RE`) is reviewed but **not changed**. The pattern
  does not allow `-` or `.` in the path segment before the last directory, so architecture
  feeds such as `.../packages/aarch64_cortex-a53/<feed>/packages.adb` and versioned kmod feeds
  cannot be classified as official-shaped. The exact feed URLs were not reported, so the
  format is not guessed. Needed evidence: the owner-reported list of the 8 feed URLs
  (public; sanitized if needed). "Official-shaped" never implies authenticity, and no
  repository compromise is inferred.
- Status: `APPROVED_S0` stays empty; I2.9 approval and binding remain separate owner actions.
- Live verification of the P4 corrections (owner-reported, 2026-12-07):
  - `observe`: exit 0, STABLE; the expected S0 structural comparison is a MATCH; active VAPs
    0; carriers `lan1=0`, `lan2=1`, `lan3=0`, `wan=0`;
  - `baseline propose`: exit 0, 37 sections in six UCI packages, proposed digest
    `c3c42a9fc83e425bf01b5dbe1ad6638d86ffdaf9f14b965044d0a5adabdd7316`. It is a proposal
    only: it is not approved and not bound, and `APPROVED_S0` stays empty.

**Practical finding P5 (I2.8, 2026-12-07; base: P4 working tree; owner-reported).**
- First live backup, set `xiaomi_01-config-s0-initial-20261207T110905Z`:
  - status COMPLETE, archive 9480 bytes;
  - transfer integrity PASS;
  - remote temporary archive removed;
  - exit 10, solely because `/etc/sysupgrade.conf` was absent from `sysupgrade -l`.
- Device facts: `/etc/sysupgrade.conf` exists (mode 0644, 128 bytes) and contains comments
  only, so the live observation reports zero entries. `sysupgrade -l` omits such a file by
  design. The tool did not modify it.
- Manual owner verification of that set:
  - local `tar -tzf` succeeded;
  - all 37 listed paths are present, plus one extra entry
    (`etc/uci-defaults/10_disable_services`);
  - all six managed UCI packages, `authorized_keys` and the SSH host keys are present;
  - the directory is 0700 and the five files are 0600.

  Restore: NOT TESTED.
- Corrections (offline, tested):
  - the conditional `/etc/sysupgrade.conf` requirement with the fail-closed S0 exception;
  - local archive validation, including end-of-archive termination;
  - separate readability, listing-coverage and membership states;
  - version-2 records (§20).

  The historical set and its version-1 record are not modified; the tool never rewrites a
  record.
- Status: `APPROVED_S0` stays empty; I2.8 stays open.

**I2.8 and I2.9 completed (2026-12-07; owner-reported).**
- P1–P5 verified live.
- Backup with the P5 corrections: exit 0. Restore NOT TESTED.
- Approved S0 baseline (37 sections, digest
  `c3c42a9fc83e425bf01b5dbe1ad6638d86ffdaf9f14b965044d0a5adabdd7316`) committed in `d6f19f2`.
- `baseline bind`: exit 0 (local binding created).
- `validate --stage S0`: MATCH, exit 0.

**Deployment findings (2026-12-07; owner-reported; `sites/wroclaw_01/docs/xiaomi-openwrt-migration.md` §28.5).**
- **Offline APK installation.** `ip-bridge 6.18.0-r2` was installed from an offline local
  repository without `--allow-untrusted`. The individual `.apk` reported `UNTRUSTED
  signature` when verified directly; the separately downloaded official index
  `packages.adb` verified against the device's existing trusted key, and installation through
  that index succeeded:
  `apk --no-network verify /tmp/packages.adb`, then `apk --no-network --repositories-file
  /dev/null --repository file:///tmp/packages.adb add --simulate ip-bridge=6.18.0-r2` and the
  same command without `--simulate`. A package without a trusted signature of its own is not
  thereby corrupt: in APK v3 the signed index is the trust anchor and carries the package
  hashes. This answers the "local-file behavior" rows of the verification table above for this
  procedure; the procedure is not implemented in the tool.
- **Device tooling.** The installed `apk` rejected `--network=false` (use `--no-network`);
  BusyBox `ip` has no `-br`; `stty` is absent; `setsid` is available and a detached process
  survived the SSH disconnection.
- **Dropbear binding conflict and model correction.** The S2/S3 model set
  `dropbear.main.DirectInterface='management'` and `dropbear.recovery.Interface='lan'`. After
  a reboot the device logged `Failed listening on '22': Error listening: Address in use`;
  Management SSH was refused although IP connectivity and trunk forwarding worked. The owner
  changed the recovery instance to `DirectInterface='lan'`; both instances then listened on
  port 22, each bound to its own interface. **Correction (2026-12-07):** the `recovery_ssh`
  overlay now sets `DirectInterface='lan'` and requires `Interface` absent; regression test
  `test_dropbear_instances_bind_with_direct_interface`; only `render_S2.txt` changed
  (`desired_sha256` unchanged, it is computed from the TOML model). The deployed S2/S3 were
  validated against the previous model; this correction was not used in that deployment.
- **Manual rollback.** S2 was applied under a temporary shell rollback (local snapshots,
  detached `setsid` process, 300 s timeout, `flock`, manual confirmation) and cancelled after
  success. Its actual restoration was not tested. No persistent transaction engine exists.
- **Management endpoint (known limitation).** `backup create` over the management endpoint is
  refused with exit 3 (`device connections through the management endpoint are not authorized
  in I2`, §14). The final backup was taken directly with `sysupgrade -b -` over authenticated
  SSH. The authorization model is intentionally not extended (AD-38); management-endpoint
  support is a deferred item, only if needed.
- **S5.** The S5 stage marker is present on the device; a final S5 structural validation
  through the CLI was not performed (it would need the management endpoint).

**I2 limitations.**
- I2.8 and I2.9 are completed (owner-reported, findings P1–P5 verified live). No restore has
  been tested.
- Probe output formats are modeled on documented OpenWrt 25.12 behavior and synthetic data,
  corrected where real output differed (P3, P4). Further real observations may need parser
  adjustments; parse failures refuse rather than guess.
- The device-side BusyBox behavior of the enrollment and backup scripts is not yet verified
  (§17).
- OpenSSH reads `known_hosts` itself. Revalidation before and after each connection is not
  proof that the identical key was used during the connection.
- Observation is not atomic (§18).
- I3 (transactions, watchdog, rollback, marker writing) is not implemented and is superseded
  (AD-38). No command changes UCI configuration.
