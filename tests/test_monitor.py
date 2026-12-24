"""Offline checks. No hardware, remote service or real inbox required."""

import csv
import io
import sqlite3
import tempfile
import unittest
from contextlib import closing, redirect_stdout
from datetime import date
from email import policy
from email.parser import BytesParser
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from zoneinfo import ZoneInfo

import pyairtouch as api

from zone_monitor import config, controller, demo, mail, reports, store
from zone_monitor.store import Reading

DAY = date(2026, 5, 18)
TZ = ZoneInfo("Australia/Brisbane")
T = store.midnight(DAY, TZ)
ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples/daily_report_demo.csv"
ON = Reading(0, 1, "ON", "ON")


class LocalCase(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)


class TimeTests(LocalCase):
    def setUp(self):
        super().setUp()
        self.db = self.enterContext(store.database(self.root, "DEMO", TZ, write=True))
        self.prev = None

    def push(self, offset, rows=(ON,)):
        self.prev = store.record(self.db, T + offset, rows, self.prev, TZ, 120)

    def totals(self):
        return self.db.execute(
            "select * from v_today_summary order by date_local,ac_id,zone_id"
        ).fetchall()

    def test_first_sample_and_prior_state(self):
        self.push(0)
        self.assertFalse(self.totals())
        self.push(60, [Reading(0, 1, "OFF", "OFF")])
        self.push(120)
        self.assertEqual(self.totals()[0][3:], (60, 60, 60, 120, 120, 120))

    def test_crossing_midnight(self):
        self.push(-17)
        self.push(43)
        self.assertEqual(
            [(r[0], r[3]) for r in self.totals()], [("2026-05-17", 17), ("2026-05-18", 43)]
        )

    def test_dst_local_days(self):
        local = ZoneInfo("Australia/Sydney")
        for d, h in [(date(2026, 4, 5), 25), (date(2026, 10, 4), 23)]:
            self.assertEqual(store.day_seconds(d, local), h * 3600)
            start = store.midnight(d, local)
            self.assertEqual(
                list(store.segments(start, start + h * 3600, local)),
                [(d.isoformat(), h * 3600)],
            )

    def test_too_long_and_restart(self):
        self.push(0)
        self.push(121)
        self.prev = None
        self.push(181)
        self.assertFalse(self.totals())
        self.push(301)
        self.assertEqual(self.totals()[0][3], 120)

    def test_duplicate_and_backward_time(self):
        self.push(0)
        self.push(60)
        for t in (60, 30):
            with self.assertRaises(ValueError):
                self.push(t)
        self.assertEqual(self.totals()[0][3], 60)

    def test_one_unit_count_and_two_acs(self):
        rows = [ON, Reading(0, 2, "ON", "OFF"), Reading(1, 1, "OFF", "ON")]
        self.push(0, rows)
        self.push(60, rows)
        self.assertEqual(
            [r[3:6] for r in self.totals()], [(60, 60, 60), (0, 0, 60), (60, 0, 0)]
        )

    def test_unknown_not_off(self):
        rows = [Reading(0, 1, "SLEEP", "ON"), Reading(1, 2, "ON", "TURBO")]
        self.push(0, rows)
        self.push(60, rows)
        self.assertEqual(
            [r[3:] for r in self.totals()], [(60, 0, 0, 60, 0, 0), (0, 0, 60, 0, 0, 60)]
        )

    def test_disappearing_zone(self):
        self.push(0, [ON, Reading(0, 2, "ON", "ON")])
        self.push(60)
        self.assertEqual(len(self.totals()), 1)

    def test_reject_duplicate_zone(self):
        with self.assertRaises(ValueError):
            self.push(0, [ON, ON])

    def test_demo_matches_example(self):
        with tempfile.TemporaryDirectory() as tmp:
            data, msg = demo.generate(Path(tmp))
        self.assertEqual(data, EXAMPLE.read_text())
        self.assertIn("1.5000 hours", msg.get_content())

    def test_weekly_preserves_missing(self):
        self.push(0)
        self.push(60)
        path = reports.weekly(self.db, self.root, date(2026, 5, 24), 0, 1, TZ)
        values = list(csv.DictReader(path.read_text().splitlines()))
        self.assertEqual(len(values), 8)
        self.assertEqual(values[1]["AC_ON_h"], "")
        self.assertEqual(values[-1]["Coverage"], "PARTIAL")
        with self.assertRaises(ValueError):
            reports.weekly(self.db, self.root, DAY, 0, 1, TZ)

    def test_database_identity(self):
        with self.assertRaises(ValueError), store.database(self.root, "OTHER", TZ):
            pass

    def test_backup_with_writer_open(self):
        self.push(0)
        self.push(60)
        with store.database(self.root, "DEMO", TZ) as source:
            path = store.backup(source, self.root)
        self.push(120)
        with closing(sqlite3.connect(path)) as copy:
            self.assertEqual(copy.execute("PRAGMA integrity_check").fetchone(), ("ok",))
            self.assertEqual(copy.execute("SELECT COUNT(*) FROM snapshots").fetchone(), (2,))

    def test_missing_daily(self):
        with self.assertRaises(ValueError):
            reports.daily(self.db, self.root, DAY, TZ)

    def test_private_config(self):
        path = self.root / "settings.toml"
        path.write_text(
            (ROOT / "examples/config.toml")
            .read_text()
            .replace("~/.local/share/airtouch5", str(self.root))
        )
        path.chmod(0o644)
        with self.assertRaises(ValueError):
            config.load(path)
        path.chmod(0o600)
        self.assertEqual(config.load(path).interval, 60)


