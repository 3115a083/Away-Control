"""Pure profile decisions. No I/O, timers or Home Assistant imports."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Mapping

from .model import Condition, Profile
from .presence import Presence, evaluate_presence


@dataclass(frozen=True, slots=True)
class Reading:
    state: str
    since: float


class Mode(StrEnum):
    UNKNOWN = "unknown"
    HOME = "home"
    AWAY = "away"
    VACATION = "vacation"


@dataclass(frozen=True, slots=True)
class Decision:
    presence: Presence
    reason: str
    deadline: float | None = None


def tracker(value: str | None) -> str | None:
    """HA GPS named zones count as away; missing or invalid values do not."""
    if not value or value in {"unknown", "unavailable", "none"}:
        return None
    return "home" if value == "home" else "not_home"


def check(conditions: tuple[Condition, ...], readings: Mapping[str, Reading]) -> bool:
    return all(
        (r := readings.get(c.entity_id)) is not None and r.state == c.state
        for c in conditions
    )


def presence(
    profile: Profile,
    readings: Mapping[str, Reading],
    now: float,
    external: Presence | None = None,
) -> Decision:
    def raw(key: str) -> str | None:
        r = readings.get(key)
        return r.state if r else None

    people = [tracker(raw(k)) for k in profile.people]
    sensors = [raw(k) for k in profile.sensors]
    guards = [raw(k) for k in profile.guards]
    guards += [
        {"home": "on", "not_home": "off"}.get(tracker(raw(k))) for k in profile.guests
    ]
    result = evaluate_presence(
        people, sensors, guards, any_person_away=profile.any_person_away
    )
    if external == Presence.HOME:
        return Decision(Presence.HOME, "external_arrival")
    if result == Presence.HOME:
        return Decision(result, "occupied")
    if result == Presence.UNKNOWN:
        # External vacancy can establish evidence only if no source is configured,
        # and every configured guard is explicitly clear.
        if not (
            external == Presence.AWAY
            and not people
            and not sensors
            and all(g == "off" for g in guards)
        ):
            return Decision(result, "missing_evidence")
    if not check(profile.away_conditions, readings):
        return Decision(Presence.UNKNOWN, "away_conditions")
    deadlines = []
    if people:
        away_times = [
            readings[k].since + profile.absence_delay
            for k, s in zip(profile.people, people)
            if s == "not_home"
        ]
        deadlines.append(
            min(away_times) if profile.any_person_away else max(away_times)
        )
    if sensors:
        deadlines.append(
            max(readings[k].since + profile.inactivity_delay for k in profile.sensors)
        )
    if external == Presence.AWAY and profile.evidence_policy == "any":
        deadlines.append(now)
    if deadlines:
        due = max(deadlines) if profile.evidence_policy == "all" else min(deadlines)
        if due > now:
            return Decision(Presence.UNKNOWN, "absence_delay", due)
    return Decision(Presence.AWAY, "vacant")


def vacation_keys(profile: Profile, now: datetime) -> tuple[str, ...]:
    return tuple(
        v.start.isoformat() for v in profile.vacations if v.start <= now < v.end
    )


def boundaries(profile: Profile, now: datetime) -> list[float]:
    return [
        d.timestamp() for v in profile.vacations for d in (v.start, v.end) if d > now
    ]


def overlapping_protection(
    profile: Profile,
    target: str,
    profiles: tuple[Profile, ...],
    modes: Mapping[str, Mode],
) -> bool:
    """Other configured owners with occupancy or unknown always veto away actions."""
    return any(
        p.id != profile.id
        and p.enabled
        and modes.get(p.id, Mode.UNKNOWN) in (Mode.HOME, Mode.UNKNOWN)
        and any(a.entity_id == target for a in p.all_actions)
        for p in profiles
    )
