# OpenWrt AP provisioning tool (`scripts/openwrt_ap`)

Status (2026-12-06): **milestone I1 completed and reviewed: offline foundation only.** It was
corrected after the I1 full code review (I1-R1 to I1-R11) and approved in the I1 final review.
AD-34 to AD-37 (`sites/wroclaw_01/docs/architecture.md` §4) are approved as architectural
decisions; their implementation and runtime verification statuses are recorded there.

I1 test evidence:

| Source | Result |
|---|---|
| Repository test suite, run locally by Claude Code (`python3 -m unittest discover -s tests`, Python 3.12) | 217/217 passed (60 sanitizer + 157 tool tests) |
| Owner's independent review: the 22 new files reconstructed in a separate Python 3.13 environment | 157/157 tool tests passed |

**No live device validation has occurred.** O3 (NTP server selection) remains unresolved. The tool has **no
device capability**: it does not connect to devices, does not open SSH, does not read device
configuration and installs nothing. Apart from Python bytecode caches (§4), it writes no files.
M8d, M8e and M8 remain open.

## 1. Scope

The tool turns a reviewed TOML desired state into staged OpenWrt configuration for a Xiaomi
AX3600 used as a Layer 2 access point (AD-28 to AD-31).

| Category | Statement |
|---|---|
| Approved design (AD-34) | Manual, owner-run, one device at a time; Python standard library only; no unattended, CI or GitOps deployment; credentials entered interactively and never stored in Git, persistent controller state, logs or review artifacts (they necessarily exist in the device's protected wireless configuration and in sensitive backups under AD-31) |
| Implemented (I1) | Strict configuration model; site-architecture validation; S0–S5 stage model with lifecycle overlays and mandatory gates; deterministic offline previews; `check` and `render` CLI; unit tests |
| Not implemented | SSH transport, trust enrollment, probes, observed baselines, backups, `ip-bridge` preparation (I2); transactions, watchdog, rollback, marker writing (I3); any device change (I4–I6) |
| Pending validation | Every runtime effect listed in §10; nothing in this document is validated on a device |

## 2. Files

| Path | Content |
|---|---|
| `scripts/openwrt_ap/model.py` | TOML loading, generic schema validation, site-architecture validation (`APPROVED_SITES`), deeply immutable model, `desired_sha256`, credential policy checks |
| `scripts/openwrt_ap/stages.py` | Stages, overlays, stage targets (present, absent, marker), gates, S0 expectations |
| `scripts/openwrt_ap/uci.py` | UCI name/value validation, quoting, narrow `uci export` parser (fixtures only in I1) |
| `scripts/openwrt_ap/render.py` | Operation model, phase deltas, ownership, preview formatting |
| `scripts/openwrt_ap/output.py` | The only stdout/stderr writer; redaction registry; control-character escaping |
| `scripts/openwrt_ap/__main__.py` | CLI, sanitized argument errors, exit codes |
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
   - **the O3 decision state** (I1-R8): the approved architecture records O3 as unresolved
     with no server list, so a TOML edit alone cannot resolve O3. After the owner decides O3,
     the reviewed architecture and the TOML are updated together.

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

While O3 is unresolved, `check` and every `render` (S0–S5, phase delta and `--target`) exit
**7**, including stages whose phase delta has no NTP operation (I1-C2).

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
| `recovery_ssh` | second Dropbear instance `dropbear.recovery` on `lan`, key-only | S2–S3 |
| `radios_off` | all radios disabled | S2 (asserted, not written: P-RADIOS-OFF), S3–S4 (written) |

| Stage | Phase | Content of the phase delta |
|---|---|---|
| S0 | — | expected factory baseline; not a target; no operations |
| S1 | base | hostname and time zone; `system.ntp` client on and server off, with no server list (O3); Dropbear claimed as `dropbear.main` with password login off; sysctl file, sysupgrade list, marker package file; service states. The factory LAN is untouched |
| S2 | network | `br-trunk` (`wan`, `lan1`; `vlan_filtering`, `bridge_empty`); `bridge-vlan` 10/20/30/40/99 tagged on `wan` and `lan1`; VLAN interfaces with management `10.69.99.3/24`; `lan3` disabled; `wan`, `wan6` and `dhcp.wan` deleted; `br-lan` claimed as `br_lan` with `lan2` only; firewall defaults, default zones, forwardings and rules replaced by the management zone and rules plus the recovery overlay; `dropbear.main` bound to management (`DirectInterface`, `Interface` required absent); `dropbear.recovery` |
| S3 | wireless | default `wifi-iface` sections deleted; channel, width and country per radio, radios disabled; the six `ap_*` VAPs with credential references |
| S4 | finalize | recovery LAN, `br_lan`, `dhcp.lan`, recovery zone, rule and listener deleted and **required absent** from now on; `lan2` disabled |
| S5 | radios | `disabled` removed from the three radios (required absent). No credential operation, no recovery operation (R16, I1-R2) |

**Target semantics (I1-R2).** A stage target lists:
- the owned sections and options that must be present;
- the named sections that must be absent (`absent`, e.g. all recovery sections in S4 and S5);
- the options that must be absent (`Section.absent_options`): `dropbear.main.Interface` from
  S2, `disabled` on the radios in S5, and `isolate`/`bridge_isolate` on non-Guest VAPs.

Everything else is **unmanaged**, for example the NTP server list while O3 is unresolved. The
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

**O3 (NTP server selection) is unresolved.**
- The `hex` baseline uses `0.pl.pool.ntp.org` and `1.pl.pool.ntp.org` as an NTP client only.
- The `xiaomi_02` server list is not recorded.
- Until the owner decides:
  - `servers_decision = "unresolved"` in both the TOML and `APPROVED_SITES`;
  - no NTP server operation is rendered, and the server list is unmanaged;
  - every output carries `UNRESOLVED O3` and `NOT DEPLOYABLE`;
  - every successful command exits 7.
- An approved server list renders a `REPLACE_LIST`. This is tested only with a synthetic
  test architecture, and no NTP server is selected in I1.

## 10. Baselines, prerequisites and runtime verification (I1-C6, I1-R1, I1-R3, I1-R4)

**Baselines** carry a provenance:

| Provenance | Meaning | I1 |
|---|---|---|
| `EXPECTED_DOCUMENTED` | `stages.EXPECTED_S0`: partial expected-property assertions from documented OpenWrt 25.12 defaults | printed by `render --stage S0` |
| `SYNTHETIC_TEST` | `tests/fixtures/openwrt_ap/synthetic_s0_uci_export.txt`, hand-written | compared in tests |
| `OBSERVED` | a real device export (I2, owner review required) | **refused** |

`check_expected_s0` reports two separate results:

1. **Expected-property match** (layer 1, partial): the `EXPECTED_S0` assertions. For example,
   firewall rule names must come from the documented default list.
2. **Exact synthetic match** (layer 2): an exact comparison with
   `stages.synthetic_s0_baseline()`, a clearly labelled synthetic and abridged baseline. It
   reports:
   - missing sections and rules;
   - unexpected sections (including additional `system` sections) and unexpected packages;
   - duplicates;
   - missing or different security-relevant options (firewall policies and rule
     source/protocol/target, zone networks, masquerading, Dropbear authentication and port,
     DHCP `ignore`, NTP server mode, radio `disabled` and band, default interface encryption);
   - any option that the baseline does not list.

Neither result is an **approved baseline match**. That requires the owner-approved observation
of the real device in I2 (P-S0-BASELINE), and the first observation is never adopted as trusted
automatically. `S0Result.authorizes_mutation` is always false.

Deviations name sections and option names, never values, and are never normalized away. The
properties that remain unknown until I2 are listed in `stages.UNKNOWN_UNTIL_I2` and printed by
`render --stage S0`:
- the complete default firewall rule set;
- default channel and width;
- the NTP server list;
- dnsmasq, odhcpd and DHCP pool options;
- default hostname and time zone;
- further Dropbear options;
- hardware-specific options;
- extra package sections.

**PREREQUISITE gates are mandatory.** They are recorded in the offline model, and enforcement
against the actual device state belongs to I2/I3.

| Stage | Prerequisites |
|---|---|
| S1 | approved real S0 baseline; exactly one anonymous `dropbear` and `system` section; `system.ntp` present; key-only login verified before password login is disabled (R5) |
| S2 | exactly one `br-lan` device; firewall defaults exactly as approved; `wan`/`wan6`/`dhcp.wan` observed; radios observed disabled; `ip-bridge` prepared offline from a trusted source with verified integrity in I2, and installed on the isolated device only in an authorized I4 operation (P-IP-BRIDGE-READY) |
| S3 | default `wifi-iface` names observed |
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
- renaming of claimed anonymous sections (Dropbear, `br-lan`);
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
| I2 | SSH transport, trust enrollment from the owner-accepted `known_hosts`, read-only probes, observed and owner-approved S0, configuration backup, offline `ip-bridge` preparation | R15 (strictly read-only commands); R18.1, R18.5, R18.9 |
| I3 | transactions, snapshots (`/etc/ap-txn/`), 300 s watchdog, rollback, marker confirmation | **R13** (serialized mutations) and **R14** (crash-safe cleanup) before I3; R15; R18.2, R18.6–R18.8 |
| I4 | isolated rollback acceptance tests, then S1–S3 while isolated; `ip-bridge` installation (authorized) and V-BRIDGE-VLAN; practical Failsafe test (AD-37, R17) | R17 and V-BRIDGE-VLAN before cutover |
| I5 | AD-16 cutover (M8e), S4, S5; VLAN verification repeated | S4/S5 prerequisites; runtime VERIFY gates (§10) |
| I6 | acceptance tests, backups, documentation | — |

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
