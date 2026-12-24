# Contributing

Start with the offline demo. Propose changes in a small pull request with a
synthetic example, expected totals, and any impact on existing reports.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --require-hashes -r requirements.txt
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m zone_monitor demo
```

Check both midnight and loss of communication for any change to timekeeping.
Test that mail remains opt-in and only the owner receives attachments.
Keep the monitor read-only towards the controller. Describe changes to the
schema or units, include a migration plan when necessary and update examples.
Use Python 3.11-compatible syntax. Optional formatting uses Ruff with
`pyproject.toml`. Never submit real reports, configuration, mail or screenshots.

By contributing you confirm the right to make your contribution available
under the [project licence](LICENSE). See [security reporting](SECURITY.md)
before sharing a possible vulnerability.
