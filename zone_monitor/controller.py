"""Read the AirTouch interface without issuing control commands. Noncommercial use only."""

import asyncio
import contextlib
import logging
import time

from .store import Reading, record

logger = logging.getLogger(__name__)


@contextlib.asynccontextmanager
async def connect(host, expected):
    import pyairtouch

    devices = await asyncio.wait_for(pyairtouch.discover(remote_host=host or None), 20)
    matches = [d for d in devices if d.model == pyairtouch.AirTouchModel.AIRTOUCH_5]
    if expected:
        matches = [d for d in matches if d.airtouch_id == expected]
    if len(matches) != 1:
        raise ConnectionError(
            "Expected one matching AirTouch 5. Check LAN, host and controller ID."
        )
    unit = matches[0]
    try:
        if not await asyncio.wait_for(unit.init(), 20) or not unit.connected:
            raise ConnectionError("AirTouch initialisation failed")
        if not unit.airtouch_id or (expected and unit.airtouch_id != expected):
            raise ConnectionError("Controller identity missing or changed")
        yield unit
    finally:
        with contextlib.suppress(Exception):
            await asyncio.wait_for(unit.shutdown(), 10)


def read(device, *, display=False):
    if not device.initialised or not device.connected:
        raise ConnectionError("Controller disconnected")
    if display:
        print("Private setup information. Do not share this output.")
        print("Controller ID:", device.airtouch_id)
    items = []
    for ac in device.air_conditioners:
        unit = getattr(ac.power_state, "name", "UNKNOWN")
        for zone in ac.zones:
            state = getattr(zone.power_state, "name", "UNKNOWN")
            row = Reading(
                ac.ac_id,
                zone.zone_id,
                unit,
                state,
                zone.current_damper_percentage,
                zone.current_temperature,
                zone.target_temperature,
            )
            items.append(row)
            if display:
                print(
                    f"AC {row.ac} {unit} | Zone {row.zone} {zone.name!r} {state} | "
                    f"damper {row.damper}% | measured {row.measured} C | target {row.target} C"
                )
    if not items:
        raise ConnectionError("No zoned air conditioners returned")
    return items


async def status(cfg):
    async with connect(cfg.host, cfg.controller) as device:
        read(device, display=True)


async def monitor(db, cfg):
    while True:
        try:
            async with connect(cfg.host, cfg.controller) as device:
                logger.info("Connected. Starting a new measurement interval.")
                previous = None
                last_tick = None
                while True:
                    rows = read(device)
                    tick = time.monotonic()
                    stamp = int(time.time())
                    if previous and abs((stamp - previous[0]) - (tick - last_tick)) > 2:
                        logger.warning("Clock changed. Resetting interval.")
                        previous = None
                    previous = record(db, stamp, rows, previous, cfg.tz, 2 * cfg.interval)
                    last_tick = tick
                    await asyncio.sleep(cfg.interval)
        except OSError as error:
            logger.warning(
                "Controller unavailable (%s). Retrying in 60 seconds.",
                type(error).__name__,
            )
            await asyncio.sleep(60)
