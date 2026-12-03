# Backup and recovery

Git is version control for text, not a disaster recovery system.

## Backup types

| Type | Purpose | Storage | In Git |
|---|---|---|---|
| RouterOS binary backup (`*.backup`) | full restore to the **same** device, includes credentials | local, next to the export | never |
| RouterOS raw export (`*.rsc`) | readable record; manual rebuild reference | local, next to the backup | never |
| Sanitized export (`observed/*.rsc`) | history and review of configuration | repository | yes |
| Desired configuration (future) | rebuild from reviewed scripts | repository | yes |
| Secrets | credentials needed for any restore | owner's password manager | never |

Notes:

- Binary backups contain sensitive data and are device-specific. Treat them as secrets.
- Binary backups must be **encrypted with a strong, unique password** when they are created
  (`/system backup save ... password=...`; verify the encryption options and defaults of the
  RouterOS version in use). Backup passwords are stored in the owner's password manager,
  never in Git or next to the backup files.
- Whether a backup was created with a password cannot be determined from the repository
  (backup contents are never inspected); it is recorded per site as an owner-reported fact.
- A default RouterOS 7 export hides the properties RouterOS classifies as sensitive (for
  example user passwords and Wi-Fi keys). It can still contain secrets in free-text fields
  (comments, names, scripts, scheduler events, URLs) and in properties RouterOS does not
  hide, and it always contains device identifiers. Raw exports are therefore kept local and
  only sanitized and manually reviewed copies are tracked. Restoring from an export requires
  re-entering secrets.
- An export is a readable configuration record, not a disaster recovery backup: it does not
  capture everything a binary backup does, and it is not idempotent or safe to import as is.

## Integrity

- Record SHA-256 checksums of backups when they are created (checksums only; contents are
  never inspected).
- A backup is only considered restorable after a successful restore test. No existing backup
  has been restore-tested yet.

## When to back up

Create an export and a binary backup:

- before and after every firmware (RouterOS / RouterBOOT) update;
- before every potentially disruptive change, and after it has been verified;
- after reaching a milestone (baseline).

## Open items

Tracked in `/TODO.md`:

- retention policy (how many historical backups, for how long);
- encrypted off-device storage (location, encryption tool, key handling);
- periodic restore tests.

## Recovery

Site-specific recovery procedures live in `sites/<site>/docs/recovery.md`.
