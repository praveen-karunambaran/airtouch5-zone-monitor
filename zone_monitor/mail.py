"""Opt-in local mail. Individual messages never include zone labels or IDs.
Noncommercial use only. See LICENSE.
"""

import csv
import fcntl
import re
import subprocess
from email.message import EmailMessage
from email.policy import SMTP
from email.utils import formatdate, make_msgid
from pathlib import Path

from .reports import FIELDS, daily_path, hours
from .store import day_seconds


def address(value):
    if not isinstance(value, str) or not re.fullmatch(
        r"[a-zA-Z0-9_+][a-zA-Z0-9_.+%-]*@[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+", value
    ):
        raise ValueError("Configure a single email address without a display name")
    return value


def read_report(path, day, tz):
    length = day_seconds(day, tz)
    result = {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, strict=True)
        if tuple(reader.fieldnames or ()) != FIELDS:
            raise ValueError("Expected this release's exact daily report header")
        for row in reader:
            if None in row or None in row.values() or row["Date"] != day.isoformat():
                raise ValueError("Bad row or report date")
            ints = []
            for key in (*FIELDS[1:6], *FIELDS[9:]):
                if not re.fullmatch("[0-9]{1,10}", row[key]):
                    raise ValueError("Invalid numeric field")
                ints.append(int(row[key]))
            ac, zone, z, b, u, kz, kb, ku, day_s = ints
            if not (
                day_s == length
                and z <= kz <= length
                and u <= ku <= length
                and b <= min(z, u, kb)
                and kb <= min(kz, ku)
            ):
                raise ValueError("Inconsistent report totals")
            if any(row[key] != hours(n) for key, n in zip(FIELDS[6:9], (z, b, u), strict=True)):
                raise ValueError("Hours disagree with seconds")
            if (ac, zone) in result:
                raise ValueError("Duplicate AC and zone")
            result[ac, zone] = row
    if not result:
        raise ValueError("Empty daily report")
    return result


def build(path, day, tz, route, recipient, sender, *, admin=False, test=False):
    reports = read_report(path, day, tz)
    when = f"{day.day} {day:%B %Y}"
    msg = EmailMessage(policy=SMTP)
    msg["To"] = address(recipient)
    msg["From"] = address(sender)
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain="localhost")
    title = "All zones report" if admin else "Daily AC usage"
    msg["Subject"] = ("[TEST] " if test else "") + f"{title} - {when}"
    if admin:
        msg.set_content(f"Daily report for {when}. Check coverage before interpreting totals.")
        # Re-serialise the validated numeric data. Never attach a second read of a changed file.
        text = ",".join(FIELDS) + "\r\n"
        text += "".join(",".join(row[k] for k in FIELDS) + "\r\n" for row in reports.values())
        msg.add_attachment(text.encode(), maintype="text", subtype="csv", filename=path.name)
    else:
        row = reports.get((route["ac_id"], route["zone_id"]))
        if not row:
            raise ValueError("Selected AC and zone missing")
        if int(row["Zone_known_s"]) != int(row["Day_s"]):
            raise ValueError("Incomplete zone coverage. Individual email withheld.")
        name = route.get("greeting", "")
        if (
            not isinstance(name, str)
            or len(name) > 48
            or any(not (c.isalpha() or c in " '-") for c in name)
        ):
            raise ValueError("Use a first name or leave greeting empty")
        greeting = f"Hi {name}," if name else "Hello,"
        amount = row["AC_ON_h"]
        unit = "hour" if amount == "1.0000" else "hours"
        msg.set_content(f"{greeting}\n\nYour AC zone was active for {amount} {unit} on {when}.")
    return msg


def deliver(cfg, day, route_key, *, test=False, send=False):
    if test and send:
        raise ValueError("Choose either test or send")
    admin = route_key == "owner"
    mail = cfg.mail
    if admin:
        if test:
            raise ValueError("Owner attachment restricted to owner inbox")
        if send and any(
            isinstance(r, dict)
            and r.get("enabled") is True
            and address(r.get("recipient")).lower()
            == address(mail.get("owner_address")).lower()
            for r in cfg.routes.values()
        ):
            raise ValueError("Owner and individual destinations must be different")
        route = mail
        target = mail.get("owner_address")
        enabled = mail.get("owner_enabled")
        key = "owner"
    else:
        if not re.fullmatch("[A-Za-z][A-Za-z0-9_-]{0,31}", route_key):
            raise ValueError("Invalid route name")
        route = cfg.routes.get(route_key)
        if not isinstance(route, dict) or not all(
            type(route.get(k)) is int and route[k] >= 0 for k in ("ac_id", "zone_id")
        ):
            raise ValueError("Configure route with numeric AC and zone IDs")
        target = route.get("recipient")
        enabled = route.get("enabled")
        key = f"ac{route['ac_id']}-zone{route['zone_id']}"
    if send and enabled is not True:
        raise ValueError("Sending disabled. Check the route in the private configuration.")
    recipient = mail.get("test_address") if test else target
    if not (test or send):
        recipient = "preview@example.invalid"
    msg = build(
        daily_path(cfg.root, day),
        day,
        cfg.tz,
        route,
        recipient,
        mail.get("sender", "preview@example.invalid"),
        admin=admin,
        test=test,
    )
    if not (test or send):
        print("PREVIEW ONLY")
        print(msg["Subject"])
        print(msg.get_body(preferencelist=("plain",)).get_content())
        if admin:
            print("Owner only. Includes an all-zone CSV attachment.")
        return
    if any(str(msg[field]).lower().endswith(".invalid") for field in ("To", "From")):
        raise ValueError("Replace example mail settings before sending")
    if (
        not admin
        and not test
        and mail.get("owner_enabled") is True
        and target.lower() == address(mail.get("owner_address")).lower()
    ):
        raise ValueError("Individual and owner destinations must be different")
    state = cfg.root / "mail-state"
    state.mkdir(exist_ok=True, mode=0o700)
    with (state / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        marker = state / f"{day}-{key}.sent"
        if send and marker.exists():
            print(f"{day} already sent. Skipping.")
            return
        config = Path.home() / ".msmtprc"
        if not config.is_file() or config.stat().st_mode & 0o077:
            raise ValueError("Expected private ~/.msmtprc with mode 600")
        proc = subprocess.run(
            ["/usr/bin/msmtp", "-C", str(config), "-a", "default", recipient],
            check=False,
            input=msg.as_bytes(),
            stderr=subprocess.PIPE,
            timeout=90,
        )
        if proc.returncode:
            raise RuntimeError(f"msmtp exit {proc.returncode}. Check account and network.")
        if send:
            marker.touch(mode=0o600)
        print(f"{day} accepted by msmtp")