class MailTests(LocalCase):
    def setUp(self):
        super().setUp()
        self.path = reports.daily_path(self.root, DAY)
        self.path.parent.mkdir()
        self.path.write_bytes(EXAMPLE.read_bytes())
        self.route = {
            "ac_id": 0,
            "zone_id": 1,
            "recipient": "person@example.org",
            "enabled": True,
        }
        self.cfg = config.Config(
            self.root,
            TZ,
            "SIM",
            "",
            60,
            {
                "test_address": "test@example.org",
                "sender": "sender@example.org",
                "owner_address": "owner@example.org",
                "owner_enabled": True,
            },
            {"personal": self.route},
        )
        (self.root / ".msmtprc").touch(mode=0o600)
        self.enterContext(patch("zone_monitor.mail.Path.home", return_value=self.root))
        self.runmail = self.enterContext(patch("zone_monitor.mail.subprocess.run"))
        self.runmail.return_value.returncode = 0
        self.enterContext(redirect_stdout(io.StringIO()))

    def send(self, route="personal", **kwargs):
        mail.deliver(self.cfg, DAY, route, **kwargs)

    def message(self):
        return BytesParser(policy=policy.default).parsebytes(
            self.runmail.call_args.kwargs["input"]
        )

    def test_no_send_on_preview_or_disabled(self):
        self.route["enabled"] = False
        self.send()
        with self.assertRaises(ValueError):
            self.send(send=True)
        self.runmail.assert_not_called()

    def test_personal_privacy_and_repeat(self):
        self.send(test=True)
        self.assertEqual(self.runmail.call_args.args[0][-1], "test@example.org")
        self.send(send=True)
        self.send(send=True)
        self.assertEqual(self.runmail.call_count, 2)
        msg = self.message()
        self.assertEqual(msg["To"], "person@example.org")
        self.assertEqual(msg["Subject"], "Daily AC usage - 18 May 2026")
        self.assertFalse(msg.is_multipart())
        self.assertEqual(
            msg.get_content().splitlines(),
            ["Hello,", "", "Your AC zone was active for 1.5000 hours on 18 May 2026."],
        )
        for private in [
            "0.7500",
            "1.0000",
            "Zone_ID",
            "AC_ID",
            "owner@",
            "test@",
            "Cc:",
            "Bcc:",
        ]:
            self.assertNotIn(private, str(msg))

    def test_complete_zero(self):
        self.route["zone_id"] = 2
        self.send(send=True)
        self.assertIn("0.0000 hours", self.message().get_content())

    def test_reject_incomplete(self):
        self.path.write_text(
            EXAMPLE.read_text().replace("86400,86400,86400,86400", "86000,86000,86400,86400")
        )
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            self.send(send=True)
        self.runmail.assert_not_called()

    def test_reject_corrupt(self):
        raw = EXAMPLE.read_text()
        for data in [
            raw.replace("18,0", "17,0"),
            raw.replace("1.5000", "1.2000"),
            raw + raw.splitlines()[1],
            raw.replace("AC_ON_h", "Other"),
            raw.replace("1.5000", "NaN"),
            raw.replace(",0,1,", ",0,3,"),
        ]:
            self.path.write_text(data)
            with self.assertRaises(ValueError):
                self.send(send=True)
        self.runmail.assert_not_called()

    def test_failure_allows_retry(self):
        self.runmail.return_value.returncode = 75
        with self.assertRaises(RuntimeError):
            self.send(send=True)
        self.runmail.return_value.returncode = 0
        self.send(send=True)
        self.assertEqual(self.runmail.call_count, 2)

    def test_owner_separate(self):
        with self.assertRaises(ValueError):
            self.send("owner", test=True)
        self.send("owner", send=True)
        msg = self.message()
        self.assertEqual(msg["To"], "owner@example.org")
        self.assertEqual(len(list(msg.iter_attachments())), 1)
        self.send(send=True)
        self.assertFalse(self.message().is_multipart())

    def test_owner_cannot_be_enabled_individual(self):
        self.route["recipient"] = self.cfg.mail["owner_address"]
        for route in ["personal", "owner"]:
            with self.assertRaises(ValueError):
                self.send(route, send=True)
        self.runmail.assert_not_called()

    def test_reject_multiple_or_options(self):
        for item in [
            "one@example.org,two@example.org",
            "-v@example.org",
            "x@example.org\nCc: b@example.org",
        ]:
            with self.assertRaises(ValueError):
                mail.address(item)


