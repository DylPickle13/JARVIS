import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import away_guard
import cycle
import mouse_cycle
from test_cycle import presence


class GuardTests(unittest.TestCase):
    def test_six_distinct_checks_then_input_veto(self):
        a = away_guard.initial()
        results = [away_guard.confirmed(a, t, lambda: 999) for t in (0, 3, 6, 9, 12)]
        self.assertEqual(results, [False] * 5)
        self.assertFalse(away_guard.confirmed(a, 15, lambda: 29.9))
        self.assertEqual(a['checks'], away_guard.AWAY_CHECKS)  # Veto keeps the count.
        self.assertTrue(away_guard.confirmed(a, 18, lambda: 30))

    def test_repeated_timestamp_gap_and_reversal(self):
        a = away_guard.initial()
        for t in (0, 3, 6):
            away_guard.confirmed(a, t, lambda: 999)
        away_guard.confirmed(a, 6, lambda: 999)
        self.assertEqual(a['checks'], 3)
        away_guard.confirmed(a, 100, lambda: 999)
        self.assertEqual(a['checks'], 1)
        away_guard.confirmed(a, 90, lambda: 999)
        self.assertEqual(a['checks'], 1)

    def test_unreadable_idle_does_not_block_and_corrupt_resets(self):
        a = away_guard.initial()
        self.assertEqual([away_guard.confirmed(a, t, lambda: None) for t in range(0, 18, 3)][-1], True)
        for bad in (None, [], {'checks': 7, 'last': None}, {'checks': 1, 'last': -1}, {'checks': True, 'last': None}):
            self.assertEqual(away_guard.validate(bad), away_guard.initial())

    def test_reader_returns_finite_or_none(self):
        value = away_guard.input_idle_seconds()
        self.assertTrue(value is None or value >= 0)


class ControllerGuardTests(unittest.TestCase):
    """Keyboard and mouse use the same rule as display/LED through their real run_once."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = cycle.Store(Path(self.temp.name))
        self.idle = 999

    def mouse(self, at, mode, apply):
        mouse_cycle.run_once(self.store, now=lambda: at, get_presence=lambda: presence(mode),
                             apply=apply, reconcile=Mock(return_value=False), idle=lambda: self.idle)

    def keyboard(self, at, mode, apply):
        cycle.run_once(self.store, now=lambda: at, get_presence=lambda: presence(mode), apply=apply,
                       responsive=True, reconcile=Mock(return_value=False), idle=lambda: self.idle)

    def test_mouse_off_needs_six_checks_and_idle_input(self):
        apply = Mock()
        self.mouse(100, 'nearby', apply)
        for at in (103, 106, 109, 112, 115):
            self.mouse(at, 'away', apply)
        self.idle = 3
        self.mouse(118, 'away', apply)
        self.assertEqual([c.args[0] for c in apply.call_args_list], ['steady'])
        self.idle = 999
        self.mouse(121, 'away', apply)
        self.assertEqual([c.args[0] for c in apply.call_args_list], ['steady', 'off'])
        self.mouse(124, 'away', apply)
        self.assertEqual(apply.call_count, 2)  # No repeat once off.
        self.assertEqual(self.store.load('mouse-away.json', None)['checks'], 0)

    def test_keyboard_ripples_need_six_checks_and_idle_input(self):
        apply = Mock()
        self.keyboard(100, 'nearby', apply)
        for at in (103, 106, 109, 112, 115):
            self.keyboard(at, 'away', apply)
        self.idle = 10
        self.keyboard(118, 'away', apply)
        self.assertFalse(any(c.args[0]['effect'] == 'ripples' for c in apply.call_args_list))
        self.idle = 999
        self.keyboard(121, 'away', apply)
        self.assertEqual(apply.call_args.args[0]['effect'], 'ripples')

    def test_keyboard_false_flap_resets_on_nearby(self):
        apply = Mock()
        self.keyboard(100, 'nearby', apply)
        for at in (103, 106, 109, 112, 115):
            self.keyboard(at, 'away', apply)
        self.keyboard(118, 'nearby', apply)
        for at in (121, 124, 127):
            self.keyboard(at, 'away', apply)
        self.assertFalse(any(c.args[0]['effect'] == 'ripples' for c in apply.call_args_list))
        self.assertEqual(self.store.load('keyboard-away.json', None)['checks'], 3)


if __name__ == '__main__':
    unittest.main()
