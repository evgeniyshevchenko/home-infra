"""Every remote command the tool can send, as fixed strings in one reviewable module (I2).

- No command string is ever built from remote output, user input or credentials. Data a
  script needs (the enrollment public key line, the expected backup digest and size) is
  passed on stdin and validated by the script.
- Scripts are POSIX ``sh`` (BusyBox ash on OpenWrt), run under ``set -f`` (no globbing),
  and print only fixed tokens or strictly shaped fields.
- ``enroll_script`` and ``backup scripts`` take path parameters only so that the tests can
  run them against a temporary directory with ``/bin/sh``. The production constants below
  are the defaults, and a test asserts that they are identical.
"""

from __future__ import annotations

from types import MappingProxyType

DROPBEAR_DIR = "/etc/dropbear"
ENROLL_LOCK = "/tmp/home-infra-enroll.lock"
BACKUP_ARCHIVE = "/tmp/home-infra-cfg.tar.gz"
BACKUP_LOCK = "/tmp/home-infra-backup.lock"

_KEY_TYPES = ("ssh-ed25519", "ssh-rsa", "ecdsa-sha2-nistp256", "ecdsa-sha2-nistp384",
              "ecdsa-sha2-nistp521", "sk-ssh-ed25519@openssh.com",
              "sk-ecdsa-sha2-nistp256@openssh.com")


