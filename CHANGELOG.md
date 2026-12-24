# Changelog

## 0.1.0 • Initial public preview

- Extracted a portable Linux project from the original Raspberry Pi deployment.
- Added a reproducible 24-hour demo and a timing diagram.
- Added a single collector with UTC interval accounting, local midnight splitting,
  explicit coverage counters and separate AC and zone rollups.
- Added daily and weekly CSV reports, opt-in individual and owner email,
  verified SQLite backups and optional off-host transfer instructions.
- Included a user service, example cron jobs and offline tests.

This preview uses a fresh schema and configuration. Existing installations
should keep their original databases and scripts separate. Hardware acceptance
is required for each controller and firmware combination.
