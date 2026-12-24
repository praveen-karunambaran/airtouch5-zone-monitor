# AirTouch 5 Zone Monitor

**How long was a zone enabled yesterday, and how often was its AC unit also on?**

I built this monitor on a Raspberry Pi 3 Model B+ to answer that question from a local record I could inspect, export and reproduce. A zone can stay enabled after the AC unit switches off. Counting just one of those signals loses part of the story.

[AirTouch Energy Insights](https://www.airtouch.net.au/smart-air-conditioning/energy-insights/) already offers a useful view of relative zone usage. On my installation I wanted something more specific for each calendar day. I wanted a history of the individual ON and OFF states, a separate total for the time they overlapped, and a CSV I could keep locally. This project records those observations from the time you start it.

![Example showing 90 minutes of zone ON, 60 minutes of unit ON and 45 minutes of simultaneous ON](docs/timing.png)

**Public preview 0.1.0** · Linux · Python 3.11+ · SQLite · [Noncommercial licence](LICENSE)

[Install on a Pi or Linux server](docs/installation.md) · [How the numbers work](docs/measurement.md) · [Set up reports and email](docs/reporting.md) · [Operate and troubleshoot](docs/operations.md)

## Try it without hardware

On Linux with Python 3.11+ and time zone data, run the demo before installing any third-party package.

```bash
git clone https://github.com/praveen-karunambaran/airtouch5-zone-monitor.git
cd airtouch5-zone-monitor
python3 -m zone_monitor demo
```

The demo simulates 24 hours in a temporary database, runs the same calculation and CSV exporter used by the collector, then previews one email. It makes no network calls and leaves no household database behind. Compare the output with the [sample CSV](examples/daily_report_demo.csv).

| Interval in the example | Zone | AC unit | What the monitor adds |
|---|---|---|---|
| 07:00–07:45 | ON | OFF | 45 minutes to zone time |
| 07:45–08:30 | ON | ON | 45 minutes to each of the three totals |
| 08:30–08:45 | OFF | ON | 15 minutes to unit time |
| Rest of this simulated day | OFF | OFF | No ON time |

The zone was enabled for **1.5000 h**. The unit reported ON for **1.0000 h**. The two states coincided for **0.7500 h**. Adding the separate totals or taking the smaller one would give the wrong overlap.

### What about the compressor?

The controller reports an AC power state. The compressor may cycle, reduce its output or stop while that state remains ON. In fan-only operation the same distinction matters. This software has no independent compressor feedback. It cannot establish compressor runtime, delivered cooling, airflow, electricity consumption or cost. See the [measurement limits and data dictionary](docs/measurement.md).

## How the pieces fit

```mermaid
flowchart TD
    A["AirTouch 5 on the local network"] -->|Controller states| B["Python collector"]
    B --> C[("SQLite snapshots and daily totals")]
    C --> D["Daily CSV"]
    C --> E["Weekly zone CSV"]
    C --> F["Verified database copy"]
    D --> G["Optional personal email"]
    D --> H["Optional owner report"]
```

- The collector uses [pyairtouch](https://github.com/TheNoctambulist/pyairtouch) and samples controller state every 60 seconds by default. It sends no zone, setpoint or AC control commands.
- Time is split at local midnight. Each unit is counted once even when multiple zones are enabled. Missing observations reduce coverage.
- Storage and reporting run locally. No Home Assistant, hosted database or cloud account is required. Email and remote copies are optional.
- The individual message contains a greeting, hours and date. It omits zone labels, room numbers, other zones and attachments. The separate owner message can include all rows.

## Run it at home

1. Follow the [installation guide](docs/installation.md) for the Pi 3 Model B+ with SSD, or use an existing Linux server. Create a private configuration and check the live IDs.
2. Run the collector in the foreground. Confirm a zone change against the wall controller before installing the user service.
3. After a complete local day, inspect the [daily and weekly files](docs/reporting.md) and test mail to yourself. Enable only the jobs you need.
4. Verify a reboot and a backup using the [operating checklist](docs/operations.md).

The original home installation inspired this release. The public code uses a new schema and a more conservative timing algorithm. Keep it separate from earlier scripts and databases. The [validation record](docs/validation.md) distinguishes offline checks from live acceptance.

## Project boundaries

This is an independent, source-available project for **noncommercial use** under the [PolyForm Noncommercial License 1.0.0](LICENSE). Use it for learning and personal monitoring. Do not use it to charge occupants, settle bills, control equipment or make safety decisions. Review the [limitations and attribution](NOTICE.md) and [privacy guidance](SECURITY.md) before installation.

Contributions with reproducible examples are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) and the [changelog](CHANGELOG.md).

**Praveen Karunambaran** · Electrical and control systems engineering · [GitHub](https://github.com/praveen-karunambaran)
