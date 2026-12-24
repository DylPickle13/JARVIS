"""Offline dual-provider projection/layout and isolated tmux integration tests."""
import datetime as dt
import json
import re
import shutil
import unicodedata
import unittest
import uuid
from unittest import mock

import codex_quota
import core
import desktop
import install
import provider_quotas
import status_stream
from test_codex_quota import sample, plain_text
from test_glass import legible, row_cells


class ProviderQuotaTests(unittest.TestCase):
    def setUp(self):
        self.now = dt.datetime.now(dt.timezone.utc)
        self.value = {'codexQuota': sample(self.now), 'claudeQuota': sample(self.now)}
        self.value['claudeQuota']['weekly']['remainingPercent'] = 98
        self.value['claudeQuota']['fiveHour']['remainingPercent'] = 20

    def text(self, segments):
        return ''.join(text for text, _ in segments)

    def test_logo_ladder_weekly_first_and_every_percentage_in_every_candidate(self):
        choices = provider_quotas.label_segments(self.value, self.now)
        self.assertEqual([self.text(segments) for segments in choices],
                         ['>_ 68%↻2d4h 91%↻48m ┃ ✻ 98%↻2d4h 20%↻48m',
                          '>_ 68%↻2d 91%↻48m ┃ ✻ 98%↻2d 20%↻48m',
                          '>_ 68% 91% ┃ ✻ 98% 20%'])
        for segments in choices:
            self.assertEqual(segments[:3], (('>', provider_quotas.CODEX_LILAC + ',bold'),
                                            ('_', provider_quotas.CODEX_BLUE + ',bold'),
                                            (' ', codex_quota.GREY + ',nobold')))
            self.assertIn(('✻', provider_quotas.CLAUDE_CORAL + ',bold'), segments)
            self.assertIn(('20%', codex_quota.CRITICAL), segments)
            self.assertIn(('98%', codex_quota.ACCENT), segments)
            self.assertNotIn('Codex', self.text(segments))
            self.assertNotIn('Claude', self.text(segments))
        # The click detail still names both providers in full.
        detail = provider_quotas.details(self.value, self.now)
        self.assertIn('Codex — Weekly: 68%, resets in 2d 4h', detail)
        self.assertIn('Claude — Weekly: 98%', detail)

    def test_countdown_two_units_then_one(self):
        cases = ((None, '?', '?'), (-5, 'due', 'due'), (30, '<1m', '<1m'), (48 * 60, '48m', '48m'),
                 (3600, '1h', '1h'), (4 * 3600 + 12 * 60 + 59, '4h12m', '4h'),
                 (86400, '1d', '1d'), (2 * 86400 + 4 * 3600 + 59 * 60, '2d4h', '2d'),
                 (29 * 86400 + 3599, '29d', '29d'))
        for seconds, full, short in cases:
            reset = None if seconds is None else (self.now + dt.timedelta(seconds=seconds)).isoformat()
            with self.subTest(seconds=seconds):
                self.assertEqual(provider_quotas.countdown({'resetAt': reset}, self.now), full)
                self.assertEqual(provider_quotas.countdown({'resetAt': reset}, self.now, 1), short)

    def test_logos_are_single_cell_text_glyphs(self):
        for _, _, marks in provider_quotas.PROVIDERS:
            for text, colour in marks:
                self.assertEqual(len(text), 1)
                self.assertIn(unicodedata.east_asian_width(text), ('N', 'Na'))
                self.assertEqual(unicodedata.combining(text), 0)
                self.assertRegex(colour, r'^#[0-9A-F]{6}$')

    def test_stale_unavailable_and_paused_are_independent(self):
        self.value['claudeQuota']['checkedAt'] = (self.now - dt.timedelta(seconds=901)).isoformat()
        choices = provider_quotas.label_segments(self.value, self.now)
        label = self.text(choices[0])
        self.assertTrue(label.endswith(' ┃ ✻ stale'))
        self.assertIn('>_ 68%↻2d4h', label)
        self.assertNotIn('98%', label)
        # A stale logo turns grey; the live one keeps its brand colour.
        self.assertIn(('✻', codex_quota.GREY + ',bold'), choices[0])
        self.assertIn(('>', provider_quotas.CODEX_LILAC + ',bold'), choices[0])
        self.value['codexQuota']['fiveHourEnforced'] = False
        choices = provider_quotas.label_segments(self.value, self.now)
        self.assertIn('91%↻48mp', self.text(choices[0]))
        self.assertIn('91%p', self.text(choices[-1]))
        self.assertEqual(provider_quotas.normalize(None)['claudeQuota'], codex_quota.UNAVAILABLE)

    def test_extra_rows_fit_without_losing_windows_at_supported_widths(self):
        for width in (40, 60, 70, 80, 100, 184):
            rows = provider_quotas.status_rows(self.value, width, self.now)
            for row in rows:
                self.assertLessEqual(len(plain_text(row)), width)
            label = ' '.join(plain_text(row) for row in rows)
            for percent in ('68%', '91%', '98%', '20%'):
                self.assertIn(percent, label)
            self.assertEqual(label.count('↻'), 4)
            self.assertEqual((label.count('>_'), label.count('✻')), (1, 1))
        for width in (1, 10, 20):
            self.assertTrue(all(len(plain_text(row)) <= width
                                for row in provider_quotas.status_rows(self.value, width, self.now)))

    def test_projection_never_forwards_credentials_and_old_hosts_decode(self):
        public = {**self.value['claudeQuota'], 'ok': True, 'available': True, 'stale': False,
                  'token': 'private', 'planType': 'private', 'extra_usage': {'private': True}}
        payload = status_stream.snapshot({'subsystems': {'claudeQuota': public}}, self.now)
        self.assertEqual(payload['codexQuota'], codex_quota.UNAVAILABLE)
        self.assertEqual(payload['claudeQuota']['weekly']['remainingPercent'], 98)
        self.assertNotIn('private', json.dumps(payload))
        self.assertIn('provider_quotas.py', install.FILES)

    def test_no_tmux_injection_or_reset_refill(self):
        self.value['claudeQuota']['weekly']['resetAt'] = '#{unsafe}'
        self.value['claudeQuota']['fiveHour']['resetAt'] = (self.now - dt.timedelta(seconds=1)).isoformat()
        labels = provider_quotas.label_segments(self.value, self.now)
        label = ''.join(text for text, _ in labels[0])
        self.assertNotIn('unsafe', label)
        self.assertIn('98%↻?', label)
        self.assertIn('20%↻due', label)


