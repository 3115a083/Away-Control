"""Bounded, strictly validated configuration shared by the runtime and UI."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import re
from typing import Any

MAX_PROFILES = 32
MAX_ENTITIES = 64
MAX_ACTIONS = 32
ID = re.compile(r"[a-z][a-z0-9_]{0,47}\Z")
ENTITY = re.compile(r"[a-z][a-z0-9_]*\.[a-z0-9_]+\Z")
TRACKERS = frozenset({"person", "device_tracker"})
SENSORS = frozenset({"binary_sensor", "input_boolean"})
# Direct, idempotent and individually targeted operations only.
ACTIONS = {
    "light": frozenset({"turn_on", "turn_off"}),
    "switch": frozenset({"turn_on", "turn_off"}),
    "fan": frozenset({"turn_on", "turn_off"}),
    "input_boolean": frozenset({"turn_on", "turn_off"}),
    "media_player": frozenset({"turn_off", "media_pause"}),
}


def require(ok: bool, field: str) -> None:
    if not ok:
        raise ValueError(f"Invalid {field}")


def obj(value: Any, keys: set[str], field: str) -> dict:
    require(isinstance(value, dict) and value.keys() <= keys, field)
    return value


def seq(value: Any, limit: int, field: str) -> list:
    require(isinstance(value, list) and len(value) <= limit, field)
    return value


def boolean(value: Any, field: str) -> bool:
    require(type(value) is bool, field)
    return value


def seconds(value: Any, field: str, limit: int = 86400) -> int:
    require(type(value) is int and 0 <= value <= limit, field)
    return value


def entity(value: Any, domains: frozenset[str], field: str) -> str:
    require(
        isinstance(value, str)
        and len(value) <= 255
        and ENTITY.fullmatch(value) is not None,
        field,
    )
    require(
        value.split(".")[0] in domains
        and not value.split(".")[1].startswith("away_control_")
        and value.split(".")[1] != "all",
        field,
    )
    return value


def entities(value: Any, domains: frozenset[str], field: str) -> tuple[str, ...]:
    result = tuple(entity(e, domains, field) for e in seq(value, MAX_ENTITIES, field))
    require(len(set(result)) == len(result), field)
    return result


def date(value: Any, field: str) -> datetime:
    require(isinstance(value, str) and len(value) <= 40, field)
    try:
        result = datetime.fromisoformat(value)
    except ValueError:
        raise ValueError(f"Invalid {field}") from None
    require(result.tzinfo is not None and 2000 <= result.year <= 2100, field)
    return result


@dataclass(frozen=True, slots=True)
class Condition:
    entity_id: str
    state: str

    @classmethod
    def parse(cls, raw: Any) -> Condition:
        x = obj(raw, {"entity_id", "state"}, "condition")
        target = entity(
            x.get("entity_id"),
            TRACKERS | SENSORS | frozenset(ACTIONS) | {"sensor", "lock", "cover"},
            "condition entity",
        )
        state = x.get("state")
        require(
            isinstance(state, str)
            and 0 < len(state) <= 255
            and state not in {"unknown", "unavailable"},
            "condition state",
        )
        return cls(target, state)


def conditions(raw: Any) -> tuple[Condition, ...]:
    return tuple(Condition.parse(x) for x in seq(raw, 16, "conditions"))


@dataclass(frozen=True, slots=True)
class Action:
    entity_id: str
    service: str
    delay: int
    restore: bool
    conditions: tuple[Condition, ...]

    @classmethod
    def parse(cls, raw: Any) -> Action:
        x = obj(
            raw, {"entity_id", "service", "delay", "restore", "conditions"}, "action"
        )
        target = entity(x.get("entity_id"), frozenset(ACTIONS), "action target")
        service = x.get("service")
        require(
            isinstance(service, str) and service in ACTIONS[target.split(".")[0]],
            "action service",
        )
        restore = boolean(x.get("restore", False), "restore")
        require(
            not restore
            or (
                service in {"turn_on", "turn_off"}
                and target.split(".")[0] != "media_player"
            ),
            "restore",
        )
        return cls(
            target,
            service,
            seconds(x.get("delay", 0), "delay"),
            restore,
            conditions(x.get("conditions", [])),
        )


def actions(raw: Any) -> tuple[Action, ...]:
    result = []
    for row in seq(raw, MAX_ACTIONS, "actions"):
        if isinstance(row, dict) and isinstance(row.get("entity_id"), list):
            ids = entities(row["entity_id"], frozenset(ACTIONS), "action targets")
            require(len({key.split(".")[0] for key in ids}) == 1, "target domain")
            for i, key in enumerate(ids):
                # Apply the delay once per selection, not once per device.
                result.append(
                    Action.parse(
                        {
                            **row,
                            "entity_id": key,
                            "delay": 0 if i else row.get("delay", 0),
                        }
                    )
                )
        else:
            result.append(Action.parse(row))
        require(len(result) <= 128, "expanded action limit")
    return tuple(result)


@dataclass(frozen=True, slots=True)
class Vacation:
    start: datetime
    end: datetime
    departure: bool
    early_return: bool

    @classmethod
    def parse(cls, raw: Any) -> Vacation:
        x = obj(raw, {"start", "end", "departure", "early_return"}, "vacation")
        start, end = date(x.get("start"), "start"), date(x.get("end"), "end")
        require(start < end, "vacation period")
        return cls(
            start,
            end,
            boolean(x.get("departure", True), "departure"),
            boolean(x.get("early_return", False), "early return"),
        )


@dataclass(frozen=True, slots=True)
class TimedAction:
    duration: int
    start_conditions: tuple[Condition, ...]
    end_conditions: tuple[Condition, ...]
    start_actions: tuple[Action, ...]
    end_actions: tuple[Action, ...]

    @classmethod
    def parse(cls, raw):
        x = obj(raw, set(cls.__dataclass_fields__), "timed action")
        duration = seconds(x.get("duration", 900), "timed action duration")
        require(duration > 0, "timed action duration")
        return cls(
            duration,
            conditions(x.get("start_conditions", [])),
            conditions(x.get("end_conditions", [])),
            actions(x.get("start_actions", [])),
            actions(x.get("end_actions", [])),
        )


@dataclass(frozen=True, slots=True)
class Profile:
    id: str
    name: str
    scope: str
    people: tuple[str, ...]
    sensors: tuple[str, ...]
    guards: tuple[str, ...]
    guests: tuple[str, ...]
    any_person_away: bool
    evidence_policy: str
    absence_delay: int
    inactivity_delay: int
    return_delay: int
    away_conditions: tuple[Condition, ...]
    home_conditions: tuple[Condition, ...]
    away_actions: tuple[Action, ...]
    home_actions: tuple[Action, ...]
    vacation_actions: tuple[Action, ...]
    vacation_end_actions: tuple[Action, ...]
    vacations: tuple[Vacation, ...]
    calendar: str | None
    enabled: bool
    simulation: Any
    doors: tuple[str, ...]
    door_window: int
    arrival_lock: str | None
    notifications: bool
    timed_actions: tuple[TimedAction, ...]

    @classmethod
    def parse(cls, raw: Any) -> Profile:
        x = obj(raw, set(cls.__dataclass_fields__), "profile")
        key, name, scope = x.get("id"), x.get("name"), x.get("scope", "household")
        require(isinstance(key, str) and ID.fullmatch(key) is not None, "profile id")
        require(isinstance(name, str) and 0 < len(name.strip()) <= 80, "profile name")
        require(scope in ("household", "person", "group", "area"), "scope")
        people = entities(x.get("people", []), TRACKERS, "people")
        sensors = entities(x.get("sensors", []), SENSORS, "sensors")
        guards = entities(x.get("guards", []), SENSORS, "guards")
        guests = entities(x.get("guests", []), TRACKERS, "guests")
        any_person = boolean(x.get("any_person_away", False), "any person away")
        require(
            not any_person or scope == "area", "any person away requires area scope"
        )
        policy = x.get("evidence_policy", "all")
        require(policy in ("all", "any"), "evidence policy")
        calendar = x.get("calendar")
        if calendar is not None:
            calendar = entity(calendar, frozenset({"calendar"}), "calendar")
        from .simulation import Simulation

        simulation = (
            Simulation.parse(x["simulation"])
            if x.get("simulation") is not None
            else None
        )
        require(
            simulation is None or scope == "household",
            "simulation requires household scope",
        )
        doors = entities(x.get("doors", []), frozenset({"binary_sensor"}), "doors")
        require(len(doors) in (0, 2), "door sequence requires two contacts")
        window = seconds(x.get("door_window", 30), "door window", 300)
        lock = x.get("arrival_lock")
        if lock is not None:
            lock = entity(lock, frozenset({"lock"}), "arrival lock")
        return cls(
            key,
            name,
            scope,
            people,
            sensors,
            guards,
            guests,
            any_person,
            policy,
            seconds(x.get("absence_delay", 180), "absence delay"),
            seconds(x.get("inactivity_delay", 1200), "inactivity delay"),
            seconds(x.get("return_delay", 0), "return delay"),
            conditions(x.get("away_conditions", [])),
            conditions(x.get("home_conditions", [])),
            actions(x.get("away_actions", [])),
            actions(x.get("home_actions", [])),
            actions(x.get("vacation_actions", [])),
            actions(x.get("vacation_end_actions", [])),
            tuple(
                Vacation.parse(v) for v in seq(x.get("vacations", []), 32, "vacations")
            ),
            calendar,
            boolean(x.get("enabled", True), "enabled"),
            simulation,
            doors,
            window,
            lock,
            boolean(x.get("notifications", False), "notifications"),
            tuple(
                TimedAction.parse(t)
                for t in seq(x.get("timed_actions", []), 3, "timed actions")
            ),
        )

    @property
    def all_actions(self) -> tuple[Action, ...]:
        return (
            self.away_actions
            + self.home_actions
            + self.vacation_actions
            + self.vacation_end_actions
            + tuple(
                a for t in self.timed_actions for a in t.start_actions + t.end_actions
            )
        )

    @property
    def sources(self) -> frozenset[str]:
        return frozenset(
            (
                *self.people,
                *self.sensors,
                *self.guards,
                *self.guests,
                *self.doors,
                *((self.arrival_lock,) if self.arrival_lock else ()),
                *((self.calendar,) if self.calendar else ()),
                *(c.entity_id for c in self.away_conditions + self.home_conditions),
                *(c.entity_id for a in self.all_actions for c in a.conditions),
                *(
                    c.entity_id
                    for t in self.timed_actions
                    for c in t.start_conditions + t.end_conditions
                ),
            )
        )


def parse_profiles(raw: Any) -> tuple[Profile, ...]:
    profiles = tuple(Profile.parse(p) for p in seq(raw, MAX_PROFILES, "profiles"))
    require(len({p.id for p in profiles}) == len(profiles), "duplicate profile ID")
    sources = set().union(*(p.sources for p in profiles))
    targets = {a.entity_id for p in profiles for a in p.all_actions}
    targets.update(k for p in profiles if p.simulation for k in p.simulation.lights)
    require(len(sources | targets) <= 512, "total entity limit")
    require(sum(len(p.all_actions) for p in profiles) <= 512, "total action limit")
    require(not sources & targets, "action target is also evidence source")
    return profiles
