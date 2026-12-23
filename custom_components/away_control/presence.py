"""Pure presence evaluation, independent of Home Assistant I/O."""

from enum import StrEnum
from collections.abc import Sequence


class Presence(StrEnum):
    HOME = "home"
    AWAY = "away"
    UNKNOWN = "unknown"


def evaluate_presence(
    people: Sequence[str | None],
    sensors: Sequence[str | None],
    guards: Sequence[str | None] = (),
    *,
    any_person_away: bool = False,
) -> Presence:
    """Evaluate configured evidence conservatively; guards always win.

    Person inputs must be normalized by the adapter to home/not_home.
    Sensors and guards use on/off. Empty evidence cannot prove vacancy.
    """
    if "on" in guards or "on" in sensors:
        return Presence.HOME
    if not any_person_away and "home" in people:
        return Presence.HOME
    if any(s not in ("home", "not_home") for s in people):
        return Presence.UNKNOWN
    if any(s not in ("on", "off") for s in (*sensors, *guards)):
        return Presence.UNKNOWN
    if not people and not sensors:
        return Presence.UNKNOWN
    if people:
        absent = (
            any(s == "not_home" for s in people)
            if any_person_away
            else all(s == "not_home" for s in people)
        )
        if not absent:
            return Presence.HOME
    return Presence.AWAY
