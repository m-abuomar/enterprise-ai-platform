# PostgreSQL backups

The nightly backup job runs `pg_dump` at 02:00 and writes a compressed custom-format archive to the backup volume. Each archive is named with the date, for example `capstone-2026-03-14.dump`.

Archives are kept for 14 days. A weekly job copies the Sunday archive to object storage, where it is retained for 12 weeks.

To verify a backup, restore it into a scratch database with `pg_restore` and compare row counts for the largest tables. A backup that has never been restored is not a backup.
