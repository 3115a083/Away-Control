from datetime import date
import unittest
from zoneinfo import ZoneInfo

from custom_components.away_control.engine import Reading, presence, tracker
from custom_components.away_control.model import Profile, parse_profiles
from custom_components.away_control.presence import Presence
from custom_components.away_control.simulation import Simulation, plan


def profile(**kwargs):
    return Profile.parse(
        {
            "id": "test",
            "name": "Test",
            "people": ["person.a"],
            "sensors": ["binary_sensor.motion"],
            **kwargs,
        }
    )


class EngineTests(unittest.TestCase):
    def test_tracker_zones(self):
        self.assertEqual(tracker("work"), "not_home")
        self.assertIsNone(tracker("unavailable"))

    def test_independent_delay(self):
        p = profile(absence_delay=10, inactivity_delay=20)
        states = {
            "person.a": Reading("work", 100),
            "binary_sensor.motion": Reading("off", 100),
        }
        self.assertEqual(presence(p, states, 110).deadline, 120)
        self.assertEqual(presence(p, states, 120).presence, Presence.AWAY)
        p = profile(absence_delay=10, inactivity_delay=20, evidence_policy="any")
        self.assertEqual(presence(p, states, 110).presence, Presence.AWAY)

    def test_guard_override(self):
        p = profile(
            guests=["device_tracker.guest"], absence_delay=0, inactivity_delay=0
        )
        states = {
            "person.a": Reading("work", 0),
            "binary_sensor.motion": Reading("off", 0),
        }
        self.assertEqual(presence(p, states, 100).presence, Presence.UNKNOWN)
        states["device_tracker.guest"] = Reading("home", 100)
        self.assertEqual(presence(p, states, 100).presence, Presence.HOME)
        states["device_tracker.guest"] = Reading("not_home", 100)
        self.assertEqual(presence(p, states, 100).presence, Presence.AWAY)

    def test_invalid_actions(self):
        for action in (
            {"entity_id": "switch.all", "service": "toggle"},
            {"entity_id": "lock.front", "service": "unlock"},
            {"entity_id": "light.a", "service": "turn_off", "delay": float("nan")},
            {"entity_id": "light.a", "service": "turn_on", "target": {"area_id": "*"}},
            {"entity_id": "light.a", "service": "turn_on", "restore": "true"},
        ):
            with self.subTest(action=action), self.assertRaises(ValueError):
                profile(away_actions=[action])

    def test_source_target_cycle(self):
        with self.assertRaises(ValueError):
            parse_profiles(
                [
                    {
                        "id": "one",
                        "name": "One",
                        "guards": ["input_boolean.guest"],
                        "away_actions": [
                            {"entity_id": "input_boolean.guest", "service": "turn_off"}
                        ],
                    }
                ]
            )

    def test_scope_and_duplicates(self):
        with self.assertRaises(ValueError):
            profile(any_person_away=True)
        with self.assertRaises(ValueError):
            parse_profiles([{"id": "one", "name": "One"}, {"id": "one", "name": "Two"}])

    def test_dst_gap_skipped(self):
        s = Simulation.parse(
            {
                "method": "scheduled",
                "lights": ["light.a"],
                "start_minute": 150,
                "end_minute": 240,
                "duration": 60,
            }
        )
        self.assertEqual(plan(s, date(2026, 3, 29), ZoneInfo("Europe/Berlin")), [])
        self.assertEqual(len(plan(s, date(2026, 3, 28), ZoneInfo("Europe/Berlin"))), 1)

    def test_random_and_history(self):
        for method in ("random", "historical", "scheduled"):
            s = Simulation.parse(
                {
                    "method": method,
                    "lights": ["light.a"],
                    "count": 8,
                    "start_minute": 1000,
                    "end_minute": 1100,
                    "duration": 60,
                }
            )
            rows = plan(
                s,
                date(2026, 10, 25),
                ZoneInfo("Europe/Berlin"),
                (999, 1000, 1050, 1200),
            )
            self.assertTrue(rows)
            self.assertLessEqual(len(rows), 8)
            self.assertTrue(
                all(end - start == 60 and key == "light.a" for start, end, key in rows)
            )
        with self.assertRaises(ValueError):
            Simulation.parse({"lights": ["switch.heater"]})
