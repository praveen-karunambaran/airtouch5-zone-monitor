"""One atomic write per sample. Noncommercial use only. See LICENSE."""

import os
import sqlite3
import tempfile
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

DB_NAME = "monitor.sqlite3"
BINARY = {"ON", "OFF"}


@dataclass(frozen=True)
class Reading:
    ac: int
    zone: int
    unit_state: str
    zone_state: str
    damper: int | None = None
    measured: float | None = None
    target: float | None = None


def midnight(day: date, tz: ZoneInfo) -> int:
    return int(datetime.combine(day, time.min, tzinfo=tz).timestamp())


def day_seconds(day, tz):
    return midnight(day + timedelta(days=1), tz) - midnight(day, tz)


def segments(start, stop, tz):
    """Split [start, stop) at local midnight, measuring elapsed seconds in UTC."""
    while start < stop:
        day = datetime.fromtimestamp(start, tz).date()
        end = min(stop, midnight(day + timedelta(days=1), tz))
        if end <= start:
            raise ValueError("Cannot resolve local day boundary")
        yield day.isoformat(), end - start
        start = end


@contextmanager
def database(root: Path, controller: str, tz: ZoneInfo, *, write=False):
    path = root / DB_NAME
    if write:
        root.mkdir(parents=True, mode=0o700, exist_ok=True)
    uri = path.resolve().as_uri() + ("?mode=rwc" if write else "?mode=ro")
    with closing(sqlite3.connect(uri, timeout=10, uri=True)) as db:
        expected = (controller, tz.key, 1)
        if write:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=NORMAL")
            db.executescript(Path(__file__).with_name("schema.sql").read_text())
            with db:
                db.execute("INSERT OR IGNORE INTO settings VALUES(1,?,?,?)", expected)
        actual = db.execute("SELECT controller, timezone, version FROM settings").fetchone()
        if actual != expected:
            raise ValueError(
                "Different controller, time zone or schema. Start a new data directory."
            )
        yield db


def record(db, stamp, rows, previous, tz, max_gap):
    """Hold the previous state until the next connected sample. Never backfill a restart."""
    current = {(r.ac, r.zone): r for r in rows}
    if not rows or len(current) != len(rows):
        raise ValueError("Empty or duplicate AC/zone identities")
    if previous is not None and stamp <= previous[0]:
        raise ValueError("Clock did not advance")
    with db:
        latest = db.execute("SELECT MAX(ts_utc) FROM snapshots").fetchone()[0]
        if latest is not None and stamp <= latest:
            raise ValueError("Timestamp already recorded or clock moved backwards")
        db.executemany(
            "INSERT INTO snapshots VALUES(?,?,?,?,?,?,?,?)",
            [
                (
                    stamp,
                    r.ac,
                    r.zone,
                    r.zone_state,
                    r.unit_state,
                    r.damper,
                    r.measured,
                    r.target,
                )
                for r in rows
            ],
        )
        if previous and stamp - previous[0] <= max_gap:
            start, old = previous
            for day, seconds in segments(start, stamp, tz):
                units = {r.ac: r.unit_state for r in old.values()}
                for ac in units.keys() & {r.ac for r in rows}:
                    state = units[ac]
                    db.execute(
                        """
                        INSERT INTO ac_daily_rollup VALUES(?,?,?,?)
                        ON CONFLICT(date_local,ac_id) DO UPDATE SET
                          seconds_on=seconds_on+excluded.seconds_on,
                          unit_known_s=unit_known_s+excluded.unit_known_s
                        """,
                        (
                            day,
                            ac,
                            seconds * (state == "ON"),
                            seconds * (state in BINARY),
                        ),
                    )
                for key in old.keys() & current.keys():
                    r = old[key]
                    zone_ok = r.zone_state in BINARY
                    both_ok = zone_ok and r.unit_state in BINARY
                    on = r.zone_state == "ON"
                    db.execute(
                        """
                        INSERT INTO daily_rollup VALUES(?,?,?,?,?,?,?)
                        ON CONFLICT(date_local,ac_id,zone_id) DO UPDATE SET
                          seconds_on=seconds_on+excluded.seconds_on,
                          seconds_both_on=seconds_both_on+excluded.seconds_both_on,
                          zone_known_s=zone_known_s+excluded.zone_known_s,
                          both_known_s=both_known_s+excluded.both_known_s
                        """,
                        (
                            day,
                            r.ac,
                            r.zone,
                            seconds * on,
                            seconds * (on and r.unit_state == "ON"),
                            seconds * zone_ok,
                            seconds * both_ok,
                        ),
                    )
    return stamp, current


def backup(db, root):
    """Online backup to a unique file, verified before replacing the last good copy."""
    folder = root / "backup"
    folder.mkdir(mode=0o700, exist_ok=True)
    target = folder / DB_NAME
    fd, tmp = tempfile.mkstemp(dir=folder)
    os.close(fd)
    try:
        with closing(sqlite3.connect(tmp)) as dest:
            db.backup(dest, pages=256)
            dest.execute("PRAGMA journal_mode=DELETE")
            if dest.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("Backup failed integrity check")
        os.replace(tmp, target)
    finally:
        Path(tmp).unlink(missing_ok=True)
    return target
