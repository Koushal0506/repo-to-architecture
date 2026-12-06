# Backup and Recovery

## Where Data Lives
- **Primary Database:** TODO (e.g., Managed Postgres — provider & region)
- **Object Storage (Uploads):** TODO (e.g., S3 / R2 / Supabase Storage — bucket & region)
- **Auth Data:** TODO (managed by auth provider)

## Backup Schedule & Storage
- **Automatic Backups:** TODO (MANUAL: enable daily snapshots in database dashboard)
- **Point-in-Time Recovery (PITR):** TODO (MANUAL: enable WAL/PITR in database dashboard)
- **Where Backups Are Stored:** TODO (provider-managed region / cross-region replication)
- **Last Restore Test Date:** TODO (not yet tested)

## How to Restore Step by Step
1. **Pause risky writes:** If needed, enable maintenance mode or halt background jobs to prevent further data corruption.
2. **Take a snapshot of current state:** Before restoring, capture a manual snapshot of the current database for forensics.
3. **Restore to a new/staging instance first:** Never overwrite production blindly. Restore the backup or PITR timestamp into a separate temporary database.
4. **Verify data integrity:** Check row counts, recent records, and application smoke tests against the restored instance.
5. **Promote or swap:** Point the application's `DATABASE_URL` to the verified restored database (or promote it in the provider dashboard) and redeploy.
6. **Document the incident:** Record the root cause and restore outcome in `docs/DECISIONS.md`.

## Who Has Production Access
- TODO: List individuals/roles with access to hosting, database, and domain dashboards (ensure 2FA is enabled for all).
