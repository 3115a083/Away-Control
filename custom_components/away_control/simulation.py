"""Bounded occupancy simulation planning, independent of HA I/O."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from random import Random
from zoneinfo import ZoneInfo

from .model import entities, obj, require, seconds


@dataclass(frozen=True, slots=True)
class Simulation:
    method: str
    lights: tuple[str, ...]
    start_minute: int
    end_minute: int
    duration: int
    count: int

    @classmethod
    def parse(cls, raw):
        x = obj(
            raw,
            {"method", "lights", "start_minute", "end_minute", "duration", "count"},
            "simulation",
        )
        method = x.get("method", "scheduled")
        require(method in ("scheduled", "random", "historical"), "simulation method")
        lights = entities(
            x.get("lights", []), frozenset({"light"}), "simulation lights"
        )
        start = seconds(x.get("start_minute", 1080), "start minute", 1439)
        end = seconds(x.get("end_minute", 1320), "end minute", 1440)
        duration = seconds(x.get("duration", 900), "simulation duration", 3600)
        count = seconds(x.get("count", 1), "simulation count", 8)
        require(
            0 < duration
            and 0 < count
            and start < end
            and end - start >= (duration + 59) // 60,
            "simulation window",
        )
        return cls(method, lights, start, end, duration, count)


def plan(
    config: Simulation, day: date, tz: ZoneInfo, history: tuple[int, ...] = ()
) -> list[tuple[float, float, str]]:
    """Use local civil time. Skip DST gaps, deduplicate fall-back hours (fold=0)."""
    last = config.end_minute - (config.duration + 59) // 60
    if config.method == "historical":
        minutes = sorted({m for m in history if config.start_minute <= m <= last})[
            : config.count
        ]
    elif config.method == "random":
        rng = Random(f"{day.isoformat()}:{','.join(config.lights)}")
        minutes = sorted(
            rng.sample(
                range(config.start_minute, last + 1),
                min(config.count, last - config.start_minute + 1),
            )
        )
    else:
        minutes = [
            config.start_minute
            + (last - config.start_minute) * i // max(1, config.count - 1)
            for i in range(config.count)
        ]
    result = []
    for i, minute in enumerate(sorted(set(minutes))):
        if not config.lights:
            break
        naive = datetime.combine(day, time()) + timedelta(minutes=minute)
        start = naive.replace(tzinfo=tz)
        end = datetime.combine(day, time()) + timedelta(minutes=config.end_minute)
        if start.astimezone(timezone.utc).astimezone(tz).replace(tzinfo=None) != naive:
            continue
        stop = start.timestamp() + config.duration
        if stop <= end.replace(tzinfo=tz).timestamp():
            target = config.lights[i % len(config.lights)]
            if not any(
                t == target and s < stop and e > start.timestamp() for s, e, t in result
            ):
                result.append((start.timestamp(), stop, target))
    return result
