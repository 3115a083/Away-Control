# Changelog

## 0.1.0-beta (development candidate, 2026-12-24)
- Added strict profile models, normalized evidence, independent debounce windows, event-scoped runtime, guarded action dispatch and persistent execution intent.
- Added vacation schedules/calendar/manual triggers, optional notifications, independent timed follow-ups, state-based restoration and overlapping owner protection.
- Added scheduled, random and recorder-derived simulation planning, admin API, native status entities, German/English theme-aware sidebar, HACS metadata, and current-HA test harness.
- Release withheld pending the remaining functional, security and UI acceptance gates. See docs/VERIFICATION.md.

## 0.1.0-beta.1 (public test build, 2026-12-24)

- Preserve the existing home-export-outline sidebar symbol as local light/dark integration branding.
- Home Assistant-themed responsive cards, status counters, icon navigation, profile state accents, and grouped editors.
- Visible blueprint migration in Overview, Profiles and Import: select a configured automation, paste YAML, or choose a local YAML file. Read-only validation preview maps supported Area Occupancy Manager inputs. Unsupported sequences are reported, not executed; migrated profiles are disabled until manually reviewed and enabled.
- Added parser bounds, safe YAML handling, duplicate-key rejection and administrator-only preview endpoint. No changes to the old automation.

## 0.1.1-beta (public test candidate, 2026-12-24)

- Redesigned the HA-themed panel with a native menu event, compact branded header/version, icon-first navigation, profile state tiles, evidence counts and segmented automatic/manual controls.
- Retain the approved symbol in all eight native branding filenames, with a matching versioned panel asset and light/dark variants.
- Regression test uses the real HA Marketplace archive extractor, loader and both local brand API views.
- Blueprint migration remains directly reachable, disabled by default, with preview and warnings.
- Patch version increment ensures native Marketplace recognizes updates from both previously released beta tags.
