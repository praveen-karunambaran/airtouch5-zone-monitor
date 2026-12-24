# Attribution and limitations

Required Notice: Copyright (c) 2026 Praveen Karunambaran

This independent project is available for noncommercial use under the
[PolyForm Noncommercial License 1.0.0](https://polyformproject.org/licenses/noncommercial/1.0.0).
Review the permitted purposes in that licence. Obtain separate permission from
the rights holder for commercial use outside those terms.

The material is provided as is. To the extent permitted by law, the author
makes no warranty of accuracy, completeness, fitness, compatibility, security,
availability or error-free operation. To that same extent, the author disclaims
liability for errors, omissions, incomplete instructions, lost data, missed or
incorrect reports, costs, downtime or other loss arising from use of this
software and documentation. No statement excludes rights or responsibilities
that applicable law does not allow anyone to exclude.

Check the instructions against your equipment. Keep independent backups and
verify readings before relying on them. This is an educational monitoring tool.
Do not use its output for invoicing, charging occupants, cost allocation,
contractual settlements, regulated metering, safety decisions or automatic control.

## Third-party work

AirTouch and Polyaire names identify compatible equipment. Raspberry Pi and
other product names belong to their respective owners. No affiliation, approval
or endorsement is claimed.

The controller integration uses [pyairtouch](https://github.com/TheNoctambulist/pyairtouch)
by TheNoctambulist (MIT). Thank you to its maintainers. It pulls in
[ifaddr](https://pypi.org/project/ifaddr/) and
[typing-extensions](https://pypi.org/project/typing-extensions/).
The runtime uses [Python](https://www.python.org/) and [SQLite](https://sqlite.org/).
Optional external tools include [msmtp](https://marlam.de/msmtp/) and
[rclone](https://rclone.org/). Dependencies install separately under their own terms.
No vendor firmware or protocol library is bundled.
