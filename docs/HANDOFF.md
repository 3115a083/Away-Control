# Away Control implementation handoff
Date: 2026-12-23. Target: 0.1.0-beta.
Repository: 3115a083/Away-Control. Branch: develop/away-control. Last initial implementation commit: a7faf4380070c2c96a0f25b0400461cfe326ed15.
Read docs/SPECIFICATION.md first. It records approved scope. No further product workshop needed unless a material unresolved decision blocks implementation.
## Starting point
presence.py and tests/test_presence.py exist. Tests have not been run. No installable integration, manifest, frontend or release yet. Main and production HA unchanged. Review existing code rather than assuming it is correct.
## Required source review
Read 3115a083/promptguides common, audit, HA profile and applicable integration, security, accessibility, verification skills and linked references. Create/register project record according to project-start rules. Inspect current repo HEAD, PRs, branch protection, CI and dependencies; document unknowns. Read full Area Occupancy Manager blueprint and tests in 3115a083/ha-blueprints/blueprints/automation/occupancy and verify it is the intended predecessor. Inspect existing Smart Heating Control, HAIR and Wash Data UI implementations if accessible; do not invent their design. Use native HA theme and selectors.
## Build order
1. Establish manifest, config flow, translations, typed models, entry-scoped runtime, storage migrations and test harness. Review supported HA versions.
2. Implement shared event-driven presence evaluation with explicit normalized tracker states, sensor/guest/sleep guards, configurable evidence rules and cancellable absence/return deadlines. Independent household/person/group/area profiles. Router guest tracking via existing entities, no scanner.
3. Implement profile state machine, action scheduling, native HA action sequences and simple editor, conflict resolution per target, manual overrides until relevant transition, optional safe restoration. Recheck guards before dispatch. Unknown evidence blocks automatic vacancy. Avoid blind retries; persist execution identity and reconcile interrupted work conservatively.
4. Implement vacation schedules for household/person/group, manual/external/calendar triggers, actual departure gate, optional early return, multiple periods, timezone/DST and restart handling. Distinguish personal vacation from household vacancy.
5. Implement scheduled, random and historical simulation with explicit safe allowlist, bounded durations, quiet hours, occupancy suspension and preview. Recorder access optional and bounded; no extra DB.
6. Implement native sidebar panel: overview, profiles, presence, vacation, simulation, activity, settings. Responsive, theme-aware, accessible, German/English. Native selectors and action editor; admin-authorized configuration endpoints, validate payloads, no unsafe HTML. Optional notifications off by default. Dry run and reason display.
7. Expose native HA entities and actions; support Smart Heating Control via published state. Lightweight optional blueprint import only if maintainable; preview mapping, never silently disable old automation. Document migration and rollback.
8. Add HACS metadata, docs, screenshots from actual UI, changelog, CI, packaging. No unnecessary dependencies. Use version 0.1.0-beta consistently.
## Release gates
Run unit and real HA integration tests against supported minimum and current security-fixed HA. Cover all/any evidence, missing states, guest network flaps, overlapping profiles, manual overrides, action cancellation/races, restart during pending/active actions, partial failures, DST/calendar changes, early return, simulation safety, permissions, unload/reload cleanup and blueprint parity. Test frontend mobile/desktop dark/light and keyboard access. Run lint, type checks, dependency/security review, HACS validation and inspect actual package. Record results, not just planned tests. No production deployment. Do not bypass branch protection or self-approve. Merge/release only after successful gates and applicable authorization.
## Performance
Subscribe only to configured sources, index profiles by entity, evaluate affected profiles only, use one-shot deadlines, bound logs and history reads, avoid global polling and per-device background loops. Entity properties must not block. Clean up all listeners/timers/tasks.
## Known limitations
Initial code is only a pure evaluator. No actual HA runtime or tests verified yet. Repo protection and compatibility not yet verified. No complete implementation exists. Finish full agreed scope before presenting beta as ready.