@unittest.skipUnless(shutil.which('tmux'), 'tmux not installed')
class InactiveSubscriptionTests(unittest.TestCase):
    def setUp(self):
        self.now = dt.datetime.now(dt.timezone.utc)
        self.checked = self.now.isoformat().replace('+00:00', 'Z')

    def inactive(self, **extra):
        return {'ok': True, 'available': False, 'subscription': 'inactive', 'stale': False,
                'checkedAt': self.checked, 'weekly': None, 'fiveHour': None, 'error': None, **extra}

    def test_backend_inactive_is_shown_as_inactive_not_unavailable(self):
        live = {'ok': True, 'available': True, 'stale': False, 'checkedAt': self.checked,
                'weekly': {'remainingPercent': 40}, 'fiveHour': {'remainingPercent': 90}}
        feed = status_stream.snapshot({'subsystems': {'codexQuota': self.inactive(), 'claudeQuota': live}}, self.now)
        self.assertEqual(feed['codexQuota'], {'status': 'inactive', 'checkedAt': self.checked})
        bundle = provider_quotas.normalize(feed, self.now)
        label = ''.join(text for text, _ in provider_quotas.label_segments(bundle, self.now)[0])
        self.assertEqual(label, '>_ inactive ┃ ✻ 40%↻? 90%↻?')
        self.assertIn('Codex subscription inactive', provider_quotas.details(bundle, self.now))
        # Renormalizing the viewer's own output is idempotent.
        self.assertEqual(provider_quotas.normalize(bundle, self.now), bundle)

    def test_stale_or_errored_inactive_never_claims_current_state(self):
        old = (self.now - dt.timedelta(seconds=901)).isoformat()
        for value in (self.inactive(stale=True), self.inactive(lastError='x'),
                      self.inactive(checkedAt=old), self.inactive(ok=False)):
            self.assertEqual(codex_quota.project(value, self.now), codex_quota.UNAVAILABLE)


    def test_signed_out_monthly_and_rate_limited(self):
        signed_out = self.inactive(subscription='signed_out')
        monthly = {'ok': True, 'available': True, 'stale': False, 'checkedAt': self.checked,
                   'weekly': None, 'mainWindowLabel': 'monthly', 'fiveHour': None, 'fiveHourStatus': 'none',
                   'mainWindow': {'remainingPercent': 100, 'resetAt': (self.now + dt.timedelta(days=29, hours=1)).isoformat()}}
        limited = {'ok': True, 'available': True, 'stale': False, 'checkedAt': self.checked,
                   'lastError': 'Claude usage rate limited', 'rateLimited': True,
                   'weekly': {'remainingPercent': 97}, 'fiveHour': {'remainingPercent': 84}}
        feed = status_stream.snapshot({'subsystems': {'codexQuota': monthly, 'claudeQuota': limited}}, self.now)
        label = ''.join(t for t, _ in provider_quotas.label_segments(provider_quotas.normalize(feed, self.now), self.now)[0])
        self.assertTrue(label.startswith('>_ M:100%↻29d1h ┃ ✻ 97%↻? 84%↻?'))
        self.assertIn('Monthly: 100%', codex_quota.details(feed['codexQuota'], self.now))
        feed = status_stream.snapshot({'subsystems': {'codexQuota': signed_out, 'claudeQuota': limited}}, self.now)
        label = ''.join(t for t, _ in provider_quotas.label_segments(provider_quotas.normalize(feed, self.now), self.now)[0])
        self.assertTrue(label.startswith('>_ signed out ┃ ✻ 97%'))
        # A non-rate-limit error still marks the reading stale.
        failed = {**limited, 'rateLimited': None, 'lastError': 'Claude usage failed'}
        self.assertEqual(codex_quota.project(failed, self.now)['status'], 'stale')
        self.assertEqual(codex_quota.project({**monthly, 'mainWindowLabel': '#{evil}'}, self.now)['mainLabel'], 'weekly')


