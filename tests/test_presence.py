"""Unit tests for conservative presence evaluation."""

import unittest
from custom_components.away_control.presence import Presence, evaluate_presence


class PresenceTests(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(evaluate_presence([], []), Presence.UNKNOWN)

    def test_household(self):
        self.assertEqual(
            evaluate_presence(["home", "not_home"], ["off"]), Presence.HOME
        )
        self.assertEqual(
            evaluate_presence(["not_home", "not_home"], ["off"]), Presence.AWAY
        )

    def test_unknown(self):
        for state in (None, "unknown", "unavailable"):
            self.assertEqual(
                evaluate_presence(["not_home", state], []), Presence.UNKNOWN
            )
            self.assertEqual(evaluate_presence(["not_home"], [state]), Presence.UNKNOWN)
            self.assertEqual(
                evaluate_presence(["not_home"], [], [state]), Presence.UNKNOWN
            )

    def test_guests_and_presence(self):
        self.assertEqual(evaluate_presence(["not_home"], [], ["on"]), Presence.HOME)
        self.assertEqual(evaluate_presence(["not_home"], ["on"]), Presence.HOME)

    def test_area(self):
        self.assertEqual(evaluate_presence(["not_home"], ["off"]), Presence.AWAY)
        self.assertEqual(evaluate_presence([], ["off"]), Presence.AWAY)

    def test_any(self):
        self.assertEqual(
            evaluate_presence(["home", "not_home"], ["off"], any_person_away=True),
            Presence.AWAY,
        )
        self.assertEqual(
            evaluate_presence(["home", "not_home"], ["on"], any_person_away=True),
            Presence.HOME,
        )


if __name__ == "__main__":
    unittest.main()
