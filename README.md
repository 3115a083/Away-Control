# Away Control

Home Assistant custom integration for presence, absence, vacation and occupancy simulation. Current public test candidate **0.1.2-beta**. Not approved for unattended production use.

## Test installation (disposable HA only)

Use Home Assistant Core 2026.12.2 or newer. In Marketplace, add https://github.com/3115a083/Away-Control as an Integration and install the latest public test release. For manual installation, copy `custom_components/away_control` into a disposable HA instance's `custom_components` directory, restart, and add Away Control in Settings → Devices & services. Open the administrator-only Away Control sidebar panel. Begin with dry run (default); configure independent profiles and review the activity log before enabling device commands. Do not install on a production home until the release gates in [verification](docs/VERIFICATION.md) are met.

The integration has no extra Python requirements, cloud calls, or network discovery. Existing person, router tracker, presence, guest/sleep and calendar entities provide evidence. Direct device actions are strictly validated; shell, broad targets, arbitrary scripts/templates and lock/garage control are deliberately not accepted. The native action editor supports a restricted subset when HA loads the selector. Actions are not silently replayed after restarts.

Published mode and occupancy/vacation binary sensors can be used as inputs to other automations, including heating automation. The admin service `away_control.set_mode` supports external triggers. No modification of an existing blueprint or integration is performed. Open **Profiles → Setup assistant** to add a profile. With no profiles, the assistant starts automatically unless skipped in this browser. Skip leaves the configuration untouched. Previously saved profiles remain editable, including profiles created through the retired blueprint importer.

## Guided setup

1. Name the profile and select household, person, group or area.
2. Select people or device trackers and optional occupancy sensors. Leave both empty for manual control. Adjust waiting times if needed.
3. Choose guest/sleep helpers, sensors or guest trackers. Unknown evidence blocks automatic vacancy.
4. Choose away actions. For all kitchen lights, add an action, select Lights, Turn off and the Kitchen area. Preview and apply the actual targets. All lights off across the home requires a separate explicit selection.
5. Configure return actions, optional on/off restoration and notifications.
6. Review and save the profile disabled. Enable it from Profiles after checking the global dry run setting.

Profiles show one editor at a time. Presence, protection, actions, delays, door detection and timed actions have separate sections. The HA action editor appends supported actions after preview. Select multiple entities, groups, areas or devices. New selections are resolved once to a fixed list of up to 64 entities per action. Select again after membership changes. Area selection excludes groups to avoid acting outside the selected area. Explicit groups include matching members across rooms. The integration checks conditions, manual changes and ownership per entity. Delays apply once per selection. Existing single-target actions remain readable. Earlier releases cannot read multi-target lists, so back up before updating and restore the matching configuration when downgrading.

All light/dark icon and logo variants ship in the integration brand directory. For updates, open Marketplace, refresh the repository if needed, choose the latest test release and restart HA. Do not remove the integration or recreate profiles. The native integration list and installed Marketplace entry use local assets after restart; uninstalled Marketplace listings depend on catalog/CDN availability. Rollback: disable Away Control device actions, unload it, restore the original automation. Verify device states manually; removal does not blindly restore devices.

- [Approved specification](docs/SPECIFICATION.md)
- [Implementation and verification](docs/VERIFICATION.md)
- [Changelog](CHANGELOG.md)
