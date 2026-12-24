"""Reproduce the synthetic timing diagram without network access. Noncommercial use only."""

from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo

from . import reports, store
from .mail import build


def generate(root):
    day = date(2026, 5, 18)
    tz = ZoneInfo("Australia/Brisbane")
    start = store.midnight(day, tz)
    with store.database(root, "SIMULATED", tz, write=True) as db:
        previous = None
        for minute in range(1441):
            unit = "ON" if 465 <= minute < 525 else "OFF"
            state = "ON" if 420 <= minute < 510 else "OFF"
            rows = [store.Reading(0, 1, unit, state), store.Reading(0, 2, unit, "OFF")]
            previous = store.record(db, start + minute * 60, rows, previous, tz, 120)
        path = reports.daily(db, root, day, tz)
    msg = build(
        path,
        day,
        tz,
        {"ac_id": 0, "zone_id": 1},
        "reader@example.invalid",
        "demo@example.invalid",
    )
    return path.read_text(), msg


def demo():
    with TemporaryDirectory() as directory:
        csv_text, msg = generate(Path(directory))
        print("Synthetic day / no network calls / no email sent")
        print(csv_text)
        print(msg["Subject"])
        print(msg.get_content())