def enroll_script(dropbear_dir: str = DROPBEAR_DIR, lock: str = ENROLL_LOCK, owner_uid: int = 0) -> str:
    """Administrative public-key enrollment (I2-R5, I2-C3).

    Reads one line ``ssh-ed25519 <blob> home-infra-<site>`` from stdin. Steps:
    1. Cooperative lock: ``mkdir`` of the lock directory, which records the script PID. It
       protects only against other cooperating enrollments, not arbitrary writers. The lock
       is removed on exit only if it holds our PID.
    2. Refuses a symlinked or foreign-owned directory or file, a non-regular file, a file
       writable by group or other (checked on every path, including ALREADY_PRESENT),
       existing residue (never removed), CR characters, and lines that are neither a blank,
       a comment nor ``<known type> <base64> [comment]``. Lines with options, which may
       restrict access, are refused as UNSUPPORTED rather than guessed.
    3. ALREADY_PRESENT if the blob exists on an option-free line.
    4. Whether the original existed is recorded once (``EXISTED``) before it is validated;
       every later step uses that record, never a fresh existence test. Otherwise it
       creates the temp file exclusively (noclobber), copies the original (checking every
       step), adds a newline if the original lacks one, appends the key line and sets
       ``chmod 600``.
    4a. Immediately before replacement the recorded state is re-checked (final review F5):
       - original existed: it must still be a regular file, not a symlink, with the same
         size and an identical copied prefix (``cmp``);
       - original absent: it must still be absent (no file, no symlink).
       A disappearance or an unexpected appearance refuses with ``ENROLL_FAILED`` before
       the commit point (our temp file is removed; whatever is at the path is untouched).
       This narrows but cannot close the window to ``mv``: the lock serializes only
       cooperating enrollments, not arbitrary external writers (documented limitation).
    5. Commit point: ``ENROLL_COMMITTING`` is printed, then ``mv`` replaces the file
       atomically in the same directory. ``ENROLL_ADDED`` is printed only after ``mv`` and
       ``sync`` succeed; if ``sync`` fails, ``ENROLL_COMMITTED_SYNC_FAILED`` is printed.
       Before the commit point every failure removes our own temp file, leaves the original
       untouched and prints ``ENROLL_FAILED``. After it, a lost response is uncertain
       (INDETERMINATE).
    Password authentication is not changed.
    """
    types = "|".join(f"{t}\\ *" for t in _KEY_TYPES)
    return f"""set -f; umask 077
D='{dropbear_dir}'; F="$D/authorized_keys"; T="$F.home-infra.tmp"; L='{lock}'; U='{owner_uid}'
MADE=0; COMMITTED=0; CR=$(printf '\\r')
owner_ok() {{ set -- $(ls -ldn "$1") && [ "$3" = "$U" ]; }}
perm_ok() {{ set -- $(ls -ldn "$1") && case "$1" in ?????w*|????????w*) return 1;; esac; }}
cleanup() {{ if [ "$MADE" = 1 ] && [ "$COMMITTED" = 0 ]; then rm -f "$T"; fi
  if [ "$(cat "$L/pid" 2>/dev/null)" = "$$" ]; then rm -f "$L/pid"; rmdir "$L"; fi; }}
fail() {{ echo "$1"; exit 0; }}
mkdir "$L" 2>/dev/null || fail ENROLL_BUSY
trap cleanup EXIT; trap 'exit 1' INT TERM HUP
echo "$$" > "$L/pid" || fail ENROLL_FAILED
IFS= read -r K || fail ENROLL_FAILED
case "$K" in *"$CR"*) fail ENROLL_FAILED;; "ssh-ed25519 "*" home-infra-"*) ;; *) fail ENROLL_FAILED;; esac
set -- $K; [ "$#" = 3 ] || fail ENROLL_FAILED; B="$2"
case "$B" in ""|*[!A-Za-z0-9+/=]*) fail ENROLL_FAILED;; esac
if [ -L "$D" ] || [ ! -d "$D" ] || ! owner_ok "$D" || ! perm_ok "$D"; then fail ENROLL_UNSAFE; fi
if [ -e "$T" ] || [ -L "$T" ]; then fail ENROLL_RESIDUE; fi
if [ -L "$F" ]; then fail ENROLL_UNSAFE; fi
PRESENT=0; EXISTED=0
if [ -e "$F" ]; then
  EXISTED=1
  if [ ! -f "$F" ] || ! owner_ok "$F" || ! perm_ok "$F"; then fail ENROLL_UNSAFE; fi
  [ -r "$F" ] || fail ENROLL_FAILED
  while IFS= read -r line || [ -n "$line" ]; do
    case "$line" in *"$CR"*) fail ENROLL_UNSUPPORTED;; ""|"#"*) continue;; {types}) ;; *) fail ENROLL_UNSUPPORTED;; esac
    set -- $line
    case "$2" in ""|*[!A-Za-z0-9+/=]*) fail ENROLL_UNSUPPORTED;; esac
    if [ "$2" = "$B" ]; then PRESENT=1; fi
  done < "$F" || fail ENROLL_FAILED
fi
if [ "$PRESENT" = 1 ]; then fail ENROLL_PRESENT; fi
set -C; : > "$T" 2>/dev/null || fail ENROLL_FAILED; set +C; MADE=1
N=0
if [ "$EXISTED" = 1 ]; then
  if [ -L "$F" ] || [ ! -f "$F" ]; then fail ENROLL_FAILED; fi
  N=$(wc -c < "$F" | tr -d ' ') || fail ENROLL_FAILED
  case "$N" in ""|*[!0-9]*) fail ENROLL_FAILED;; esac
  cat "$F" >> "$T" || fail ENROLL_FAILED
  if [ "$N" -gt 0 ] && [ -n "$(tail -c 1 "$F")" ]; then printf '\\n' >> "$T" || fail ENROLL_FAILED; fi
fi
printf '%s\\n' "$K" >> "$T" || fail ENROLL_FAILED
chmod 600 "$T" || fail ENROLL_FAILED
if [ "$EXISTED" = 1 ]; then
  if [ -L "$F" ]; then fail ENROLL_UNSAFE; fi
  [ -f "$F" ] || fail ENROLL_FAILED
  [ "$(wc -c < "$F" | tr -d ' ')" = "$N" ] || fail ENROLL_FAILED
  head -c "$N" "$T" | cmp -s - "$F" || fail ENROLL_FAILED
else
  if [ -e "$F" ] || [ -L "$F" ]; then fail ENROLL_FAILED; fi
fi
echo ENROLL_COMMITTING
mv -f "$T" "$F" || fail ENROLL_FAILED
COMMITTED=1
if sync; then echo ENROLL_ADDED; else echo ENROLL_COMMITTED_SYNC_FAILED; fi
"""


