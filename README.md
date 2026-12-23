# Away Control

Home Assistant custom integration for presence, absence, vacation and occupancy simulation. Target version **0.1.0-beta**. This branch is a development candidate, not an approved beta release.

## Development installation (disposable HA only)

Use Home Assistant Core 2026.12.2 or newer. Copy `custom_components/away_control` into a disposable HA instance's `custom_components` directory, restart, and add Away Control in Settings → Devices & services. Open the administrator-only Away Control sidebar panel. Begin with dry run (default); configure independent profiles and review the activity log before enabling device commands. Do not install on a production home until the release gates in [verification](docs/VERIFICATION.md) are met.

The integration has no extra Python requirements, cloud calls, or network discovery. Existing person, router tracker, presence, guest/sleep and calendar entities provide evidence. Direct device actions are strictly validated; shell, broad targets, arbitrary scripts/templates and lock/garage control are deliberately not accepted. The native action editor supports a restricted subset when HA loads the selector. Actions are not silently replayed after restarts.

Published mode and occupancy/vacation binary sensors can be used as inputs to other automations, including heating automation. The admin service `away_control.set_mode` supports external triggers. No modification of an existing blueprint or integration is performed. Migration requires comparing each profile and action and disabling the old automation manually only after acceptance. Rollback: disable Away Control device actions, unload it, restore the original automation. Verify device states manually; removal does not blindly restore devices.

- [Approved specification](docs/SPECIFICATION.md)
- [Implementation and verification](docs/VERIFICATION.md)
- [Changelog](CHANGELOG.md)
