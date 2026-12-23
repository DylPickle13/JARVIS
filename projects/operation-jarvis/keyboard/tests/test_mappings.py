"""Offline checks for the portable Razer application shortcuts; no input/HID access."""

import json
from pathlib import Path
import unittest


MAPPINGS = Path(__file__).resolve().parents[1] / "mappings"


class RazerApplicationMappingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        document = json.loads((MAPPINGS / "razer-app-launchers.json").read_text())
        cls.rules = document["rules"]
        cls.manipulators = cls.rules[0]["manipulators"]
        # button4 has two entries (hide, then open); the last one is the fallback.
        cls.by_button = {
            m["from"]["pointing_button"]: m for m in cls.manipulators
        }

    def test_exactly_one_rule_and_three_buttons(self):
        self.assertEqual(len(self.rules), 1)
        self.assertEqual(len(self.manipulators), 4)
        self.assertEqual(set(self.by_button), {"button3", "button4", "button5"})

    def test_button4_hides_spotify_only_when_frontmost(self):
        # Karabiner uses the first match, so hide must precede the open fallback.
        hide, fallback = [
            m for m in self.manipulators if m["from"]["pointing_button"] == "button4"
        ]
        # No repeat: a held button must not go on to hide the next app.
        self.assertEqual(
            hide["to"],
            [{"key_code": "h", "modifiers": ["left_command"], "repeat": False}],
        )
        self.assertEqual(hide["conditions"][1:], [
            {"type": "frontmost_application_if",
             "bundle_identifiers": [r"^com\.spotify\.client$"]},
        ])
        self.assertEqual(len(fallback["conditions"]), 1)

    def test_button4_otherwise_launches_or_focuses_spotify(self):
        self.assertEqual(
            self.by_button["button4"]["to"],
            [{"shell_command": "/usr/bin/open -b com.spotify.client"}],
        )

    def test_button5_acts_as_held_right_command(self):
        self.assertEqual(
            self.by_button["button5"]["to"],
            [{"key_code": "right_command"}],
        )

    def test_wheel_click_captures_area_screenshot_to_clipboard(self):
        # Control-Command-Shift-4: macOS area selection, copied to the clipboard.
        self.assertEqual(
            self.by_button["button3"]["to"],
            [{"key_code": "4", "modifiers": ["left_control", "left_command", "left_shift"]}],
        )

    def test_only_exact_razer_pointing_device_matches(self):
        for manipulator in self.manipulators:
            with self.subTest(button=manipulator["from"]["pointing_button"]):
                self.assertEqual(manipulator["type"], "basic")
                self.assertEqual(
                    manipulator["conditions"][:1],
                    [{"type": "device_if", "identifiers": [
                        {"vendor_id": 5426, "product_id": 152, "is_pointing_device": True}
                    ]}],
                )

    def test_actions_work_with_optional_modifiers(self):
        for manipulator in self.manipulators:
            button = manipulator["from"]["pointing_button"]
            with self.subTest(button=button):
                self.assertEqual(
                    manipulator["from"],
                    {"pointing_button": button, "modifiers": {"optional": ["any"]}},
                )


if __name__ == "__main__":
    unittest.main()
