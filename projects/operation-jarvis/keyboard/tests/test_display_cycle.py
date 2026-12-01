import copy
import subprocess
import unittest
from unittest.mock import patch

import cycle
import display_cycle as display
import display_session


class Store:
    def __init__(self):
        self.data = {'display-config.json': {'enabled': True}}

    def load(self, name, default):
        return copy.deepcopy(self.data.get(name, default))

    def save(self, name, value):
        self.data[name] = copy.deepcopy(value)


class DisplayTests(unittest.TestCase):
    def setUp(self):
        self.store = Store()
        self.actions = []
        self.idle = 999  # Seconds since last input; tests override.

    def tick(self, t, state='away', stale=False, apply=None):
        payload = {'ok': True, 'zones': [{'zone': 'basement', 'subject': 'dylan',
                   'stale': stale, 'ageSeconds': 0, 'state': state}]}
        return display.run_once(self.store, now=lambda: t,
                                get_presence=lambda: payload,
                                apply=apply or self.actions.append, readback=lambda: None,
                                idle=lambda: self.idle)

    def away(self):
        for t in range(0, 121, 10):
            self.tick(t)

    def test_recovery_requires_actual_state_and_never_replays_action(self):
        for actual, expected_mode, completion in [
                ({'locked':True,'all_asleep':True,'idle':True},'away',200),
                ({'locked':False,'all_asleep':False,'idle':True},'nearby',None)]:
            self.store.data['display-state.json'] = display.initial() | {'mode':'nearby','pending':True,'fault':True,'last_tick':100}
            display.run_once(self.store,now=lambda:200,readback=lambda:actual,
                             get_presence=lambda: (_ for _ in ()).throw(AssertionError()),apply=self.actions.append)
            result=self.store.data['display-state.json']
            self.assertFalse(result['pending']);self.assertFalse(result['fault'])
            self.assertEqual(result['mode'],expected_mode);self.assertEqual(result['completed_at'],completion)
            self.assertEqual(self.actions,[])

    def test_recovery_without_idle_proof_preserves_pending(self):
        self.store.data['display-state.json'] = display.initial() | {'pending':True,'last_tick':100}
        display.run_once(self.store,now=lambda:200,readback=lambda:{'locked':True,'all_asleep':True,'idle':False},apply=self.actions.append)
        self.assertTrue(self.store.data['display-state.json']['pending']);self.assertEqual(self.actions,[])

    def test_disabled(self):
        self.store.data.clear()
        self.away()
        self.assertEqual(self.actions, [])

    def test_six_away_checks_once_and_return_once(self):
        self.tick(0, 'nearby')
        for t in (3, 6, 9, 12, 15):
            self.tick(t)
            self.assertEqual(self.actions, [])
        self.tick(18)
        self.assertEqual(self.actions, ['lock-sleep'])
        self.tick(120)
        self.tick(130)
        self.tick(140, 'nearby')
        self.tick(150, 'nearby')
        self.assertEqual(self.actions, ['lock-sleep', 'wake'])

    def test_recent_input_vetoes_lock_until_idle(self):
        self.tick(0, 'nearby')
        for t in (3, 6, 9, 12, 15):
            self.tick(t)
        self.idle = 5
        self.tick(18)
        self.tick(21)
        self.assertEqual(self.actions, [])
        state = self.store.data['display-state.json']
        self.assertFalse(state['pending'])
        self.assertEqual(state['away_checks'], 6)
        self.idle = 29.9
        self.tick(24)
        self.assertEqual(self.actions, [])
        self.idle = 30
        self.tick(27)
        self.assertEqual(self.actions, ['lock-sleep'])

    def test_input_returning_to_nearby_clears_count(self):
        self.tick(0, 'nearby')
        for t in (3, 6, 9, 12, 15):
            self.tick(t)
        self.idle = 1
        self.tick(18)
        self.tick(21, 'nearby')
        self.idle = 999
        self.tick(24)
        self.assertEqual(self.actions, [])

    def test_unreadable_idle_does_not_block_lock(self):
        self.tick(0, 'nearby')
        self.idle = None
        for t in (3, 6, 9, 12, 15, 18):
            self.tick(t)
        self.assertEqual(self.actions, ['lock-sleep'])

    def test_idle_reader_returns_finite_or_none(self):
        import away_guard
        value = away_guard.input_idle_seconds()
        self.assertTrue(value is None or (isinstance(value, float) and value >= 0))

    def test_no_startup_wake(self):
        self.tick(0, 'nearby')
        self.assertEqual(self.actions, [])

    def test_unknown_and_stale_do_not_act(self):
        self.tick(0, 'nearby')
        self.tick(3, 'unknown')
        self.tick(6, stale=True)
        self.assertEqual(self.actions, [])
        for t in (9, 12, 15, 18, 21):
            self.tick(t)
            self.assertEqual(self.actions, [])
        self.tick(24)
        self.assertEqual(self.actions, ['lock-sleep'])

    def test_gap_and_clock_reversal_reset_confirmation(self):
        self.tick(0)
        self.tick(100)
        self.tick(90)
        self.assertEqual(self.actions, [])
        for t in (93, 96, 99, 102):
            self.tick(t)
            self.assertEqual(self.actions, [])
        self.tick(105)
        self.assertEqual(self.actions, ['lock-sleep'])

    def test_single_false_away_does_not_sleep(self):
        self.tick(0, 'nearby')
        self.tick(3)
        self.tick(6, 'nearby')
        for t in (9, 12, 15, 18, 21):
            self.tick(t)
            self.assertEqual(self.actions, [])
        self.tick(24)
        self.assertEqual(self.actions, ['lock-sleep'])

    def test_unknown_or_stale_breaks_confirmation(self):
        for state, stale in [('unknown', False), ('away', True)]:
            with self.subTest(state=state, stale=stale):
                self.store = Store()
                self.actions = []
                self.tick(0)
                self.tick(3, state, stale=stale)
                for t in (6, 9, 12, 15, 18):
                    self.tick(t)
                    self.assertEqual(self.actions, [])
                self.tick(21)
                self.assertEqual(self.actions, ['lock-sleep'])

    def test_same_timestamp_does_not_confirm(self):
        self.tick(0)
        self.tick(0)
        self.assertEqual(self.actions, [])

    def test_two_false_away_checks_reset_on_nearby(self):
        self.tick(0)
        self.tick(3)
        self.tick(6, 'nearby')
        for t in (9, 12, 15, 18, 21):
            self.tick(t)
        self.assertEqual(self.actions, [])
        self.tick(24)
        self.assertEqual(self.actions, ['lock-sleep'])

    def test_old_state_migrates_without_counting_previous_check(self):
        state = display.initial()
        del state['away_checks']
        del state['completed_at']
        state.update(version=1, away_since=0, last_tick=0)
        self.store.data['display-state.json'] = state
        for t in (3, 6, 9, 12, 15):
            self.tick(t)
        self.assertEqual(self.actions, [])
        self.tick(18)
        self.assertEqual(self.actions, ['lock-sleep'])

    def test_completed_marker_only_after_success(self):
        self.tick(0, 'nearby')
        self.assertIsNone(self.store.data['display-state.json']['completed_at'])
        for t in (3, 6, 9, 12, 15):
            self.tick(t)
        self.assertIsNone(self.store.data['display-state.json']['completed_at'])
        def check_pending(action):
            self.assertTrue(self.store.data['display-state.json']['pending'])
            self.assertIsNone(self.store.data['display-state.json']['completed_at'])
            self.actions.append(action)
        self.tick(18, apply=check_pending)
        self.assertEqual(self.store.data['display-state.json']['completed_at'], 18)
        self.tick(21, 'nearby')
        self.assertEqual(self.store.data['display-state.json']['completed_at'], 21)

    def test_v1_migration_preserves_pending_and_fault_without_publish(self):
        for pending, fault in ((True, True), (True, False), (False, False)):
            self.store = Store()
            state = display.initial()
            del state['completed_at']
            state.update(version=1, mode='nearby', pending=pending, fault=fault)
            self.store.data['display-state.json'] = state
            self.tick(10, 'nearby')
            saved = self.store.data['display-state.json']
            self.assertEqual(saved['version'], 2)
            self.assertEqual(saved['pending'], pending)
            self.assertIsNone(saved['completed_at'])
        self.assertEqual(self.actions, [])

    def test_failed_action_never_publishes_completed_marker(self):
        for t in (0, 3, 6, 9, 12):
            self.tick(t)
        def fail(action):
            raise RuntimeError()
        self.tick(15, apply=fail)
        saved = self.store.data['display-state.json']
        self.assertIsNone(saved['completed_at'])
        self.assertTrue(saved['pending'])
        self.assertTrue(saved['fault'])

    def test_completion_time_reversal_keeps_pending(self):
        for t in (0, 3, 6, 9, 12):
            self.tick(t)
        times = iter([15, 14])
        payload = {'ok': True, 'zones': [{'zone': 'basement', 'subject': 'dylan',
                   'stale': False, 'ageSeconds': 0, 'state': 'away'}]}
        output, code = display.run_once(self.store, now=lambda: next(times),
                          get_presence=lambda: payload, apply=lambda action: None,
                          idle=lambda: 999)
        self.assertEqual(code, 1)
        self.assertTrue(self.store.data['display-state.json']['pending'])
        self.assertIsNone(self.store.data['display-state.json']['completed_at'])

    def test_persisted_away_does_not_repeat(self):
        self.away()
        self.tick(1000)
        self.assertEqual(self.actions, ['lock-sleep'])

    def test_failure_blocks_even_return(self):
        self.tick(0, 'nearby')
        def fail(action):
            raise subprocess.TimeoutExpired('helper', 8)
        for t in (105, 108, 111, 114, 117):
            self.tick(t)
        output, code = self.tick(120, apply=fail)
        self.assertEqual(code, 1)
        self.assertTrue(output.startswith('ERROR:'))
        self.tick(130, 'nearby')
        self.assertEqual(self.actions, [])
        self.assertTrue(self.store.data['display-state.json']['pending'])

    def test_corrupt_state_blocks(self):
        self.store.data['display-state.json'] = {'pending': False}
        with self.assertRaises(cycle.CycleError):
            self.tick(0)

    def test_sleep_only_after_verified_lock(self):
        with patch.object(display_session, 'locked', return_value=True), \
                patch.object(display_session.subprocess, 'run') as run:
            display_session.perform('lock-sleep')
            self.assertEqual(run.call_args.args[0], ['/usr/bin/pmset', 'displaysleepnow'])

    def test_no_sleep_if_lock_unconfirmed(self):
        with patch.object(display_session, 'locked', return_value=False), \
                patch.object(display_session.C, 'CDLL'), \
                patch.object(display_session.time, 'sleep'), \
                patch.object(display_session.subprocess, 'run') as run:
            with self.assertRaises(RuntimeError):
                display_session.perform('lock-sleep')
            run.assert_not_called()


if __name__ == '__main__':
    unittest.main()
