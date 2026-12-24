# Operations and recovery

[Installation](installation.md) · [Reporting](reporting.md) · [Security](../SECURITY.md)

## Routine checks

```bash
cd "$HOME/airtouch5-zone-monitor"
data="$HOME/.local/share/airtouch5"
systemctl --user status airtouch5 --no-pager
journalctl --user -u airtouch5 -n 30 --no-pager
systemctl is-active cron
crontab -l
tail -n 20 "$data/jobs.log"
df -h "$data"
du -sh "$data"/*
sqlite3 -readonly "$data/monitor.sqlite3" \
  "SELECT datetime(max(ts_utc),'unixepoch') AS last_sample_utc FROM snapshots;"
sqlite3 -readonly -header -column "$data/monitor.sqlite3" \
  "SELECT * FROM v_today_summary ORDER BY date_local DESC, ac_id, zone_id LIMIT 12;"
```

The log appears after the first redirected job. Keep it private. A service can be active while waiting for a device, so verify the latest sample as well. At 60-second intervals each continuously visible zone produces roughly 1,440 rows per normal day. Size depends on storage and data. Check growth over a week and budget for snapshots, SQLite working files, logs, reports, backups and restore space. This release does not automatically delete history.

## Consistent backups

```bash
bin/airtouch backup
sqlite3 -readonly "$data/backup/monitor.sqlite3" 'PRAGMA integrity_check;'
```

Expect `ok`. The command uses the [SQLite online backup API](https://www.sqlite.org/backup.html), checks a new standalone copy, then replaces the previous backup. Never copy a live main file in isolation when the database is using write-ahead logging. A local backup on the same SSD cannot protect against drive failure. The rotating local file is a single recovery point. Keep separate dated copies according to your retention needs.

A daily CSV can preserve reported totals but cannot recreate the snapshots. Back up the configuration, route permissions and delivery markers privately if needed. They are separate from the database backup. Keep credentials out of ordinary archives.

### Optional off-host copy with rclone

On Debian-based hosts use `sudo apt install rclone` or follow the [official installation instructions](https://rclone.org/install/). Run `rclone config` as the collector user, create a private remote named `archive` and authorise only your own storage. For [Google Drive](https://rclone.org/drive/), follow the headless authorisation instructions if the Pi has no browser. Verify the remote and its sharing permissions before transferring any real data.

```bash
rclone listremotes
data="$HOME/.local/share/airtouch5"
rclone copy "$data/daily" "archive:AirTouch5/daily" --dry-run
rclone copy "$data/daily" "archive:AirTouch5/daily"
```

If you also want a database copy and have reviewed the additional privacy and bandwidth impact, first create a fresh verified backup. The following command updates one remote object. Use a separate retention plan for version history.

```bash
"$HOME/airtouch5-zone-monitor/bin/airtouch" backup && \
  rclone copyto "$data/backup/monitor.sqlite3" "archive:AirTouch5/backup/monitor.sqlite3"
```

Use [copy](https://rclone.org/commands/rclone_copy/) for folders and [copyto](https://rclone.org/commands/rclone_copyto/) for a named file. Check downloads periodically. Protect the rclone token and consider an encrypted remote. To schedule daily CSV copies only, verify the installed rclone path, then append this optional user cron line after the export succeeds reliably.

```cron
30 2 * * * umask 077 && /usr/bin/rclone copy "$HOME/.local/share/airtouch5/daily" "archive:AirTouch5/daily" >> "$HOME/.local/share/airtouch5/jobs.log" 2>&1
```

## Restore rehearsal and recovery

Validate a separate copy before touching the live data. Use a backup produced by this release.

```bash
data="$HOME/.local/share/airtouch5"
restore="$(mktemp -d "$HOME/airtouch5-restore.XXXXXX")"
install -m 600 "$data/backup/monitor.sqlite3" "$restore/monitor.sqlite3"
sqlite3 -readonly "$restore/monitor.sqlite3" \
  "PRAGMA integrity_check; SELECT datetime(max(ts_utc),'unixepoch') FROM snapshots;"
```

For actual recovery, first disable the project's cron lines and stop the service. Keep the old directory intact. Set `data_dir` in the private config to the absolute restore directory, retaining the correct controller and time zone. Update any cron log paths and backup jobs to match. Start the service, confirm new rows and inspect regenerated reports. Restore sent markers or reconcile delivery history before enabling mail. A stale backup cannot recover later data.

## Troubleshooting

| Symptom | Check |
|---|---|
| No controller or multiple matches | Use the trusted LAN, correct subnet, directed `host` and exact quoted ID. AirTouch 5 discovery uses UDP 49005 and the library's normal AC connection uses TCP 9005. Check local policies without opening internet access. |
| Import error or wrong Python | Use `bin/airtouch` and `.venv/bin/python -m pip check`. Confirm Python 3.11+ and the exact requirements. |
| Cannot connect to user bus | Log in directly as the service user. Check `loginctl show-user "$(id -un)" -p Linger`. Avoid running the user service with sudo. |
| Service running but stale data | Compare sample UTC time with `date -u`, inspect the journal, check LAN and controller firmware, then run `bin/airtouch status` locally. |
| No report yet | The day must be complete with accepted intervals. Verify host time, the configured zone and job log. Run the daily command manually. |
| Individual email withheld | Compare Zone_known_s with Day_s, check special states, route IDs and the complete date. Never fill gaps with invented usage. |
| No mail or duplicate skipped | Check the relevant route, logs, `~/.msmtprc` permissions, provider authentication and local mail-state directory. A test does not create a marker. |
| Time moved backwards | Restore time sync. Preserve the database. Do not edit old timestamps to force acceptance. If necessary start a new private data directory after investigation. |
| Interrupted automation | Restore daily reports using `daily --date` and review before manual mail. Cron does not provide a durable queue. |

## Upgrade or retire

Read the changelog and back up first. Test a separate copy against the demo before switching. For a Git checkout with no local changes use `git pull --ff-only`, reinstall the pinned dependencies, run the tests and restart the user service. Recheck the service template if it changed. Never point this release at an earlier home database.

To retire the logger, remove only its entries using `crontab -e`, then run `systemctl --user disable --now airtouch5.service`. Revoke dedicated credentials and review local and remote records against your retention policy. Leave shared services, other cron jobs and any user linger required by other services in place.
