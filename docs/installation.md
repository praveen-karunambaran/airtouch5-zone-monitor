# Install on a Raspberry Pi or Linux server

[Overview](../README.md) · [Reporting](reporting.md) · [Troubleshooting](operations.md)

## 1. Choose a host

The reference installation used a **Raspberry Pi 3 Model B+ with SSD storage** on the same home network as an AirTouch 5 controller. The board has a 64-bit processor and 1 GB RAM. An ordinary always-on Linux host can run the same collector. The steps below are for a fresh installation. They do not upgrade a running home logger.

| Component | Recommended starting point |
|---|---|
| Board | Raspberry Pi 3 Model B+ or a newer compatible Pi, or an existing Linux machine |
| Operating system | Raspberry Pi OS Lite 64-bit, Debian 12/13 or Ubuntu 24.04 LTS with Python 3.11–3.13 |
| Storage | SSD and a compatible USB adapter, or a high-endurance microSD card. Allow room for a second database copy. |
| Power and network | Suitable stable supply for the board and drive, Ethernet where practical, otherwise reliable Wi-Fi |
| Local services | IANA time zones, time synchronisation, systemd user services and cron for the examples |
| Optional | msmtp and a sending account, rclone and a private remote |

### New Pi

1. In [Raspberry Pi Imager](https://www.raspberrypi.com/documentation/computers/imager.html), select the exact device, a compatible Lite image and the target drive. **Writing the image erases that drive.** Check its capacity and identity before continuing.
2. In customisation, choose a unique hostname and a normal user account. Select the time zone and Wi-Fi details if needed. Enable SSH with your public key for a headless install. Use a wired connection for initial diagnosis when possible.
3. Boot with the drive connected. The Pi 3 Model B+ supports [USB mass storage boot](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html#usb-mass-storage-boot). Power draw and USB bridge compatibility matter. If the drive fails to boot, test with a supported microSD card and a known good power supply.
4. Find the host in your router's client list. From your computer, run `ssh your-user@your-host.local` with your own values, or use its LAN IP. Verify the host key. A desktop session is unnecessary.

### Existing Linux server

Use a normal account with a persistent home directory and access to the controller LAN. A VM may need a bridged interface. Guest Wi-Fi isolation and routed networks may block discovery. Avoid publishing controller ports to the internet. The program requires Linux file locking. It can also run under a different supervisor if your distribution lacks systemd.

## 2. Prepare the operating system

On Debian, Raspberry Pi OS and Ubuntu, run the following as the intended service user. Only package installation and system administration need elevated privileges.

```bash
sudo apt update
sudo apt install -y git python3 python3-venv python3-pip sqlite3 tzdata cron ca-certificates
python3 --version
timedatectl status
df -h "$HOME"
lsblk -o NAME,SIZE,TYPE,MOUNTPOINTS
```

Use Python 3.11 or newer. If the distribution ships an older interpreter, use a supported newer OS or a separate supported Python and its matching venv package. Do not replace the distribution's system Python. On other distributions install equivalent packages with the native package manager.

Choose the correct local time zone. The example is Brisbane. On a dedicated Pi in that region you can use `sudo timedatectl set-timezone Australia/Brisbane`. On a shared server, leave the host settings alone and translate the cron times if necessary. Keep time synchronised, especially after a power loss. The logger uses the configured zone, while cron normally uses the host clock.

## 3. Download and install

Use a **fresh** directory. The supplied service and cron examples expect the following path.

```bash
cd "$HOME"
git clone https://github.com/praveen-karunambaran/airtouch5-zone-monitor.git
cd "$HOME/airtouch5-zone-monitor"
python3 -m zone_monitor demo
python3 -m venv .venv
.venv/bin/python -m pip install --require-hashes -r requirements.txt
.venv/bin/python -m pip check
chmod +x bin/airtouch
.venv/bin/python -m unittest discover -s tests -v
bin/airtouch --version
```

For a ZIP download, extract it, rename the extracted project folder to `airtouch5-zone-monitor` under your home directory, skip the clone command and continue from the second `cd`. Show hidden files when copying. The wrapper always selects the project virtual environment. No shell activation is needed. If a Pi package mirror offers a different file hash, inspect the source and use the official PyPI index. Never disable hash checking to work around a mismatch.

## 4. Create the private files

```bash
umask 077
install -d -m 700 "$HOME/.config/airtouch5" "$HOME/.local/share/airtouch5"
cfg="$HOME/.config/airtouch5/config.toml"
if [ ! -e "$cfg" ]; then
    install -m 600 examples/config.toml "$cfg"
fi
nano "$cfg"
```

Set `timezone` first. Leave `controller_id` and `host` empty for single-controller discovery. Leave mail disabled. Use `Ctrl+O`, Enter, then `Ctrl+X` in nano. If nano is unavailable use your usual editor.

```bash
bin/airtouch status
```

This command prints private information locally. Copy the controller ID into the quoted `controller_id` field and record the **AC ID and zone ID** for each route. IDs may start at zero. Verify them from the wall controller, not from the order in the app. If several controllers are present, put the intended controller's LAN address in `host` for directed discovery. Discovery still requires UDP. Reserve a stable address in the router if you rely on it.

```bash
nano "$HOME/.config/airtouch5/config.toml"
bin/airtouch status
bin/airtouch run
```

The final command stays in the foreground. Leave it running for at least three samples, then stop with `Ctrl+C`. Inspect the private snapshots.

```bash
sqlite3 -readonly -header -column "$HOME/.local/share/airtouch5/monitor.sqlite3" \
  "SELECT datetime(ts_utc,'unixepoch') AS UTC, ac_id, zone_id, zone_power, ac_power
   FROM snapshots ORDER BY ts_utc DESC LIMIT 12;"
```

Confirm the sampled states against the controller. Perform the [live acceptance checks](validation.md) before unattended use.

## 5. Start automatically at boot

Use the same normal user for the collector and cron. These commands install a **user service**. Linger allows the user's service manager to run without an interactive login. On a managed server ask the administrator about enabling it for the intended account.

```bash
cd "$HOME/airtouch5-zone-monitor"
mkdir -p "$HOME/.config/systemd/user"
install -m 644 deploy/airtouch5.service "$HOME/.config/systemd/user/airtouch5.service"
sudo loginctl enable-linger "$(id -un)"
systemctl --user daemon-reload
systemctl --user enable --now airtouch5.service
systemctl --user status airtouch5.service --no-pager
journalctl --user -u airtouch5.service -n 25 --no-pager
```

Run these commands in the user's own login session. If you use another install path, edit both paths in the service and all cron entries. On a server without user systemd, supervise `/bin/sh /absolute/path/to/bin/airtouch run` as the same unprivileged user with a valid HOME and a restart delay. Run only one collector per data directory.

After a planned restart, verify that the service has fresh samples without opening a desktop. A newly started collector cannot reconstruct missed usage. Follow the [reporting guide](reporting.md) to schedule the jobs.
