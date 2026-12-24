"""Private configuration. Noncommercial use only. See LICENSE."""

import tomllib
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class Config:
    root: Path
    tz: ZoneInfo
    controller: str
    host: str
    interval: int
    mail: dict
    routes: dict


def load(path):
    if path.stat().st_mode & 0o077:
        raise ValueError("Configuration is accessible to others. Use chmod 600.")
    with path.open("rb") as f:
        data = tomllib.load(f)
    interval = data.get("interval_seconds", 60)
    if type(interval) is not int or not 10 <= interval <= 300:
        raise ValueError("Use an integer interval from 10 to 300 seconds")
    root = Path(data.get("data_dir", "~/.local/share/airtouch5")).expanduser()
    if not root.is_absolute() or (root.exists() and root.stat().st_mode & 0o077):
        raise ValueError("Use an absolute private data directory (mode 700)")
    if Path(__file__).resolve().parents[1] in (root.resolve(), *root.resolve().parents):
        raise ValueError("Keep the data directory outside the source checkout")
    controller = data.get("controller_id", "")
    host = data.get("host", "")
    if not isinstance(controller, str) or not isinstance(host, str):
        raise ValueError("Keep the controller ID and host in quotes")
    return Config(
        root,
        ZoneInfo(data["timezone"]),
        controller,
        host,
        interval,
        data.get("mail", {}),
        data.get("routes", {}),
    )
