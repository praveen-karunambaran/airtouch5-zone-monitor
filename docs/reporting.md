# Daily reports, weekly summaries and private email

[Installation](installation.md) · [Measurements](measurement.md) · [Operations](operations.md)

Run commands as the same normal user who owns the collector. Start in `$HOME/airtouch5-zone-monitor`. The default data directory is `$HOME/.local/share/airtouch5`. All dates refer to the configured local calendar.

## 1. Generate files

```bash
cd "$HOME/airtouch5-zone-monitor"
bin/airtouch daily
bin/airtouch weekly --ac 0 --zone 1
```

Replace the example IDs. Daily defaults to yesterday. Weekly selects the most recent completed Monday–Sunday week. Specific dates are also supported once data exists for them.

```bash
bin/airtouch daily --date 2026-05-18
bin/airtouch weekly --ac 0 --zone 1 --end 2026-05-24
```

The dates above are examples. The demo uses temporary storage and does not seed real reports. A first-day install usually has no report for yesterday. A brand-new system may need two local midnights before the first complete daily report is available.

| Output | Contents |
|---|---|
| `daily/daily_report_YYYY-MM-DD.csv` | All measured zone pairs and all three durations with coverage |
| `weekly/YYYY-MM-DD_ac0_zone1.csv` | Zone ON for each day, Sunday in the filename, plus the observed total |

A weekly blank means missing data. A partial total includes only observed time. Rerunning an export replaces the corresponding report atomically. A day with no measured intervals produces an error. Look at the [CSV field definitions](measurement.md) before interpreting a zero.

## 2. Schedule local jobs

Check the server time and existing entries before editing. On Debian-based systems, enable cron if needed.

```bash
date
systemctl is-active cron
sudo systemctl enable --now cron
crontab -l
cat deploy/crontab.example
crontab -e
```

An empty user crontab may produce a harmless message on first use. Append only the desired lines from the [cron example](../deploy/crontab.example). Keep existing entries. Do not use `sudo crontab`. Do not paste a replacement crontab over unrelated jobs.

| Server time | Job | Default in the example |
|---|---|---|
| 01:00 daily | SQLite online backup | Active |
| 02:00 daily | Previous day's CSV | Active |
| 02:10 daily | Full report to the owner | Commented |
| 03:00 daily | Individual message | Commented |
| 03:15 Monday | Weekly export for one pair | Commented |

Cron will not automatically replay every missed run after an outage. In regions with daylight saving, choose times outside the local clock change window, for example 04:00 onwards, preserving the order. Check the local schedule after a clock change. For a custom data path, change log redirections as well.

## 3. Optional outbound mail

Skip this section for local-only use. This project uses an existing private msmtp default account. It does not need a mail server listening on the Pi or a second Gmail configuration for each recipient.

```bash
sudo apt install -y msmtp ca-certificates
command -v msmtp
```

The supplied program expects `/usr/bin/msmtp`. If you already have a working `~/.msmtprc` with an account named `default`, keep it, check its permissions and skip the credential setup below. Confirm that the configured sender matches the provider's authorised sending address.

### New Gmail account configuration

Use [Google's app password guidance](https://support.google.com/mail/answer/185833) if eligible. Two-step verification is required and some accounts do not offer app passwords. Do not weaken sign-in controls or put a normal account password in a script. Use a provider-supported method if app passwords are unavailable.

For a new configuration only, run in Bash. The password is entered silently and stored in a private file. Anyone with access to that file can use the credential, so a managed secret store can be preferable. Never paste it into chat or a GitHub issue.

```bash
umask 077
if [ ! -e "$HOME/.msmtprc" ]; then
    install -m 600 examples/msmtprc.example "$HOME/.msmtprc"
fi
nano "$HOME/.msmtprc"
chmod 600 "$HOME/.msmtprc"
```

Replace the example `user` and `from` addresses. The template uses SMTP submission on port 587 with STARTTLS and certificate verification. Adapt the trust bundle path and server for your distribution and provider. For the supplied `passwordeval` line, store the app password without display spaces.

```bash
secret="$HOME/.config/airtouch5/smtp-password"
if [ ! -e "$secret" ]; then
    read -r -s -p "App password: " mailsecret
    printf '\n'
    (umask 077 && printf '%s\n' "$mailsecret" > "$secret")
    unset mailsecret
fi
chmod 600 "$secret"
```

The [msmtp manual](https://marlam.de/msmtp/msmtp.html) describes alternatives to file-based credentials. Confirm that any secret retrieval command works without a desktop session.

### Personal route

Get the intended recipient's agreement. Check the correct AC/zone pair locally. Update the fields in the existing private configuration, keeping `enabled = false` while testing. Use your own private inbox for `test_address`. Use a generic sender name and check the actual received message for provider-added signatures and identifying headers.

```toml
[mail]
sender = "sender@example.invalid"
test_address = "test@example.invalid"
owner_enabled = false
owner_address = "owner@example.invalid"

[routes.personal]
enabled = false
ac_id = 0
zone_id = 1
greeting = ""
recipient = "recipient@example.invalid"
```

Replace all addresses you intend to use. The reserved `.invalid` placeholders cannot send. A greeting can be an optional first name. Leave it blank for a neutral greeting.

```bash
bin/airtouch mail personal
bin/airtouch mail personal --test
```

Preview does not call msmtp. Test delivers only to the test address, adds a test prefix and leaves production markers unchanged. Both require a completed, fully covered zone day in the daily CSV. To use another completed date, append `--date YYYY-MM-DD` with a real date.

> **Daily AC usage - 18 May 2026**
>
> Hello,
>
> Your AC zone was active for 1.5000 hours on 18 May 2026.

The personal path reads only the generated daily CSV and private configuration. It validates the date, numeric values, seconds-to-hours conversion and unique AC/zone pairs. It sends only the selected `AC_ON_h` value and date. No room label, room number, other zones, unit runtime or attachment is included. The mail service still sees sender, recipient and message metadata.

Once satisfied, set `enabled = true` for that route and enable its cron line. To send **a real message now**, use `bin/airtouch mail personal --send`. Repeat the route block with a new short key and matching cron line for each additional zone. Use one recipient per AC/zone pair. The name `owner` is reserved. Changing a recipient keeps the same pair's previous send marker. Recheck consent, zone IDs and report dates before any manual backfill.

### Optional owner report

Only the owner path attaches a full CSV. Set `owner_address` to a private authorised inbox, review `bin/airtouch mail owner` and set `owner_enabled = true` only if desired. Then run `bin/airtouch mail owner --send` or activate its cron line. Test mode is refused for this attachment. Do not use a shared list, forwarding alias or personal route as the owner destination.

### Failure behaviour

- Individual delivery is withheld when zone coverage is incomplete. A full day with known zero usage sends zero. The owner CSV can show partial data.
- A lock serialises sends. After msmtp succeeds, the program writes a marker per date and AC/zone pair, or per date for the owner. Duplicate scheduled runs skip that key.
- SMTP acceptance is not proof of inbox delivery. A crash after acceptance but before a marker is saved can cause a duplicate. Check the destination and provider before retrying a timeout.
- To stop sharing, disable the route, remove its cron line and delete obsolete private contact details. Controller reassignment requires fresh ID checks.