def backup_create_script(archive: str = BACKUP_ARCHIVE, lock: str = BACKUP_LOCK,
                         owner_uid: int = 0) -> str:
    """Create the sysupgrade configuration archive in tmpfs and report its identity.

    Refuses any existing archive or lock (residue is never removed implicitly). Prints:
    - ``LIST <path>`` lines from ``sysupgrade -l``, the files sysupgrade would include
      (archive membership is not verified);
    - ``SIZE``, ``SHA256`` and ``BACKUP_CREATED`` on success.
    """
    return f"""set -f; umask 077
A='{archive}'; L='{lock}'; U='{owner_uid}'
cleanup() {{ if [ "$(cat "$L/pid" 2>/dev/null)" = "$$" ]; then rm -f "$L/pid"; rmdir "$L"; fi; }}
fail() {{ echo "$1"; exit 0; }}
mkdir "$L" 2>/dev/null || fail BACKUP_BUSY
trap cleanup EXIT; trap 'exit 1' INT TERM HUP
echo "$$" > "$L/pid" || fail BACKUP_FAILED
if [ -e "$A" ] || [ -L "$A" ]; then fail BACKUP_RESIDUE; fi
sysupgrade -l | while IFS= read -r p; do echo "LIST $p"; done
sysupgrade -b "$A" >/dev/null 2>&1 || fail BACKUP_FAILED
if [ -L "$A" ] || [ ! -f "$A" ]; then fail BACKUP_FAILED; fi
set -- $(ls -ldn "$A"); [ "$3" = "$U" ] || fail BACKUP_FAILED
echo "SIZE $5"
H=$(sha256sum < "$A") || fail BACKUP_FAILED
set -- $H; echo "SHA256 $1"
echo BACKUP_CREATED
"""


def backup_stream_script(archive: str = BACKUP_ARCHIVE, owner_uid: int = 0) -> str:
    """Stream the archive only if it is a regular, root-owned, non-symlink file."""
    return f"""set -f
A='{archive}'; U='{owner_uid}'
if [ -L "$A" ] || [ ! -f "$A" ]; then exit 3; fi
set -- $(ls -ldn "$A"); [ "$3" = "$U" ] || exit 3
exec cat "$A"
"""


def backup_stat_script(archive: str = BACKUP_ARCHIVE, owner_uid: int = 0) -> str:
    """Read-only identity of the remote temp archive (for an explicit discard decision)."""
    return f"""set -f
A='{archive}'; U='{owner_uid}'
if [ ! -e "$A" ] && [ ! -L "$A" ]; then echo ABSENT; exit 0; fi
if [ -L "$A" ] || [ ! -f "$A" ]; then echo UNSAFE; exit 0; fi
set -- $(ls -ldn "$A"); [ "$3" = "$U" ] || {{ echo UNSAFE; exit 0; }}
echo "SIZE $5"
H=$(sha256sum < "$A") || {{ echo UNSAFE; exit 0; }}
set -- $H; echo "SHA256 $1"
"""


def backup_remove_script(archive: str = BACKUP_ARCHIVE, owner_uid: int = 0) -> str:
    """Remove the remote temp archive only if it is the expected file (I2-C7): stdin carries
    the expected SHA-256 and size; type, owner, size and digest are checked before ``rm``.
    An unexpected replacement is never deleted."""
    return f"""set -f
A='{archive}'; U='{owner_uid}'
IFS= read -r H || {{ echo REMOVE_FAILED; exit 0; }}
IFS= read -r S || {{ echo REMOVE_FAILED; exit 0; }}
case "$H" in *[!0-9a-f]*|"") echo REMOVE_FAILED; exit 0;; esac
case "$S" in *[!0-9]*|"") echo REMOVE_FAILED; exit 0;; esac
if [ ! -e "$A" ] && [ ! -L "$A" ]; then echo REMOVE_ABSENT; exit 0; fi
if [ -L "$A" ] || [ ! -f "$A" ]; then echo REMOVE_MISMATCH; exit 0; fi
set -- $(ls -ldn "$A"); [ "$3" = "$U" ] && [ "$5" = "$S" ] || {{ echo REMOVE_MISMATCH; exit 0; }}
G=$(sha256sum < "$A") || {{ echo REMOVE_FAILED; exit 0; }}
set -- $G; [ "$1" = "$H" ] || {{ echo REMOVE_MISMATCH; exit 0; }}
rm -f "$A" && echo REMOVED || echo REMOVE_FAILED
"""


