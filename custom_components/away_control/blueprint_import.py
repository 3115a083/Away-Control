"""Read-only migration preview for the Area Occupancy Manager blueprint."""

from __future__ import annotations

from uuid import uuid4

import yaml

from .model import Action, Condition, parse_profiles

MAX_YAML = 65536


class UniqueLoader(yaml.SafeLoader):
    """Reject duplicate mapping keys instead of silently overriding them."""

    def construct_mapping(self, node, deep=False):
        result = {}
        for key_node, value_node in node.value:
            key = self.construct_object(key_node, deep=deep)
            if not isinstance(key, str) or key in result:
                raise ValueError("Invalid or duplicate YAML key")
            result[key] = self.construct_object(value_node, deep=deep)
        return result


def read_yaml(source: str) -> dict:
    if not isinstance(source, str) or not source or len(source.encode()) > MAX_YAML:
        raise ValueError("YAML must contain at most 64 KiB")
    try:
        # No aliases, anchors, explicit tags (including !input), or deep nesting.
        depth = 0
        for index, event in enumerate(yaml.parse(source, Loader=yaml.SafeLoader)):
            if index > 8000 or isinstance(event, yaml.AliasEvent):
                raise ValueError("YAML complexity limit")
            if getattr(event, "anchor", None) or getattr(event, "tag", None):
                raise ValueError("YAML anchors and tags are not supported")
            if isinstance(event, (yaml.MappingStartEvent, yaml.SequenceStartEvent)):
                depth += 1
                if depth > 20:
                    raise ValueError("YAML nesting limit")
            elif isinstance(event, (yaml.MappingEndEvent, yaml.SequenceEndEvent)):
                depth -= 1
        data = yaml.load(source, Loader=UniqueLoader)
    except (yaml.YAMLError, RecursionError, TypeError) as exc:
        raise ValueError("Invalid YAML; paste the configured automation") from exc
    if not isinstance(data, dict):
        raise ValueError("Paste one configured automation, not the blueprint template")
    return data


def condition_list(values):
    if not isinstance(values, list):
        raise ValueError("Conditions must be a list")
    result = []
    for value in values:
        if (
            not isinstance(value, dict)
            or value.get("condition") != "state"
            or value.keys() - {"condition", "entity_id", "state", "alias"}
        ):
            raise ValueError("Unsupported condition")
        item = {"entity_id": value.get("entity_id"), "state": value.get("state")}
        Condition.parse(item)
        result.append(item)
    return result


def delay_seconds(value):
    if type(value) is int:
        return value
    if isinstance(value, str):
        parts = value.split(":")
        if len(parts) == 3 and all(p.isascii() and p.isdecimal() for p in parts):
            h, m, s = map(int, parts)
            if m < 60 and s < 60:
                return h * 3600 + m * 60 + s
    if isinstance(value, dict) and value.keys() <= {"hours", "minutes", "seconds"}:
        if all(type(v) is int and v >= 0 for v in value.values()):
            return sum(
                value.get(k, 0) * n
                for k, n in (("hours", 3600), ("minutes", 60), ("seconds", 1))
            )
    raise ValueError("Unsupported delay")


def action_list(values):
    if not isinstance(values, list):
        raise ValueError("Actions must be a list")
    result, delay, conditions = [], 0, []
    awaiting_action = False
    for item in values:
        if not isinstance(item, dict):
            raise ValueError("Unsupported action")
        if "delay" in item and item.keys() <= {"delay", "alias"}:
            if conditions:
                raise ValueError("Delay after condition is not supported")
            delay += delay_seconds(item["delay"])
            if not 0 <= delay <= 86400:
                raise ValueError("Invalid delay")
        elif item.get("condition") == "state":
            conditions.extend(condition_list([item]))
            awaiting_action = True
        else:
            if (
                item.keys() - {"action", "service", "target", "data", "alias"}
                or ("action" in item and "service" in item)
                or item.get("data") not in (None, {})
            ):
                raise ValueError("Unsupported action")
            service = item.get("action", item.get("service"))
            target = item.get("target")
            if (
                not isinstance(service, str)
                or service.count(".") != 1
                or not isinstance(target, dict)
                or target.keys() != {"entity_id"}
            ):
                raise ValueError("Only direct entity actions are supported")
            domain, operation = service.split(".")
            ids = target["entity_id"]
            ids = [ids] if isinstance(ids, str) else ids
            if not isinstance(ids, list) or not ids or len(ids) > 32:
                raise ValueError("Invalid target")
            for idx, target_id in enumerate(ids):
                if not isinstance(target_id, str) or target_id.split(".")[0] != domain:
                    raise ValueError("Invalid target")
                action = {
                    "entity_id": target_id,
                    "service": operation,
                    "delay": delay if idx == 0 else 0,
                    "conditions": conditions.copy(),
                    "restore": False,
                }
                Action.parse(action)
                result.append(action)
            delay = 0
            awaiting_action = False
    if delay or awaiting_action or len(result) > 32:
        raise ValueError("Incomplete or oversized action sequence")
    return result