class DualQuotaTmuxTests(unittest.TestCase):
    def setUp(self):
        self.socket = 'pi-desk-dual-quota-test-' + uuid.uuid4().hex
        patch = mock.patch.object(core, 'SOCKET', self.socket)
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(lambda: core.tmux('kill-server', check=False))
        self.name = 'viewer-' + 'b' * 32
        core.tmux('-f', '/dev/null', 'new-session', '-d', '-s', self.name, '-x', '184', '-y', '45', 'sleep 120')
        now = dt.datetime.now(dt.timezone.utc)
        self.value = {'codexQuota': sample(now), 'claudeQuota': sample(now)}
        self.value['claudeQuota']['weekly']['remainingPercent'] = 98

    def test_width_changes_keep_all_values_visible_and_panes_untouched(self):
        pane = core.tmux('list-panes', '-t', self.name, '-F', '#{pane_id}:#{pane_pid}').stdout
        previous = {}
        for width in (184, 80, 40, 120, 184):
            current = desktop.render_viewers({}, 0, previous, '',
                session_rows=f'{self.name}\t{width}\t1\t5\tround\n', quota=self.value)
            rows = current[self.name]
            expanded = [row_cells(core.tmux('display-message', '-p', '-t', self.name + ':0', '-F', row)
                                  .stdout.rstrip('\n')) for row in rows]
            text = ' '.join(legible(row) for row in expanded)
            for percent in ('68%', '91%', '98%'):
                self.assertIn(percent, text)
            self.assertEqual((text.count('>_'), text.count('✻')), (1, 1))
            # Resets drop only as the last inline step; extra rows keep them.
            self.assertIn(text.count('↻'), (0, 4) if len(rows) == 1 else (4,))
            for row in expanded:
                self.assertEqual(len(row), width)
            self.assertEqual(core.tmux('show-options', '-v', '-t', self.name, 'status').stdout.strip(),
                             str(len(rows)) if len(rows) > 1 else 'on')
            previous = current
        self.assertEqual(core.tmux('list-panes', '-t', self.name, '-F', '#{pane_id}:#{pane_pid}').stdout, pane)

    def test_warning_keeps_separate_row_and_idle_does_not_rewrite(self):
        rows = f'{self.name}\t80\t1\t5\tround\n'
        first = desktop.render_viewers({}, 0, {}, 'Test warning', session_rows=rows, quota=self.value)
        self.assertEqual(first[self.name][-1], 'Test warning')
        self.assertLessEqual(len(first[self.name]), 4)
        with mock.patch.object(desktop, 'apply_status_commands') as apply:
            desktop.render_viewers({}, 0, first, 'Test warning', session_rows=rows, quota=self.value)
        apply.assert_called_once_with([])


if __name__ == '__main__':
    unittest.main()
