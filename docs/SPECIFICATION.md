# Away Control 0.1.0-beta
Development specification, 2026-12-23. Not a release.

## Approved scope
Independent household, person, group and area profiles. Combine people and local presence freely. Configurable absence/return delays, guest and sleep protection, external triggers. Guests may be detected from existing router/device tracker entities (no network scanning). Optional notifications, disabled by default.
Vacation for household, persons or groups: manual, calendar, external actions, scheduled start/end, optional actual departure and early return. Multiple planned periods. Independent entry/exit actions.
Simulation: scheduled, randomized and historical recorder-based, explicit safe device allowlist, quiet hours, bounded durations, preview, suspend on occupancy.
Simple device actions plus native HA action editor, per-action delays/conditions and optional per-device restoration. Respect manual changes until next relevant profile transition. Resolve overlapping ownership before restoration. Safety and occupancy protection override conflicting commands.
Native responsive sidebar panel, HA themes, German/English: overview, profiles, presence, vacation, simulation, activity, settings. Dry run, explanations, bounded history, optional lightweight blueprint import.
## Architecture
Entry-scoped runtime, event subscriptions, cancellable deadlines, versioned storage, no extra database or cloud. Persist plans and reconcile after restart without replaying unsafe actions. Unknown evidence blocks automatic vacancy. Validate immediately before dispatch. Do not retry non-idempotent actions blindly.
## Acceptance
Compare Area Occupancy Manager blueprint including custom triggers, sleep/guest guards and reconciliation. Test overlap, restart, sensor failure, DST, calendar cancellation, manual overrides, unload, permissions and simulation safety. Verify actual HA minimum/current compatibility and HACS packaging before release. No production deployment or main merge until verified.

## User revision, 2026-12-25

Retire blueprint import. Provide optional, skippable onboarding with people, sensors, guest detection, areas, entity groups, suggested actions, return behavior and review. Keep existing profiles, show a single profile editor at a time and remove duplicate selector captions. Support targeted native actions for areas, devices and groups through individual target preview.
