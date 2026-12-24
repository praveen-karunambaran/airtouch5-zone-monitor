-- Noncommercial use only. No personal names or controller display labels.
CREATE TABLE IF NOT EXISTS settings (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    controller TEXT NOT NULL, timezone TEXT NOT NULL, version INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS snapshots (
    ts_utc INTEGER NOT NULL, ac_id INTEGER NOT NULL, zone_id INTEGER NOT NULL,
    zone_power TEXT NOT NULL, ac_power TEXT NOT NULL,
    damper_percent INTEGER, measured_temp_c REAL, setpoint_c REAL,
    PRIMARY KEY(ts_utc, ac_id, zone_id)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS daily_rollup (
    date_local TEXT NOT NULL, ac_id INTEGER NOT NULL, zone_id INTEGER NOT NULL,
    seconds_on INTEGER NOT NULL, seconds_both_on INTEGER NOT NULL,
    zone_known_s INTEGER NOT NULL, both_known_s INTEGER NOT NULL,
    PRIMARY KEY(date_local, ac_id, zone_id)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS ac_daily_rollup (
    date_local TEXT NOT NULL, ac_id INTEGER NOT NULL,
    seconds_on INTEGER NOT NULL, unit_known_s INTEGER NOT NULL,
    PRIMARY KEY(date_local, ac_id)
) WITHOUT ROWID;
CREATE VIEW IF NOT EXISTS v_today_summary AS
SELECT z.date_local, z.ac_id, z.zone_id, z.seconds_on AS zone_seconds_on,
    z.seconds_both_on AS zone_seconds_both_on, a.seconds_on AS ac_seconds_on,
    z.zone_known_s, z.both_known_s, a.unit_known_s
FROM daily_rollup z JOIN ac_daily_rollup a USING (date_local, ac_id);
