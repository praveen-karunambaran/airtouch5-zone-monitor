"""CSV exports for local review. Noncommercial use only. See LICENSE."""

import csv
import os
import tempfile
from datetime import timedelta
from pathlib import Path

from .store import day_seconds

FIELDS = (
    "Date",
    "AC_ID",
    "Zone_ID",
    "AC_ON_s",
    "AC_BOTH_ON_s",
    "AC_UNIT_ON_s",
    "AC_ON_h",
    "AC_BOTH_ON_h",
    "AC_UNIT_ON_h",
    "Zone_known_s",
    "Both_known_s",
    "Unit_known_s",
    "Day_s",
)


def hours(seconds):
    return f"{seconds / 3600:.4f}"


def daily_path(root, day):
    return root / "daily" / f"daily_report_{day}.csv"


def atomic_csv(path, header, rows):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = tempfile.NamedTemporaryFile(
        mode="w", dir=path.parent, delete=False, encoding="utf-8", newline=""
    )
    try:
        with tmp:
            writer = csv.writer(tmp, lineterminator="\n")
            writer.writerow(header)
            writer.writerows(rows)
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)
    return path


def daily(db, root, day, tz):
    values = db.execute(
        """
        SELECT ac_id, zone_id, zone_seconds_on, zone_seconds_both_on, ac_seconds_on,
               zone_known_s, both_known_s, unit_known_s
        FROM v_today_summary WHERE date_local=? ORDER BY ac_id, zone_id
    """,
        (day.isoformat(),),
    ).fetchall()
    if not values:
        raise ValueError(f"No measured intervals for {day}. No report written.")
    length = day_seconds(day, tz)
    rows = []
    for ac, zone, z, b, u, kz, kb, ku in values:
        rows.append(
            (
                day.isoformat(),
                ac,
                zone,
                z,
                b,
                u,
                hours(z),
                hours(b),
                hours(u),
                kz,
                kb,
                ku,
                length,
            )
        )
    return atomic_csv(daily_path(root, day), FIELDS, rows)


def weekly(db, root, end, ac, zone, tz):
    if end.weekday() != 6:
        raise ValueError("Weekly end date must be a Sunday")
    rows = []
    observed = total = known = possible = 0
    for offset in range(6, -1, -1):
        day = end - timedelta(days=offset)
        length = day_seconds(day, tz)
        possible += length
        data = db.execute(
            """
            SELECT seconds_on,zone_known_s FROM daily_rollup
            WHERE date_local=? AND ac_id=? AND zone_id=?
        """,
            (day.isoformat(), ac, zone),
        ).fetchone()
        if not data or data[1] == 0:
            rows.append((day, "", "", 0, length, "MISSING"))
            continue
        seconds, coverage = data
        observed += 1
        total += seconds
        known += coverage
        rows.append(
            (
                day,
                seconds,
                hours(seconds),
                coverage,
                length,
                "COMPLETE" if coverage == length else "PARTIAL",
            )
        )
    if not observed:
        raise ValueError("No known zone intervals for this week")
    rows.append(
        (
            "TOTAL",
            total,
            hours(total),
            known,
            possible,
            "COMPLETE" if known == possible else "PARTIAL",
        )
    )
    target = root / "weekly" / f"{end}_ac{ac}_zone{zone}.csv"
    return atomic_csv(
        target,
        ("Date", "AC_ON_s", "AC_ON_h", "Zone_known_s", "Day_s", "Coverage"),
        rows,
    )
