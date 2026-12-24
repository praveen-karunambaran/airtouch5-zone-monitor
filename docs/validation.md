# Verification and live commissioning

[Overview](../README.md) · [Installation](installation.md) · [Operations](operations.md)

## Release evidence

The original private collector ran on a Raspberry Pi 3 Model B+ with an AirTouch 5. The public preview changes storage, timing, configuration and delivery. Its offline checks ran on Linux with Python 3.12 and 3.13. No live controller, SMTP delivery, scheduler, off-site storage or GitHub runner was involved in those checks. The workflow includes Python 3.11 for verification on GitHub.

```bash
.venv/bin/python -m unittest discover -s tests -v
bin/airtouch demo
```

The [tests](../tests/test_monitor.py) include a synthetic day, missing and special states, multiple ACs, multiple zones, midnight, 23- and 25-hour local days, connection failures, restarts, reversed and duplicate timestamps, coverage, backup with an open writer, invalid reports, mail routing, duplicate suppression and a separate-process CLI check. The controller tests use real library enums and simulated device responses. Mail delivery is mocked. These checks cannot certify a particular installation.

## Field checklist

Use observations from normal operation and obtain permission before changing settings. Avoid toggling the equipment rapidly for a test.

| Check | What to do | Acceptance evidence |
|---|---|---|
| Identity | Run `bin/airtouch status` in a private terminal. Match the selected AC and zone on the wall console. | Controller ID and numeric pair match the intended device. |
| Freshness | Start the collector. Compare UTC timestamps twice, more than one sample period apart. | Timestamps advance and states match the display. |
| Zone enabled with AC off | When this state occurs, compare successive intervals. | Only the zone ON timer grows for that pair. |
| Overlap | Observe an interval with both states ON. | Both timers and the overlap grow by the same interval. |
| Multiple zones | Observe two zones on one unit. | The unit total is identical on the two rows and is counted once in the AC table. |
| Midnight | Inspect an enabled zone spanning local midnight. | The part before midnight belongs to the earlier date. |
| Downtime | On a test installation stop and restart only the collector. | No estimated usage is inserted across the outage. Coverage is partial. |
| Reports | Review a complete day and compare seconds, hours and known time. | Overlap never exceeds the smaller ON total. The full-coverage condition is checked before mail. |
| Privacy | Preview and then send one test to your own inbox. | Correct date and value. No room identifiers, other zones or attachment in the individual message. |
| Recovery | Rehearse a restore to a new directory. Reboot when appropriate and check the service and next scheduled run. | Integrity check is `ok`, fresh samples resume and scheduled output appears. |

For your private records, note the OS release, board, Python and pyairtouch versions, controller firmware, configured time zone, polling interval and observed results. Avoid sharing device identifiers or household schedules in public issues.

## A useful invariant

For each row, `0 ≤ AC_BOTH_ON_s ≤ min(AC_ON_s, AC_UNIT_ON_s)`. Each duration must also be no greater than its corresponding known time. The following diagnostic should return no rows.

```sql
SELECT * FROM v_today_summary
WHERE zone_seconds_both_on > min(zone_seconds_on, ac_seconds_on)
   OR zone_seconds_both_on > both_known_s
   OR zone_seconds_on > zone_known_s
   OR ac_seconds_on > unit_known_s;
```

Passing this invariant establishes basic internal consistency only. It cannot detect a wrong zone mapping or show that a compressor was running.
