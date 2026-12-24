# Understanding the measurements

[Overview](../README.md) · [Reports](reporting.md) · [Validation](validation.md)

## Three clocks, one controller

Let Z(t) indicate an explicit zone ON and A(t) an explicit AC unit ON. Over a local day, sum the length of each eligible interval multiplied by Z, A or Z × A. Exclude intervals without the required known state. Keep the coverage alongside each result.

| Zone | Unit | Zone timer | Unit timer | Overlap timer |
|---|---|---|---|---|
| OFF | OFF | Stopped | Stopped | Stopped |
| ON | OFF | Counts | Stopped | Stopped |
| OFF | ON | Stopped | Counts | Stopped |
| ON | ON | Counts | Counts | Counts |

A zone ON means the controller reports the zone enabled. A thermostat decision, damper position or spill function can change airflow independently. A damper percentage describes a position indication. It does not measure the volume of air entering a room.

The AC power state reflects the unit's reported operating state. Establishing actual compressor operation would require a separate, validated indication such as appropriate equipment telemetry. Compressor load can vary even while running. Electrical energy requires an appropriate energy measurement. This project has neither of those inputs.

### Special states

The reference adapter reads [pyairtouch 4.0.0](https://pypi.org/project/pyairtouch/4.0.0/). This release deliberately counts only literal `ON` and treats literal `OFF` as known zero. States such as zone `TURBO` and unit `SLEEP`, `ON_AWAY`, `OFF_AWAY` or `OFF_FORCED` are retained as observed states but excluded from the respective binary coverage. So are missing power values. A known zone can still accumulate zone time while the unit state is unknown. Overlap requires both states to be known. Review the [upstream API](https://github.com/TheNoctambulist/pyairtouch/blob/v4.0.0/pyairtouch/api.py) before changing this policy.

## Timing algorithm

1. A connected read supplies the starting state for each AC and zone. No duration is credited on the first read.
2. When a later connected read arrives, apply the earlier state to the half-open interval from the earlier timestamp up to the new timestamp. A state first seen at 10:02 is used from 10:02 onwards.
3. Split at each configured local midnight using UTC epoch seconds. A continuous ON interval from 23:59:40 to 00:00:40 contributes 20 seconds to the first day and 40 to the next.
4. Match AC IDs across the two samples. Count the unit once. Match AC and zone IDs for zone and overlap time. An identifier missing at either end gets no corresponding interval.
5. Commit the new snapshots and all additions in one transaction. A restart starts a fresh interval. Duplicate or decreasing timestamps are rejected.
6. A detected disconnection, a timing gap above twice the sampling period, or a wall-clock jump relative to the monotonic clock of more than two seconds breaks continuity. A supervisor can restart a failed collector.

Sampling is an estimate. A transition between polls may be timed late by up to the actual sample interval. A short ON/OFF cycle may be missed altogether. The client exposes its latest received state. A connected socket cannot guarantee telemetry freshness, and a brief reconnect between reads may be invisible. Full coverage measures intervals processed by the algorithm, not sensor accuracy or continuous independent verification.

## Reading a daily CSV

The day uses `YYYY-MM-DD` in the configured IANA time zone. The table includes a row for each AC/zone pair with accepted intervals. Missing pairs may have no row.

| Column | Meaning |
|---|---|
| `Date`, `AC_ID`, `Zone_ID` | Day and controller-local numeric identifiers. Treat the two IDs as one key. |
| `AC_ON_s`, `AC_ON_h` | Zone ON duration. The historical field name is preserved for familiarity. |
| `AC_BOTH_ON_s`, `AC_BOTH_ON_h` | Time with explicit ON on both signals. |
| `AC_UNIT_ON_s`, `AC_UNIT_ON_h` | Unit ON duration, repeated for each zone on that AC. Never add these rows together. |
| `Zone_known_s` | Seconds with known zone state. |
| `Unit_known_s` | Seconds with known unit state. |
| `Both_known_s` | Seconds with both states known. |
| `Day_s` | Seconds between local midnights. Often 86,400, sometimes 82,800 or 90,000 in daylight-saving regions. |

Seconds are authoritative. Hours are seconds divided by 3,600, displayed to four decimal places. For example, 1.5000 hours is 1 hour 30 minutes. A zero with 86,400 seconds of coverage on a 24-hour day differs from a zero with 600 seconds of coverage. The weekly summary adds seconds before rounding.

## Storage

[Schema](../zone_monitor/schema.sql) · [Calculation](../zone_monitor/store.py) · [Controller adapter](../zone_monitor/controller.py)

| Object | Purpose |
|---|---|
| `settings` | Pins one controller ID, time zone and schema version to a database. |
| `snapshots` | Sample epoch, numeric IDs, power states, damper percentage and available measured and target temperatures. |
| `daily_rollup` | Per-day, per-AC, per-zone duration and coverage. |
| `ac_daily_rollup` | A single unit duration and coverage per day and AC. |
| `v_today_summary` | Joins totals across all stored dates. Always filter for the day of interest. |

The previous home version used names, an initial interval allowance and different handling of long gaps. The public version omits display labels from stored rows and has its own database. Totals can differ at restarts, communication interruptions, midnight and state changes. It does not import historic data.
