"""Entry-scoped event-driven runtime. Actions are fail-closed and never replayed."""

from __future__ import annotations

import asyncio
from collections import defaultdict, deque
from datetime import datetime, UTC, timedelta
from zoneinfo import ZoneInfo
from typing import Any

from homeassistant.core import HomeAssistant, Context, callback
from homeassistant.helpers.event import async_call_later, async_track_state_change_event
from homeassistant.helpers.storage import Store

from .engine import Decision, Mode, Reading, boundaries, check, presence, vacation_keys
from .model import Action, Profile, parse_profiles
from .presence import Presence
from .simulation import plan


class Runtime:
    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self.version: str | None = None
        self.hass = hass
        self.store = Store(
            hass, 1, f"away_control.{entry_id}", private=True, atomic_writes=True
        )
        self.raw: list[dict] = []
        self.profiles: tuple[Profile, ...] = ()
        self.readings: dict[str, Reading] = {}
        self.index: dict[str, set[str]] = defaultdict(set)
        self.targets: dict[str, set[str]] = defaultdict(set)
        self.modes: dict[str, Mode] = {}
        self.decisions: dict[str, Decision] = {}
        self.baseline: dict[str, Mode] = {}
        self.pending: dict[str, tuple[Mode, float]] = {}
        self.timers: dict[str, Any] = {}
        self.jobs: dict[str, asyncio.Task] = {}
        self.manual: dict[str, set[str]] = defaultdict(set)
        self.snapshots: dict[str, dict[str, tuple[str, str]]] = defaultdict(dict)
        self.external: dict[str, Presence] = {}
        self.door_events: dict[str, tuple[str, float]] = {}
        self.manual_vacation: set[str] = set()
        self.calendar_cancelled: set[str] = set()
        self.vacation_status: dict[str, bool] = {}
        self.started_periods: dict[str, set[str]] = defaultdict(set)
        self.departed_periods: dict[str, set[str]] = defaultdict(set)
        self.ended_periods: dict[str, set[str]] = defaultdict(set)
        self.callbacks: set = set()
        self.log: deque = deque(maxlen=100)
        self.contexts: deque = deque(maxlen=256)
        self.sim_timers: dict[str, Any] = {}
        self.followups: dict[str, float] = {}
        self.followup_timers: dict[str, Any] = {}
        self.followup_jobs: set[asyncio.Task] = set()
        self.sim_jobs: dict[str, asyncio.Task] = {}
        self.history: dict[str, tuple[int, ...]] = {}
        self.sim_seen: dict[str, set[tuple]] = defaultdict(set)
        self.target_locks: dict[str, asyncio.Lock] = {}
        self.save_lock = asyncio.Lock()
        self.config_lock = asyncio.Lock()
        self.unsubscribe = None
        self.closed = False
        self.reconfiguring = False
        self.dry_run = True
        self.revision = 0
        self.last_execution: dict[str, Any] | None = None
        self.execution_lock = asyncio.Lock()
        self.active_dispatch: dict[str, dict] = {}

    async def load(self) -> None:
        data = await self.store.async_load() or {}
        self.raw = data.get("profiles", [])
        self.profiles = parse_profiles(self.raw)
        self.dry_run = data.get("dry_run", True) is not False
        self.revision = data.get("revision", 0)
        self.last_execution = data.get("last_execution")
        self.manual_vacation = set(data.get("manual_vacation", [])) & {
            p.id for p in self.profiles
        }
        self.calendar_cancelled = set(data.get("calendar_cancelled", [])) & {
            p.id for p in self.profiles
        }
        for pid, keys in data.get("ended_periods", {}).items():
            self.ended_periods[pid] = set(keys)
        self.active_dispatch = data.get("active_dispatch", {})
        if self.active_dispatch:
            self.record("interrupted_action")
            self.active_dispatch.clear()
        if self.last_execution and self.last_execution.get("status") == "dispatching":
            self.record("interrupted_action", self.last_execution.get("profile", ""))
        for pid, keys in data.get("started_periods", {}).items():
            self.started_periods[pid] = set(keys)
        for pid, keys in data.get("departed_periods", {}).items():
            self.departed_periods[pid] = set(keys)
        self.followups = data.get("followups", {})
        self.subscribe()
        for p in self.profiles:
            for i, t in enumerate(p.timed_actions):
                key = f"{p.id}:{i}"
                if key in self.followups:
                    if self.followups[key] > datetime.now(UTC).timestamp():
                        self.schedule_followup(p, i)
                    else:
                        self.followups.pop(key)
                        self.record("expired_followup", p.id)
        await self.persist()
        for p in self.profiles:
            await self.refresh_history(p)

    async def persist(self) -> None:
        async with self.save_lock:
            await self.store.async_save(
                {
                    "profiles": self.raw,
                    "dry_run": self.dry_run,
                    "revision": self.revision,
                    "last_execution": self.last_execution,
                    "active_dispatch": self.active_dispatch,
                    "followups": self.followups,
                    "departed_periods": {
                        k: sorted(v) for k, v in self.departed_periods.items() if v
                    },
                    "started_periods": {
                        k: sorted(v) for k, v in self.started_periods.items() if v
                    },
                    "manual_vacation": sorted(self.manual_vacation),
                    "calendar_cancelled": sorted(self.calendar_cancelled),
                    "ended_periods": {
                        k: sorted(v) for k, v in self.ended_periods.items() if v
                    },
                }
            )

    @callback
    def record(self, reason: str, profile: str = "", target: str = "") -> None:
        self.log.append(
            {
                "time": datetime.now(UTC).isoformat(),
                "reason": reason,
                "profile": profile,
                "target": target,
            }
        )
        self.publish()

    @callback
    def publish(self) -> None:
        for listener in tuple(self.callbacks):
            listener()

    def snapshot(self) -> dict:
        return {
            "version": self.version,
            "profiles": self.raw,
            "dry_run": self.dry_run,
            "revision": self.revision,
            "status": {
                p.id: {
                    "mode": self.modes.get(p.id, Mode.UNKNOWN),
                    "vacation": self.vacation_status.get(p.id, False),
                    "reason": self.decisions.get(
                        p.id, Decision(Presence.UNKNOWN, "initializing")
                    ).reason,
                    "pending": self.pending.get(p.id),
                    "manual_mode": self.external.get(p.id),
                }
                for p in self.profiles
            },
            "activity": list(self.log),
            "simulation": {
                p.id: self.sim_preview(p) for p in self.profiles if p.simulation
            },
        }

    @callback
    def subscribe(self) -> None:
        self.index.clear()
        self.targets.clear()
        for p in self.profiles:
            if not p.enabled:
                continue
            for k in p.sources:
                self.index[k].add(p.id)
            for a in p.all_actions:
                self.targets[a.entity_id].add(p.id)
            if p.simulation:
                for key in p.simulation.lights:
                    self.targets[key].add(p.id)
        keys = set(self.index) | set(self.targets)
        self.readings.clear()
        for k in keys:
            if (s := self.hass.states.get(k)) is not None:
                self.readings[k] = Reading(s.state, s.last_changed.timestamp())
        if keys:
            self.unsubscribe = async_track_state_change_event(
                self.hass, keys, self.on_change
            )
        for p in self.profiles:
            self.evaluate(p)

    @callback
    def on_change(self, event) -> None:
        if self.closed:
            return
        k = event.data["entity_id"]
        old, new = event.data["old_state"], event.data["new_state"]
        if new is None:
            self.readings.pop(k, None)
        else:
            self.readings[k] = Reading(new.state, new.last_changed.timestamp())
        if (
            old is not None
            and new is not None
            and old.state == new.state
            and old.attributes == new.attributes
        ):
            return
        if k in self.targets and (
            new is None
            or new.context.id not in self.contexts
            and new.context.parent_id not in self.contexts
        ):
            for pid in self.targets[k]:
                self.manual[pid].add(k)
        for p in self.profiles:
            if p.id in self.index.get(k, ()):
                if k in p.people or k in p.sensors or k in p.guards or k in p.guests:
                    self.external.pop(p.id, None)
                if new is not None and (old is None or old.state != new.state):
                    if k == p.arrival_lock and new.state == "unlocked":
                        self.external[p.id] = Presence.HOME
                    if k in p.doors and new.state == "on":
                        timestamp = datetime.now(UTC).timestamp()
                        prior = self.door_events.pop(p.id, None)
                        if (
                            prior
                            and prior[0] != k
                            and timestamp - prior[1] <= p.door_window
                        ):
                            self.external[p.id] = (
                                Presence.AWAY if k == p.doors[1] else Presence.HOME
                            )
                        else:
                            self.door_events[p.id] = (k, timestamp)
                self.evaluate(p)

    @callback
    def evaluate(self, p: Profile) -> None:
        if self.closed or self.reconfiguring:
            return
        if timer := self.timers.pop(p.id, None):
            timer()
        now = datetime.now(UTC)
        timestamp = now.timestamp()
        decision = (
            presence(p, self.readings, timestamp, self.external.get(p.id))
            if p.enabled
            else Decision(Presence.UNKNOWN, "disabled")
        )
        old_decision = self.decisions.get(p.id)
        self.decisions[p.id] = decision
        deadlines = boundaries(p, now)
        if decision.deadline is not None:
            deadlines.append(decision.deadline)
        active = set(vacation_keys(p, now))
        self.ended_periods[p.id].intersection_update(active)
        self.started_periods[p.id].intersection_update(active)
        self.departed_periods[p.id].intersection_update(active)
        old_vacation = self.vacation_status.get(p.id)
        if (
            p.calendar
            and self.readings.get(p.calendar, Reading("unknown", 0)).state == "off"
            and p.id in self.calendar_cancelled
        ):
            self.calendar_cancelled.discard(p.id)
            self.hass.async_create_task(self.persist())
        vacation = p.id in self.manual_vacation or bool(
            p.calendar
            and p.id not in self.calendar_cancelled
            and self.readings.get(p.calendar, Reading("unknown", 0)).state == "on"
            and decision.presence == Presence.AWAY
        )
        for v in p.vacations:
            key = v.start.isoformat()
            if key not in active or key in self.ended_periods[p.id]:
                continue
            if (
                v.early_return
                and key in self.departed_periods[p.id]
                and decision.presence == Presence.HOME
            ):
                self.ended_periods[p.id].add(key)
                self.hass.async_create_task(self.persist())
                continue
            if (
                decision.presence == Presence.AWAY
                and key not in self.departed_periods[p.id]
            ):
                self.departed_periods[p.id].add(key)
                self.hass.async_create_task(self.persist())
            if (
                not v.departure
                or decision.presence == Presence.AWAY
                or key in self.started_periods[p.id]
            ):
                vacation = True
                if key not in self.started_periods[p.id]:
                    self.started_periods[p.id].add(key)
                    self.hass.async_create_task(self.persist())
        self.vacation_status[p.id] = bool(vacation and p.enabled)
        desired = Mode(decision.presence)
        if vacation and p.enabled and decision.presence == Presence.AWAY:
            desired = Mode.VACATION
        previous = self.baseline.get(p.id)
        if (
            desired == Mode.HOME
            and previous not in (None, Mode.HOME)
            and p.return_delay
        ):
            candidate = self.pending.get(p.id)
            due = (
                candidate[1]
                if candidate and candidate[0] == desired
                else timestamp + p.return_delay
            )
            if due > timestamp:
                self.pending[p.id] = (desired, due)
                deadlines.append(due)
                desired = Mode.UNKNOWN
            else:
                self.pending.pop(p.id, None)
        else:
            self.pending.pop(p.id, None)
        old_mode = self.modes.get(p.id)
        self.modes[p.id] = desired
        if desired == Mode.UNKNOWN:
            self.cancel_job(p.id)
        elif previous is None:
            # Cold start/reconfiguration learns baseline without dispatching.
            self.baseline[p.id] = desired
        elif previous != desired:
            self.baseline[p.id] = desired
            self.cancel_job(p.id)
            for target in self.manual[p.id]:
                self.snapshots[p.id].pop(target, None)
            self.manual[p.id].clear()
            self.record("transition", p.id)
            self.jobs[p.id] = self.hass.async_create_task(
                self.run_transition(p, previous, desired)
            )
        if deadlines:

            @callback
            def wake(_):
                self.evaluate(p)

            self.timers[p.id] = async_call_later(
                self.hass, max(0.01, min(deadlines) - timestamp), wake
            )
        if (
            old_mode != desired
            or old_decision != decision
            or old_vacation != self.vacation_status[p.id]
        ):
            self.publish()
        self.schedule_sim(p)

    @callback
    def cancel_job(self, pid: str) -> None:
        if job := self.jobs.get(pid):
            if not job.done():
                job.cancel()

    def fresh(self, p: Profile):
        return {
            key: Reading(state.state, state.last_changed.timestamp())
            for key in p.sources
            if (state := self.hass.states.get(key)) is not None
        }

    def protected(self, p: Profile, action: Action) -> bool:
        # Read current evidence, not just delayed published mode, before each dispatch.
        for other in self.profiles:
            if (
                other.id == p.id
                or not other.enabled
                or other.id not in self.targets.get(action.entity_id, ())
            ):
                continue
            if (
                presence(
                    other,
                    self.fresh(other),
                    datetime.now(UTC).timestamp(),
                    self.external.get(other.id),
                ).presence
                != Presence.AWAY
            ):
                return True
            # Contradictory commands are blocked for both owners, regardless of IDs.
            other_actions = other.away_actions + (
                other.vacation_actions
                if self.modes.get(other.id) == Mode.VACATION
                else ()
            )
            if any(
                a.entity_id == action.entity_id and a.service != action.service
                for a in other_actions
            ):
                return True
        return False

    def allowed(self, p: Profile, mode: Mode, action: Action) -> bool:
        if (
            self.closed
            or self.reconfiguring
            or self.modes.get(p.id) != mode
            or action.entity_id in self.manual[p.id]
        ):
            return False
        readings = self.fresh(p)
        current = presence(
            p, readings, datetime.now(UTC).timestamp(), self.external.get(p.id)
        ).presence
        if mode in (Mode.AWAY, Mode.VACATION):
            if current != Presence.AWAY or self.protected(p, action):
                return False
        elif current != Presence.HOME or not check(p.home_conditions, readings):
            return False
        return check(action.conditions, readings)

    async def dispatch(self, p: Profile, mode: Mode, action: Action) -> bool:
        if action.delay:
            await asyncio.sleep(action.delay)
        target = action.entity_id
        async with self.target_locks.setdefault(target, asyncio.Lock()):
            if not self.allowed(p, mode, action):
                self.record("blocked", p.id, target)
                return False
            if self.dry_run:
                self.record("dry_run", p.id, target)
                return True
            current = self.hass.states.get(target)
            domain = target.split(".")[0]
            if (
                current is None
                or current.state in ("unknown", "unavailable")
                or not self.hass.services.has_service(domain, action.service)
            ):
                self.record("unavailable_target", p.id, target)
                return False
            if action.service in (
                "turn_on",
                "turn_off",
            ) and current.state == action.service.removeprefix("turn_"):
                self.record("already_in_state", p.id, target)
                return False
            context = Context()
            self.contexts.append(context.id)
            self.last_execution = {
                "profile": p.id,
                "id": context.id,
                "status": "dispatching",
            }
            self.active_dispatch[target] = self.last_execution
            # Persist the intent before sending the command; never replay an interrupted call.
            await self.persist()
            if not self.allowed(p, mode, action):
                self.last_execution = {
                    "profile": p.id,
                    "id": context.id,
                    "status": "blocked",
                }
                self.active_dispatch.pop(target, None)
                await self.persist()
                return False
            try:
                async with asyncio.timeout(15):
                    await self.hass.services.async_call(
                        domain,
                        action.service,
                        {"entity_id": target},
                        blocking=True,
                        context=context,
                    )
            except Exception:
                self.record("action_failed", p.id, target)
                self.last_execution = {
                    "profile": p.id,
                    "id": context.id,
                    "status": "failed",
                }
                self.active_dispatch.pop(target, None)
                await self.persist()
                return False
            self.active_dispatch.pop(target, None)
            self.last_execution = {"profile": p.id, "id": context.id, "status": "sent"}
            if action.restore and mode != Mode.HOME and current.state in ("on", "off"):
                self.snapshots[p.id].setdefault(
                    target,
                    (current.state, "on" if action.service == "turn_on" else "off"),
                )
            self.record("action_sent", p.id, target)
            await self.persist()
            return True

    async def run_transition(self, p: Profile, previous: Mode, mode: Mode) -> None:
        try:
            if p.notifications and not self.dry_run:
                from homeassistant.components.persistent_notification import (
                    async_create,
                )

                async_create(
                    self.hass,
                    f"{previous} → {mode}",
                    title=f"Away Control: {p.name}",
                    notification_id=f"away_control_{p.id}",
                )
            if previous == Mode.VACATION and mode != Mode.VACATION:
                for action in p.vacation_end_actions:
                    await self.dispatch(p, mode, action)
            if mode == Mode.HOME:
                for i, timed in enumerate(p.timed_actions):
                    if check(timed.start_conditions, self.fresh(p)):
                        task = self.hass.async_create_task(self.start_followup(p, i))
                        self.followup_jobs.add(task)
                        task.add_done_callback(self.followup_jobs.discard)
                for target, (state, expected) in self.snapshots.pop(p.id, {}).items():
                    # No restoration if another absent owner still holds a target or state changed.
                    if any(
                        pid != p.id
                        and self.modes.get(pid)
                        in (Mode.AWAY, Mode.VACATION, Mode.UNKNOWN)
                        for pid in self.targets[target]
                    ):
                        continue
                    observed = self.hass.states.get(target)
                    if observed is not None and observed.state == expected:
                        await self.dispatch(
                            p, mode, Action(target, f"turn_{state}", 0, False, ())
                        )
                selected = p.home_actions
            elif mode == Mode.VACATION:
                selected = (
                    p.away_actions if previous == Mode.HOME else ()
                ) + p.vacation_actions
            else:
                selected = p.away_actions if previous != Mode.VACATION else ()
            for action in selected:
                await self.dispatch(p, mode, action)
        except asyncio.CancelledError:
            raise
        except Exception:
            self.record("transition_failed", p.id)

    async def configure(self, raw: list, dry_run: bool, revision: int) -> None:
        profiles = parse_profiles(raw)
        if type(dry_run) is not bool or type(revision) is not int:
            raise ValueError("Invalid settings")
        async with self.config_lock:
            if self.closed or revision != self.revision:
                raise ValueError("Configuration changed; reload")
            # Appending a disabled wizard draft must not cancel other profiles'
            # delayed actions, vacations, manual overrides or restoration snapshots.
            if (
                len(profiles) == len(self.profiles) + 1
                and not profiles[-1].enabled
                and profiles[:-1] == self.profiles
                and dry_run == self.dry_run
            ):
                old_raw, old_profiles = self.raw, self.profiles
                self.raw, self.profiles = raw, profiles
                self.revision += 1
                try:
                    await self.persist()
                except Exception:
                    self.raw, self.profiles = old_raw, old_profiles
                    self.revision -= 1
                    raise
                self.decisions[profiles[-1].id] = Decision(Presence.UNKNOWN, "disabled")
                self.modes[profiles[-1].id] = Mode.UNKNOWN
                self.publish()
                return
            self.reconfiguring = True
            await self.stop_listeners()
            old = (self.raw, self.profiles, self.dry_run, self.revision)
            self.raw, self.profiles, self.dry_run = raw, profiles, dry_run
            self.revision += 1
            self.baseline.clear()
            self.modes.clear()
            self.pending.clear()
            self.decisions.clear()
            self.manual.clear()
            self.snapshots.clear()
            self.external.clear()
            self.manual_vacation.clear()
            self.calendar_cancelled.clear()
            self.ended_periods.clear()
            self.started_periods.clear()
            self.departed_periods.clear()
            self.vacation_status.clear()
            self.followups.clear()
            # Do not subscribe to a new actionable configuration if storage fails.
            try:
                await self.persist()
            except Exception:
                self.raw, self.profiles, self.dry_run, self.revision = old
                self.dry_run = True
                self.record("storage_failure")
                raise
            finally:
                self.reconfiguring = False
                self.subscribe()
            for p in self.profiles:
                await self.refresh_history(p)
            self.publish()

    async def stop_listeners(self) -> None:
        if self.unsubscribe:
            self.unsubscribe()
            self.unsubscribe = None
        for timer in self.timers.values():
            timer()
        self.timers.clear()
        for timer in self.sim_timers.values():
            timer()
        self.sim_timers.clear()
        for timer in self.followup_timers.values():
            timer()
        self.followup_timers.clear()
        jobs = (
            tuple(self.jobs.values())
            + tuple(self.sim_jobs.values())
            + tuple(self.followup_jobs)
        )
        for job in jobs:
            job.cancel()
        await asyncio.gather(*jobs, return_exceptions=True)
        self.jobs.clear()
        self.sim_jobs.clear()
        self.followup_jobs.clear()

    async def start_followup(self, p: Profile, i: int):
        timed = p.timed_actions[i]
        key = f"{p.id}:{i}"
        if self.modes.get(p.id) != Mode.HOME or self.reconfiguring:
            return
        self.followups[key] = datetime.now(UTC).timestamp() + timed.duration
        await self.persist()
        self.schedule_followup(p, i)
        for action in timed.start_actions:
            await self.dispatch(p, Mode.HOME, action)

    @callback
    def schedule_followup(self, p: Profile, i: int):
        key = f"{p.id}:{i}"
        if timer := self.followup_timers.pop(key, None):
            timer()

        @callback
        def due(_):
            self.followup_timers.pop(key, None)
            task = self.hass.async_create_task(self.run_followup(p, i))
            self.followup_jobs.add(task)
            task.add_done_callback(self.followup_jobs.discard)

        self.followup_timers[key] = async_call_later(
            self.hass,
            max(0.01, self.followups[key] - datetime.now(UTC).timestamp()),
            due,
        )

    async def run_followup(self, p: Profile, i: int):
        key = f"{p.id}:{i}"
        if self.followups.pop(key, None) is None:
            return
        await self.persist()
        timed = p.timed_actions[i]
        if self.modes.get(p.id) != Mode.HOME or not check(
            timed.end_conditions, self.fresh(p)
        ):
            self.record("followup_blocked", p.id)
            return
        for action in timed.end_actions:
            await self.dispatch(p, Mode.HOME, action)

    def sim_preview(self, p: Profile):
        if p.simulation is None:
            return []
        tz = ZoneInfo(self.hass.config.time_zone)
        today = datetime.now(tz).date()
        return plan(p.simulation, today, tz, self.history.get(p.id, ()))

    @callback
    def schedule_sim(self, p: Profile):
        if timer := self.sim_timers.pop(p.id, None):
            timer()
        if (
            p.simulation is None
            or not p.enabled
            or self.modes.get(p.id) not in (Mode.AWAY, Mode.VACATION)
        ):
            if job := self.sim_jobs.get(p.id):
                job.cancel()
            return
        tz = ZoneInfo(self.hass.config.time_zone)
        now = datetime.now(tz)
        rows = self.sim_preview(p) + plan(
            p.simulation, now.date() + timedelta(days=1), tz, self.history.get(p.id, ())
        )
        self.sim_seen[p.id] = {
            row for row in self.sim_seen[p.id] if row[1] > now.timestamp() - 86400
        }
        eligible = [
            row
            for row in rows
            if row[0] >= now.timestamp() and row not in self.sim_seen[p.id]
        ]
        if not eligible:
            return
        row = min(eligible)

        @callback
        def start(_):
            self.sim_seen[p.id].add(row)
            if self.modes.get(p.id) in (Mode.AWAY, Mode.VACATION):
                if p.id not in self.sim_jobs or self.sim_jobs[p.id].done():
                    self.sim_jobs[p.id] = self.hass.async_create_task(
                        self.simulate(p, row)
                    )
            self.schedule_sim(p)

        self.sim_timers[p.id] = async_call_later(
            self.hass, max(0.01, row[0] - now.timestamp()), start
        )

    async def simulate(self, p: Profile, row):
        _, end, target = row
        observed = self.hass.states.get(target)
        if observed is None or observed.state != "off":
            return
        mode = self.modes[p.id]
        on = Action(target, "turn_on", 0, False, ())
        if not self.allowed(p, mode, on):
            return
        if not await self.dispatch(p, mode, on):
            return
        await asyncio.sleep(max(0, end - datetime.now(UTC).timestamp()))
        # Never turn off a light after occupancy returns or a manual change.
        if self.modes.get(p.id) == mode:
            await self.dispatch(p, mode, Action(target, "turn_off", 0, False, ()))

    async def refresh_history(self, p: Profile):
        if not p.simulation or p.simulation.method != "historical":
            return
        from homeassistant.components.recorder import get_instance, history

        if (
            not self.hass.config.components
            or "recorder" not in self.hass.config.components
        ):
            self.record("recorder_unavailable", p.id)
            return
        tz = ZoneInfo(self.hass.config.time_zone)
        now = datetime.now(UTC)

        # Read one prior day, at most eight explicitly selected lights.
        def read():
            result = history.get_significant_states(
                self.hass,
                now - timedelta(days=1),
                now,
                list(p.simulation.lights[:8]),
                include_start_time_state=False,
            )
            return tuple(
                sorted(
                    {
                        state.last_changed.astimezone(tz).hour * 60
                        + state.last_changed.astimezone(tz).minute
                        for states in result.values()
                        for state in states[:1000]
                        if state.state == "on"
                    }
                )
            )[:1440]

        try:
            self.history[p.id] = await get_instance(self.hass).async_add_executor_job(
                read
            )
        except Exception:
            self.record("recorder_unavailable", p.id)
        self.schedule_sim(p)

    async def close(self) -> None:
        self.closed = True
        await self.stop_listeners()
        self.callbacks.clear()