def preview(source: str) -> dict:
    data = read_yaml(source)
    bp = data.get("use_blueprint")
    if not isinstance(bp, dict) or not isinstance(bp.get("path"), str):
        raise ValueError(
            "Missing use_blueprint.path; paste an automation using the blueprint"
        )
    if bp["path"].replace("\\", "/").split("/")[-1] != "area_occupancy_manager.yaml":
        raise ValueError("Only the Area Occupancy Manager blueprint is supported")
    inputs = bp.get("input", {})
    if not isinstance(inputs, dict):
        raise ValueError("Invalid blueprint inputs")
    name = data.get("alias") or "Area Occupancy Manager"
    if not isinstance(name, str):
        raise ValueError("Invalid automation alias")
    p = {
        "id": "import_" + uuid4().hex,
        "name": name[:80],
        "scope": "area",
        "enabled": False,
        "people": [],
        "sensors": [],
        "guards": [],
        "guests": [],
        "away_actions": [],
        "home_actions": [],
        "timed_actions": [],
    }
    warnings = []
    consumed = set()

    def get(key, default=None):
        consumed.add(key)
        return inputs.get(key, default)

    def list_of(key):
        value = get(key, [])
        if not isinstance(value, list):
            raise ValueError(f"Invalid {key}")
        return value

    def mins(key, default):
        value = get(key, default)
        if (
            type(value) not in (int, float)
            or not 0 <= value <= 1440
            or value * 60 != int(value * 60)
        ):
            raise ValueError(f"Invalid {key}")
        return int(value * 60)

    p["people"] = list_of("tracked_entities")
    p["sensors"] = list_of("activity_sensors")
    guards = list_of("blocking_sensors") + [
        x for x in (get("guest_mode"), get("sleep_mode")) if x
    ]
    if not all(isinstance(x, str) for x in guards):
        raise ValueError("Invalid guard entity")
    p["guards"] = list(dict.fromkeys(guards))
    p["absence_delay"] = mins("tracked_away_minutes", 3)
    p["inactivity_delay"] = mins("inactive_minutes", 20)
    p["evidence_policy"] = get("evidence_policy", "all")
    p["doors"] = [x for x in (get("exit_first_door"), get("exit_second_door")) if x]
    p["door_window"] = get("door_route_seconds", 30)
    p["arrival_lock"] = get("arrival_lock") or None
    blocked = set()
    for phase in ("away", "home"):
        try:
            p[phase + "_conditions"] = condition_list(get(phase + "_conditions", []))
        except ValueError:
            warnings.append(
                {"field": phase + "_conditions", "reason": "unsupported_guard"}
            )
            blocked.add(phase)
        try:
            converted = action_list(get(phase + "_actions", []))
            if phase not in blocked:
                p[phase + "_actions"] = converted
            elif converted:
                warnings.append(
                    {"field": phase + "_actions", "reason": "blocked_by_guard"}
                )
        except ValueError:
            warnings.append(
                {"field": phase + "_actions", "reason": "unsupported_sequence"}
            )

    for prefix, default in (
        ("temporary", 40),
        ("temporary_2", 30),
        ("temporary_3", 15),
    ):
        enabled = get(prefix + "_enabled", False)
        start = get(prefix + "_start_actions", [])
        end = get(prefix + "_end_actions", [])
        start_conditions = get(prefix + "_start_conditions", [])
        end_conditions = get(prefix + "_end_conditions", [])
        duration = mins(prefix + "_minutes", default)
        for suffix in ("_deadline", "_pending"):
            if get(prefix + suffix):
                warnings.append(
                    {"field": prefix + suffix, "reason": "native_replacement"}
                )
        if type(enabled) is not bool:
            raise ValueError("Invalid timed action enable flag")
        if not enabled:
            continue
        try:
            if "home" in blocked:
                raise ValueError("Unsupported home guard")
            p["timed_actions"].append(
                {
                    "duration": duration,
                    "start_conditions": condition_list(start_conditions),
                    "end_conditions": condition_list(end_conditions),
                    "start_actions": action_list(start),
                    "end_actions": action_list(end),
                }
            )
        except ValueError:
            warnings.append({"field": prefix, "reason": "unsupported_sequence"})
    for key in (
        "occupancy_helper",
        "diagnostics_text",
        "diagnostics_enabled",
        "diagnostics_log",
    ):
        if get(key):
            warnings.append({"field": key, "reason": "native_replacement"})
    for key in ("extra_away_triggers", "extra_home_triggers"):
        if get(key):
            warnings.append({"field": key, "reason": "external_trigger"})
    for key in sorted(inputs.keys() - consumed):
        warnings.append({"field": key, "reason": "unknown_field"})
    for key in sorted(
        data.keys()
        - {"alias", "description", "id", "use_blueprint", "mode", "max", "trace"}
    ):
        warnings.append({"field": key, "reason": "unknown_field"})
    parse_profiles([p])
    return {"profile": p, "warnings": warnings}
