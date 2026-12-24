"""Command-line entry point. Noncommercial use only. See LICENSE."""

import argparse
import asyncio
import csv
import fcntl
import logging
import os
import sqlite3
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

from . import __version__, config, controller, mail, reports, store
from .demo import demo


def parse():
    p = argparse.ArgumentParser(
        prog="airtouch", description="Observe AirTouch 5 zone states locally"
    )
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument("--config", type=Path, default=Path.home() / ".config/airtouch5/config.toml")
    cmd = p.add_subparsers(dest="command", required=True)
    for name, help_text in [
        ("demo", "Run a synthetic day offline"),
        ("status", "Show local controller, AC and zone IDs once"),
        ("run", "Collect samples until interrupted"),
        ("backup", "Create a checked online database backup"),
    ]:
        cmd.add_parser(name, help=help_text)
    daily = cmd.add_parser("daily", help="Write daily CSV, defaults to yesterday")
    daily.add_argument("--date", type=date.fromisoformat, metavar="YYYY-MM-DD")
    week = cmd.add_parser("weekly", help="Write a Monday to Sunday report for one zone")
    week.add_argument(
        "--end", type=date.fromisoformat, help="Sunday YYYY-MM-DD (last completed week)"
    )
    week.add_argument("--ac", type=int, required=True)
    week.add_argument("--zone", type=int, required=True)
    email = cmd.add_parser("mail", help="Preview a private route or owner report")
    email.add_argument("route", help="Route name, or owner for the complete CSV")
    email.add_argument("--date", type=date.fromisoformat, help="Closed day YYYY-MM-DD")
    mode = email.add_mutually_exclusive_group()
    mode.add_argument(
        "--test", action="store_true", help="Send an individual test to the test inbox"
    )
    mode.add_argument("--send", action="store_true", help="Send to the enabled destination")
    return p.parse_args()


def main():
    os.umask(0o077)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("pyairtouch").setLevel(logging.WARNING)
    args = parse()
    if args.command == "demo":
        return demo()
    cfg = config.load(args.config)
    if args.command == "status":
        return asyncio.run(controller.status(cfg))
    if not cfg.controller:
        raise ValueError("Run status, then set controller_id in the private config")
    today = datetime.now(cfg.tz).date()
    day = getattr(args, "date", None) or today - timedelta(days=1)
    if day >= today:
        raise ValueError("Choose a completed local day")
    if args.command == "mail":
        if args.route == "owner" and args.test:
            raise ValueError("Owner attachments may only go to the enabled owner inbox")
        return mail.deliver(cfg, day, args.route, test=args.test, send=args.send)
    if args.command == "run":
        cfg.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        with (cfg.root / "collector.lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise RuntimeError(
                    "Collector already running for this data directory"
                ) from None
            with store.database(cfg.root, cfg.controller, cfg.tz, write=True) as db:
                return asyncio.run(controller.monitor(db, cfg))
    with store.database(cfg.root, cfg.controller, cfg.tz) as db:
        if args.command == "backup":
            print(store.backup(db, cfg.root))
        if args.command == "daily":
            print(reports.daily(db, cfg.root, day, cfg.tz))
        if args.command == "weekly":
            end = args.end or today - timedelta(days=today.weekday() + 1)
            if end >= today:
                raise ValueError("Choose a completed week")
            print(reports.weekly(db, cfg.root, end, args.ac, args.zone, cfg.tz))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        RuntimeError,
        sqlite3.Error,
        csv.Error,
        subprocess.TimeoutExpired,
        ImportError,
    ) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
