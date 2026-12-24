# Away Control

Home Assistant custom integration for presence, absence, vacation and occupancy simulation. Current public test candidate **0.1.0-beta.2**. Not approved for unattended production use.

## Test installation (disposable HA only)

Use Home Assistant Core 2026.12.2 or newer. In Marketplace, add https://github.com/3115a083/Away-Control as an Integration and install the latest public test release. For manual installation, copy `custom_components/away_control` into a disposable HA instance's `custom_components` directory, restart, and add Away Control in Settings → Devices & services. Open the administrator-only Away Control sidebar panel. Begin with dry run (default); configure independent profiles and review the activity log before enabling device commands. Do not install on a production home until the release gates in [verification](docs/VERIFICATION.md) are met.

The integration has no extra Python requirements, cloud calls, or network discovery. Existing person, router tracker, presence, guest/sleep and calendar entities provide evidence. Direct device actions are strictly validated; shell, broad targets, arbitrary scripts/templates and lock/garage control are deliberately not accepted. The native action editor supports a restricted subset when HA loads the selector. Actions are not silently replayed after restarts.

Published mode and occupancy/vacation binary sensors can be used as inputs to other automations, including heating automation. The admin service `away_control.set_mode` supports external triggers. No modification of an existing blueprint or integration is performed. Use **Blueprint import** on Overview or Profiles (also accessible via the Import tab). Select the configured Area Occupancy Manager automation, paste its YAML, or choose a local YAML file. Review the mapping and any unsupported fields. The imported profile is staged disabled; save it, review evidence and all actions, and test with dry run before manually disabling the old automation or enabling the new profile. Custom triggers require explicit recreation; unsupported sequences and safety conditions are not silently transferred. The original automation is never modified. All light/dark icon and logo variants ship in the integration brand directory. For updates, open Marketplace, refresh the repository if needed, choose the latest test release and restart HA. Do not remove the integration or recreate profiles. The native integration list and installed Marketplace entry use local assets after restart; uninstalled Marketplace listings depend on catalog/CDN availability. Rollback: disable Away Control device actions, unload it, restore the original automation. Verify device states manually; removal does not blindly restore devices.

- [Approved specification](docs/SPECIFICATION.md)
- [Implementation and verification](docs/VERIFICATION.md)
- [Changelog](CHANGELOG.md)
