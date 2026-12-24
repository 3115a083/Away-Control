"""Migration tests: preview is pure, bounded and never enables a profile."""

import json

import pytest

from custom_components.away_control.blueprint_import import preview, read_yaml
from custom_components.away_control.model import Profile


def automation(inputs):
    return json.dumps(
        {
            "alias": "My area",
            "use_blueprint": {
                "path": "owner/area_occupancy_manager.yaml",
                "input": inputs,
            },
        }
    )


def test_supported_import():
    result = preview(
        automation(
            {
                "tracked_entities": ["person.a"],
                "tracked_away_minutes": 5,
                "activity_sensors": ["binary_sensor.motion"],
                "guest_mode": "input_boolean.guest",
                "sleep_mode": "input_boolean.sleep",
                "exit_first_door": "binary_sensor.front",
                "exit_second_door": "binary_sensor.hall",
                "arrival_lock": "lock.front",
                "away_actions": [
                    {"delay": "00:00:15"},
                    {
                        "action": "light.turn_off",
                        "target": {"entity_id": ["light.a", "light.b"]},
                    },
                ],
                "home_actions": [
                    {
                        "condition": "state",
                        "entity_id": "binary_sensor.dark",
                        "state": "on",
                    },
                    {"service": "light.turn_on", "target": {"entity_id": "light.a"}},
                ],
                "temporary_enabled": True,
                "temporary_minutes": 20,
                "temporary_start_actions": [
                    {"action": "switch.turn_on", "target": {"entity_id": "switch.a"}},
                ],
                "temporary_end_actions": [
                    {"action": "switch.turn_off", "target": {"entity_id": "switch.a"}},
                ],
                "occupancy_helper": "input_boolean.occupied",
                "extra_home_triggers": [{"trigger": "event", "event_type": "test"}],
            }
        )
    )
    p = Profile.parse(result["profile"])
    assert not p.enabled and p.scope == "area"
    assert p.absence_delay == 300 and p.inactivity_delay == 1200
    assert p.people == ("person.a",) and len(p.guards) == 2
    assert p.doors == ("binary_sensor.front", "binary_sensor.hall")
    assert [a.delay for a in p.away_actions] == [15, 0]
    assert p.home_actions[0].conditions[0].state == "on"
    assert p.timed_actions[0].duration == 1200
    assert {w["field"] for w in result["warnings"]} == {
        "occupancy_helper",
        "extra_home_triggers",
    }


def test_unsupported_safety_not_silently_removed():
    result = preview(
        automation(
            {
                "tracked_entities": ["person.a"],
                "away_conditions": [
                    {"condition": "template", "value_template": "{{ true }}"}
                ],
                "away_actions": [
                    {"action": "light.turn_off", "target": {"entity_id": "light.a"}}
                ],
                "home_actions": [
                    {"action": "light.turn_on", "target": {"entity_id": "light.a"}},
                    {"action": "lock.unlock", "target": {"entity_id": "lock.front"}},
                ],
                "temporary_enabled": True,
                "temporary_start_actions": [{"action": "shell_command.test"}],
            }
        )
    )
    assert result["profile"]["away_actions"] == []
    assert result["profile"]["home_actions"] == []
    assert result["profile"]["timed_actions"] == []
    assert len(result["warnings"]) == 4


def test_conditions_apply_to_all_remaining_actions():
    result = preview(
        automation(
            {
                "home_actions": [
                    {
                        "condition": "state",
                        "entity_id": "binary_sensor.dark",
                        "state": "on",
                    },
                    {"action": "light.turn_on", "target": {"entity_id": "light.a"}},
                    {"action": "light.turn_on", "target": {"entity_id": "light.b"}},
                ],
            }
        )
    )
    actions = result["profile"]["home_actions"]
    assert len(actions) == 2 and all(a["conditions"] for a in actions)


@pytest.mark.parametrize(
    "source",
    [
        "use_blueprint: {path: other.yaml}",
        "blueprint: {name: test}",
        "!!python/object/apply:os.system ['whoami']",
        "a: &a [1]\nb: *a",
        "alias: one\nalias: two",
        "a: " + "[" * 25 + "0" + "]" * 25,
        "x" * 65537,
        "a: !input some_input",
    ],
)
def test_reject_unsafe_or_irrelevant_yaml(source):
    with pytest.raises(ValueError):
        preview(source)


def test_yaml_literal_and_deactivated_profile():
    source = """
alias: Bedroom
use_blueprint:
  path: user/area_occupancy_manager.yaml
  input:
    tracked_entities:
      - person.resident
    tracked_away_minutes: 2
"""
    data = read_yaml(source)
    assert data["alias"] == "Bedroom"
    profile = preview(source)["profile"]
    assert not profile["enabled"] and profile["absence_delay"] == 120