REMOTE_COMMANDS = MappingProxyType({
    # read-only probes (I2.3)
    "noop": ":",
    "board": "ubus call system board",
    "release": "cat /etc/openwrt_release",
    "boot": "cat /proc/sys/kernel/random/boot_id /proc/uptime",
    "config_list": "ls -1 /etc/config",
    "uci_changes": "uci changes",
    "export_network": "uci export network",
    "export_dhcp": "uci export dhcp",
    "export_firewall": "uci export firewall",
    "export_system": "uci export system",
    "export_dropbear": "uci export dropbear",
    "export_wireless": "uci export wireless",
    "export_marker": "if [ -e /etc/config/ap_provision ]; then uci export ap_provision; fi",
    "iface_dump": "ubus call network.interface dump",
    "carrier": ("for p in wan lan1 lan2 lan3; do c=$(cat /sys/class/net/$p/carrier 2>/dev/null)"
                " || c=x; echo \"$p $c\"; done"),
    "routes": "cat /proc/net/route; echo ---; cat /proc/net/ipv6_route",
    "wireless_status": "ubus call network.wireless status",
    "services_enabled": ("for s in dnsmasq odhcpd uhttpd dropbear firewall sysntpd; do "
                         "if [ -x /etc/init.d/$s ]; then if /etc/init.d/$s enabled; then "
                         "echo \"$s 1\"; else echo \"$s 0\"; fi; else echo \"$s -\"; fi; done"),
    "service_list": "ubus call service list",
    "listeners": "cat /proc/net/tcp; echo ---; cat /proc/net/tcp6",
    "packages": "apk --no-network list --installed",
    "apk_meta": ("apk --version; echo ---; ls -1 /etc/apk/keys; echo ---; "
                 "cat /etc/apk/repositories.d/distfeeds.list"),
    "sysctl": ("cat /proc/sys/net/ipv4/ip_forward /proc/sys/net/ipv6/conf/all/forwarding "
               "/proc/sys/net/ipv6/conf/default/forwarding; echo ---; ls -1 /etc/sysctl.d"),
    "firewall_runtime": "nft -j list ruleset",
    "system_info": "ubus call system info",
    "txn": "if [ -d /etc/ap-txn ]; then ls -1A /etc/ap-txn | wc -l; else echo absent; fi",
    "clock": "date -u +%s",
    "sysupgrade_conf": "cat /etc/sysupgrade.conf",
    "authorized_keys_count": ("if [ -f /etc/dropbear/authorized_keys ]; then "
                              "wc -l < /etc/dropbear/authorized_keys; else echo absent; fi"),
    "residue": (f"for f in {DROPBEAR_DIR}/authorized_keys.home-infra.tmp {ENROLL_LOCK} "
                f"{BACKUP_ARCHIVE} {BACKUP_LOCK}; do if [ -e \"$f\" ] || [ -L \"$f\" ]; "
                "then echo \"$f 1\"; else echo \"$f 0\"; fi; done"),
    # mutating (explicitly authorized commands only)
    "enroll": enroll_script(),
    "backup_create": backup_create_script(),
    "backup_stream": backup_stream_script(),
    "backup_stat": backup_stat_script(),
    "backup_remove": backup_remove_script(),
})

READ_ONLY_COMMANDS = frozenset(k for k in REMOTE_COMMANDS
                               if k not in ("enroll", "backup_create", "backup_remove"))
MUTATING_COMMANDS = frozenset(REMOTE_COMMANDS) - READ_ONLY_COMMANDS