class ControllerTests(unittest.IsolatedAsyncioTestCase):
    def device(self):
        z = SimpleNamespace(
            power_state=api.ZonePowerState.ON,
            zone_id=1,
            name="Private",
            current_damper_percentage=65,
            current_temperature=None,
            target_temperature=23,
        )
        ac = SimpleNamespace(power_state=api.AcPowerState.OFF, ac_id=0, zones=[z])
        return SimpleNamespace(
            airtouch_id="SIM",
            model=api.AirTouchModel.AIRTOUCH_5,
            connected=True,
            initialised=True,
            air_conditioners=[ac],
            init=AsyncMock(return_value=True),
            shutdown=AsyncMock(),
        )

    async def test_connect_read_close(self):
        device = self.device()
        with patch.object(api, "discover", new=AsyncMock(return_value=[device])):
            async with controller.connect("", "SIM") as d:
                self.assertEqual(controller.read(d), [Reading(0, 1, "OFF", "ON", 65, None, 23)])
                d.connected = False
                with self.assertRaises(ConnectionError):
                    controller.read(d)
        device.shutdown.assert_awaited_once()

    async def test_uncertain_identity(self):
        for devices in [[], [self.device(), self.device()]]:
            with patch.object(api, "discover", new=AsyncMock(return_value=devices)):
                with self.assertRaises(ConnectionError):
                    async with controller.connect("", "SIM"):
                        self.fail("Unexpected connection")

    async def test_failed_init_closes(self):
        device = self.device()
        device.init.return_value = False
        with patch.object(api, "discover", new=AsyncMock(return_value=[device])):
            with self.assertRaises(ConnectionError):
                async with controller.connect("", "SIM"):
                    self.fail("Unexpected connection")
        device.shutdown.assert_awaited_once()


class CommandLineTests(LocalCase):
    """Run the real entry point against synthetic local files."""

    def test_local_jobs_and_preview(self):
        import os
        import subprocess
        import sys

        home = self.root
        cfg = home / ".config/airtouch5/config.toml"
        cfg.parent.mkdir(parents=True)
        cfg.write_text(
            (ROOT / "examples/config.toml")
            .read_text()
            .replace('controller_id = ""', 'controller_id = "SIMULATED"')
        )
        cfg.chmod(0o600)
        data = home / ".local/share/airtouch5"
        demo.generate(data)

        def job(*args):
            result = subprocess.run(
                [sys.executable, "-m", "zone_monitor", *args],
                cwd=ROOT,
                env={
                    "HOME": str(home),
                    "PATH": "/usr/bin:/bin",
                    "TZ": "UTC",
                    "PYTHONPATH": os.environ.get("PYTHONPATH", ""),
                },
                check=True,
                capture_output=True,
                text=True,
            )
            return result.stdout

        self.assertIn("monitor.sqlite3", job("backup"))
        self.assertIn("daily_report_", job("daily", "--date", str(DAY)))
        self.assertIn(
            "_ac0_zone1.csv", job("weekly", "--ac", "0", "--zone", "1", "--end", "2026-05-24")
        )
        self.assertIn("1.5000 hours", job("mail", "personal", "--date", str(DAY)))
        self.assertFalse((data / "mail-state").exists())
