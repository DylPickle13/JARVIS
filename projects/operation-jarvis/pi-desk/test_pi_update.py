"""Pi update indicator and F10 update+restart choice; isolated sockets, no agents."""
import datetime as dt
import fcntl
import io
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import termios
import threading
import time
import unittest
from unittest import mock
import uuid

import backend
import cli
import core
import desktop
import glass
import pi_update
import restart_status
import status_stream
from test_glass import legible, screen

ROOT = Path(__file__).resolve().parent
UPDATE = {'status': 'update', 'latest': '1.10.0', 'installed': '1.9.1', 'outdated': [],
          'running': {str(n): '1.9.1' for n in range(1, 11)}}
RESTART = {'status': 'restart', 'installed': '1.10.0', 'outdated': [2, 7],
           'running': {'1': '1.10.0', '2': '1.9.1', '7': '1.9.1'}}
QUOTA = {'codexQuota': {'status': 'unavailable'}, 'claudeQuota': {'status': 'unavailable'}}


class ProjectionTests(unittest.TestCase):
    def setUp(self):
        self.now = dt.datetime.now(dt.timezone.utc)
        rows = [{'sessionID': n, 'lifecycle': 'idle', 'piVersion': '1.9.1'} for n in range(1, 11)]
        self.data = {'subsystems': {
            'pi': {'ok': True, 'stale': False, 'updatedAt': self.now.isoformat(), 'mobileSessions': rows},
            'piUpdate': {'ok': True, 'stale': False, 'installedVersion': '1.9.1', 'latestVersion': '1.10.0',
                         'latestAgeSeconds': 120.0, 'latestStale': False, 'updateAvailable': True}}}

    def project(self):
        return status_stream.project_pi_update(self.data, self.now)

    def test_fresh_available_release_is_an_update(self):
        result = self.project()
        self.assertEqual((result['status'], result['latest'], result['installed'], result['outdated']),
                         ('update', '1.10.0', '1.9.1', []))
        self.assertEqual(status_stream.snapshot(self.data, self.now)['piUpdate'], result)
        self.assertLess(len(json.dumps(result)), 600)

    def test_installed_but_not_loaded_is_a_pending_restart(self):
        info = self.data['subsystems']['piUpdate']
        info.update(installedVersion='1.10.0', updateAvailable=False)
        rows = self.data['subsystems']['pi']['mobileSessions']
        for row in rows[:8]:
            row['piVersion'] = '1.10.0'
        del rows[9]['piVersion']  # Older extension: not evidence either way.
        result = self.project()
        self.assertEqual((result['status'], result['outdated']), ('restart', [9]))
        rows[8]['piVersion'] = '1.10.0'
        self.assertEqual(self.project()['status'], 'current')

    def test_unknown_failed_or_expired_checks_are_never_updates(self):
        info = self.data['subsystems']['piUpdate']
        for change in ({'latestStale': True}, {'latestAgeSeconds': 3 * 3600 + 1}, {'latestAgeSeconds': True},
                       {'latestAgeSeconds': None}, {'updateAvailable': None}, {'latestVersion': '1.10.0;x'}):
            with self.subTest(change=change):
                saved = dict(info)
                info.update(change)
                self.assertEqual(self.project()['status'], 'current')
                info.clear()
                info.update(saved)
        for change in ({'ok': False}, {'stale': True}, {'installedVersion': None},
                       {'installedVersion': '#[fg=red]1.9.1'}):
            with self.subTest(change=change):
                saved = dict(info)
                info.update(change)
                self.assertEqual(self.project(), {'status': 'unavailable'})
                info.clear()
                info.update(saved)
        del self.data['subsystems']['piUpdate']  # Older jarvisd: nothing to show.
        self.assertEqual(self.project(), {'status': 'unavailable'})

    def test_stale_session_rows_are_not_restart_evidence(self):
        self.data['subsystems']['piUpdate'].update(installedVersion='1.10.0', updateAvailable=False)
        self.data['subsystems']['pi']['stale'] = True
        self.assertEqual(self.project(), {'status': 'current', 'installed': '1.10.0',
                                          'outdated': [], 'running': {}})


class LabelTests(unittest.TestCase):
    def test_normalize_rejects_markup_and_inconsistent_states(self):
        self.assertEqual(pi_update.normalize(UPDATE)['latest'], '1.10.0')
        for value in (None, [], {'status': 'update', 'installed': '1.9.1', 'latest': '1.9.1'},
                      {'status': 'update', 'installed': '1.9.1', 'latest': '#[fg=red]2'},
                      {'status': 'nope', 'installed': '1.9.1'}, {'status': 'current', 'installed': 'x'}):
            with self.subTest(value=value):
                self.assertEqual(pi_update.normalize(value), {'status': 'unavailable'})
        self.assertEqual(pi_update.normalize({'status': 'restart', 'installed': '1.9.1', 'outdated': []})['status'],
                         'current')
        self.assertEqual(pi_update.normalize({**RESTART, 'outdated': [0, 11, True, 2, 2]})['outdated'], [2])

    def test_labels_glyphs_and_details(self):
        self.assertEqual(pi_update.glyph(UPDATE), ('↑', 'colour77'))
        self.assertEqual(pi_update.glyph(RESTART), ('↻', 'colour179'))
        self.assertIsNone(pi_update.glyph({'status': 'current', 'installed': '1.9.1'}))
        self.assertEqual(''.join(t for t, _ in pi_update.label_segments(UPDATE)), 'Pi ↑1.10.0')
        self.assertEqual(''.join(t for t, _ in pi_update.label_segments(RESTART)), 'Pi 1.10.0 ↻2/10')
        self.assertIn('F10 then u', pi_update.details(UPDATE))
        self.assertIn('1.9.1 ×10', pi_update.details(UPDATE))
        self.assertIn('#2, #7', pi_update.details(RESTART))

    def test_prompts_offer_u_only_for_an_update(self):
        command = pi_update.prompt(UPDATE, '/dev/ttys002')
        self.assertEqual(command[:7], ['command-prompt', '-b', '-1', '-t', '/dev/ttys002', '-p', command[6]])
        self.assertIn('u update Pi 1.9.1 → 1.10.0 + restart', command[6])
        self.assertNotIn(',', command[6])  # command-prompt splits prompts at commas
        template = command[7]
        self.assertEqual(template.count('--update'), 1)
        self.assertLess(template.index('--update'), template.index('%1,y}'))
        # The pressed key is only ever compared in formats, never given to a shell.
        for part in template.split('%1')[1:]:
            self.assertRegex(part, r'^,[uUyY]\}')
        restart = pi_update.prompt(RESTART, '/dev/ttys002')
        self.assertEqual(restart[:3], ['confirm-before', '-b', '-t'])
        self.assertIn('load Pi 1.10.0', restart[5])
        self.assertNotIn('--update', restart[6])
        plain = pi_update.prompt(None, '/dev/ttys002')
        self.assertEqual(plain[5], 'Restart all ten agents when idle? (y/n)')
        for client in ('', 'a b', '/dev/x";rm', None):
            with self.subTest(client=client), self.assertRaises(ValueError):
                pi_update.prompt(UPDATE, client)


class HeaderTests(unittest.TestCase):
    def test_no_indicator_leaves_header_unchanged(self):
        for width in (40, 90, 120, 184):
            for pi in (None, {'status': 'current', 'installed': '1.9.1'}, {'status': 'unavailable'}):
                with self.subTest(width=width, pi=pi):
                    self.assertEqual(desktop.responsive_selector({}, width, 3, 1, quota=QUOTA, pi=pi),
                                     desktop.responsive_selector({}, width, 3, 1, quota=QUOTA))
        self.assertEqual(desktop.selector({}, quota=QUOTA, pi={'status': 'unavailable'}),
                         desktop.selector({}, quota=QUOTA))

    def test_brand_glyph_and_label_are_clickable(self):
        bar = desktop.responsive_selector({}, 184, 3, 1, quota=QUOTA, pi=UPDATE)
        row = screen(bar, 1, 3)
        text = legible(row)
        self.assertTrue(text.startswith(' PI-DESK ↑    01'))
        self.assertEqual((row[9].text, row[9].fg, row[9].range),
                         ('↑', glass.tone(pi_update.UPDATE_COLOR), 'piupdate'))
        self.assertIsNone(row[8].range)
        self.assertIn('Pi ↑1.10.0   >_ unavailable   ✻ unavailable', text)
        self.assertEqual(bar.count('range=user|piupdate'), 2)
        restart = legible(screen(desktop.responsive_selector({}, 184, 3, 1, quota=QUOTA, pi=RESTART), 1, 3))
        self.assertTrue(restart.startswith(' PI-DESK ↻    01'))
        self.assertIn('Pi 1.10.0 ↻2/10', restart)

    def test_label_yields_before_quota_and_never_displaces_tabs(self):
        for width in range(30, 200, 7):
            for count in (1, 2, 3):
                with self.subTest(width=width, count=count):
                    plain, marked = (legible(screen(desktop.responsive_selector(
                        {}, width, count, 5, quota=QUOTA, pi=pi), 5, count)) for pi in (None, UPDATE))
                    self.assertEqual(len(marked), width)
                    # Same session tabs; never sliding tabs just for the glyph.
                    self.assertEqual('‹' in marked or '›' in marked, '‹' in plain or '›' in plain)
                    for n in range(1, 11):
                        self.assertEqual(f'{n:02d}' in marked, f'{n:02d}' in plain)
        choices = [(size, {target for target, _ in sections})
                   for size, sections in desktop.footer_choices(QUOTA, UPDATE)]
        self.assertEqual(choices[0][0], max(size for size, _ in choices))
        # In any given space the Pi label never appears at the quota's expense.
        for available in range(choices[0][0] + 1):
            shown = next(sections for size, sections in choices if size <= available)
            fits = any('quotas' in sections and size <= available for size, sections in choices)
            self.assertEqual('quotas' in shown, fits, available)

    def test_render_publishes_option_only_when_changed(self):
        with mock.patch.object(desktop, 'apply_status_commands') as apply:
            desktop.render_viewers({}, 0, {}, '', session_rows='', global_rows=None, pi_payload='{"x":1}')
            self.assertIn(['set-option', '-g', pi_update.OPTION, '{"x":1}'], apply.call_args.args[0])
            desktop.render_viewers({}, 0, {}, '', session_rows='', global_rows=None)
            self.assertFalse(any(pi_update.OPTION in command for command in apply.call_args.args[0]))


class DispatchTests(unittest.TestCase):
    def test_click_and_shortcut_open_one_client_prompt(self):
        responses = {'list-clients': '42\t/dev/ttys009\n', 'show-options': json.dumps(UPDATE) + '\n'}
        calls = []
        def tmux(*args, check=True):
            calls.append(args)
            return mock.Mock(stdout=responses.get(args[0], ''))
        with mock.patch.object(desktop, 'tmux', side_effect=tmux):
            self.assertEqual(desktop.dispatch(['click', 'piupdate', '42']), 0)
            self.assertEqual(calls[-1][:5], ('command-prompt', '-b', '-1', '-t', '/dev/ttys009'))
            self.assertEqual(desktop.dispatch(['restart-prompt', '42']), 0)
            self.assertEqual(calls[-1][0], 'command-prompt')
            responses['show-options'] = '\n'
            desktop.dispatch(['restart-prompt', '42'])
            self.assertEqual(calls[-1][0], 'confirm-before')
            calls.clear()
            self.assertEqual(desktop.dispatch(['restart-prompt', '7']), 0)  # vanished client
            self.assertEqual([call[0] for call in calls], ['list-clients'])
            self.assertEqual(desktop.dispatch(['restart-prompt', 'oops']), 0)

    def test_feed_accepts_additive_field_and_old_hosts(self):
        with mock.patch.object(core, 'load', return_value=backend.Backend()):
            feed = core.StatusFeed()
        read_fd, write_fd = os.pipe()
        process = mock.Mock(stdout=os.fdopen(read_fd, 'rb'))
        try:
            with mock.patch.object(core.subprocess, 'Popen', return_value=process), \
                 mock.patch.object(core.time, 'monotonic', return_value=100) as clock:
                os.write(write_fd, json.dumps({'1': 'idle', 'piUpdate': UPDATE}).encode() + b'\n')
                feed.poll()
                self.assertEqual(feed.pi_update['latest'], '1.10.0')
                os.write(write_fd, b'{"1":"idle"}\n')
                feed.poll()
                self.assertEqual(feed.pi_update, {'status': 'unavailable'})
                os.write(write_fd, json.dumps({'piUpdate': UPDATE}).encode() + b'\n')
                feed.poll()
                clock.return_value = 113  # watchdog: stale feed hides the indicator
                feed.poll()
                self.assertEqual(feed.pi_update, {'status': 'unavailable'})
        finally:
            feed.close()
            os.close(write_fd)


class RestartModeTests(unittest.TestCase):
    def test_backend_and_cli_route_update(self):
        local = backend.Backend(mode='local')
        self.assertEqual(local.restart(update=True)[-1], '--update-pi')
        self.assertNotIn('--update-pi', local.restart())
        remote = backend.Backend()
        self.assertIn("'--update-pi'", remote.restart(interactive=True, update=True)[-1])
        with mock.patch.object(cli.sys, 'argv', ['pi-desk', 'restart', '--confirmed', '--update', '--client', 'c']), \
             mock.patch('restart_status.run', return_value=0) as run:
            self.assertEqual(cli.main(), 0)
        run.assert_called_once_with(client='c', update=True)
        with mock.patch.object(cli.sys, 'argv', ['pi-desk', '--update']), self.assertRaises(SystemExit):
            cli.main()
        with mock.patch.object(cli, 'load') as load, \
             mock.patch.object(cli.subprocess, 'run', return_value=mock.Mock(returncode=0)), \
             mock.patch.object(cli.sys.stdin, 'isatty', return_value=False):
            cli.restart(dry_run=True, update=True)
        load.return_value.restart.assert_called_once_with(True, update=True)

    def test_update_never_starts_under_a_running_restart(self):
        with tempfile.TemporaryDirectory() as directory, \
                mock.patch.object(restart_status, 'STATE', Path(directory)), \
                mock.patch.object(restart_status, 'notify') as notify, \
                mock.patch.object(restart_status.socket, 'socket') as control, \
                mock.patch.object(restart_status.subprocess, 'Popen') as spawn:
            (Path(directory) / 'restart.log').write_text('slot 2: ready (PID 1->2)\n')
            with (Path(directory) / 'restart.lock').open('a') as lock:
                restart_status.fcntl.flock(lock, restart_status.fcntl.LOCK_EX | restart_status.fcntl.LOCK_NB)
                self.assertEqual(restart_status.run(client='/dev/c', update=True), 0)
            notify.assert_called_once_with('Restart already in progress; Pi update not started.', '/dev/c')
            control.assert_not_called()  # no ready-slot requeue either
            spawn.assert_not_called()

    def test_update_progress_and_completion(self):
        output = ('update: updating Pi 1.9.1…\nupdate-log: Updating managed pi installation...\n'
                  'update: installed Pi 1.10.0 (was 1.9.1); restarting sessions\n'
                  'slot 1: queued; waiting for idle\nslot 1: ready (PID 1->2, x.jsonl)\n')
        with tempfile.TemporaryDirectory() as directory, \
                mock.patch.object(restart_status, 'STATE', Path(directory)), \
                mock.patch.object(restart_status, 'load') as load, \
                mock.patch.object(restart_status, 'publish', wraps=restart_status.publish) as publish, \
                mock.patch.object(restart_status.subprocess, 'Popen') as spawn:
            load.return_value.restart.return_value = ['helper']
            spawn.return_value = mock.Mock(stdout=io.StringIO(output), wait=mock.Mock(return_value=0))
            self.assertEqual(restart_status.run(update=True), 0)
            load.return_value.restart.assert_called_once_with(interactive=True, update=True)
            shown = [call.args[0] for call in publish.call_args_list]
            self.assertIn('updating Pi 1.9.1…', shown)
            self.assertFalse(any('managed pi installation' in text for text in shown))
            self.assertEqual(shown[-1], 'Complete — Pi 1.10.0; all sessions ready.')
            self.assertIn('update-log: Updating managed', (Path(directory) / 'restart.log').read_text())
        progress = restart_status.Progress()
        progress.update('update: Pi 1.10.0 is already the latest; restarting sessions')
        self.assertEqual(progress.summary(), 'Pi 1.10.0 is already the latest; restarting sessions')

    def test_refusal_is_shown_instead_of_update_text(self):
        output = ('update: updating Pi 1.9.1…\n'
                  'JARVIS Pi restart refused: Pi update failed (exit 1); no sessions were restarted\n')
        with tempfile.TemporaryDirectory() as directory, \
                mock.patch.object(restart_status, 'STATE', Path(directory)), \
                mock.patch.object(restart_status, 'load'), \
                mock.patch.object(restart_status.subprocess, 'Popen') as spawn:
            spawn.return_value = mock.Mock(stdout=io.StringIO(output), wait=mock.Mock(return_value=1))
            self.assertEqual(restart_status.run(update=True), 1)
            self.assertIn('Pi update failed (exit 1); no sessions were restarted', restart_status.status_line())


@unittest.skipUnless(shutil.which('tmux'), 'tmux not installed')
class PromptKeyTests(unittest.TestCase):
    """The real one-key prompt and F10 switch in a private PTY client."""

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.socket = 'pi-desk-update-test-' + uuid.uuid4().hex
        self.env = dict(os.environ, TERM='xterm-256color')
        self.env.pop('TMUX', None)
        self.env.pop('TMUX_PANE', None)
        self.addCleanup(lambda: self.tmux('kill-server', check=False))
        self.tmux('-f', '/dev/null', 'new-session', '-d', '-s', 'prompt', '-x', '120', '-y', '20', 'sleep 120')
        # Replace only the two dispatch actions so no helper or restart can run.
        config = (ROOT / 'config/tmux.conf').read_text()
        config = config.replace(
            'run-shell -b \'python3 "$HOME/.local/share/pi-desk/desktop.py" restart-prompt "#{client_pid}" >/dev/null 2>&1 || true\'',
            'set-option -g @test-f10 prompt')
        config = config.replace(
            '\'run-shell -b "\\"$HOME/.local/bin/pi-desk\\" restart --confirmed --client \\"#{client_name}\\" >>\\"$HOME/.local/state/pi-desk/restart-dispatch.log\\" 2>&1 || true"\'',
            '\'set-option -g @test-f10 confirmed\'')
        self.assertEqual(config.count('@test-f10 prompt'), 2)
        self.assertEqual(config.count('@test-f10 confirmed'), 2)
        private = Path(self.directory.name) / 'config.tmux'
        private.write_text(config)
        self.tmux('source-file', str(private))
        self.master, slave = os.openpty()
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack('HHHH', 20, 120, 0, 0))
        self.client = subprocess.Popen(['tmux', '-L', self.socket, 'attach-session', '-t', '=prompt'],
                                       stdin=slave, stdout=slave, stderr=slave, env=self.env)
        os.close(slave)
        self.addCleanup(self.close)
        threading.Thread(target=self.drain, daemon=True).start()
        self.wait(lambda: self.client_name())

    def drain(self):
        try:
            while os.read(self.master, 65536):
                pass
        except OSError:
            pass

    def close(self):
        self.client.terminate()
        try:
            self.client.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self.client.kill()
        os.close(self.master)

    def tmux(self, *args, check=True):
        return subprocess.run(['tmux', '-L', self.socket, *args], capture_output=True, text=True,
                              timeout=5, check=check, env=self.env)

    def client_name(self):
        return self.tmux('list-clients', '-F', '#{client_name}', check=False).stdout.strip()

    def option(self, name):
        return self.tmux('show-options', '-gqv', name).stdout.strip()

    def wait(self, condition, timeout=3):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if condition():
                return True
            time.sleep(.05)
        self.fail('condition not reached')

    def press(self, data):
        time.sleep(.2)
        os.write(self.master, data)
        time.sleep(.3)

    def test_one_key_prompt_routes_only_u_and_y(self):
        test_dispatch = lambda client, update: f"set-option -g @test-choice {'update' if update else 'restart'}"
        for key, expected in ((b'u', 'update'), (b'U', 'update'), (b'y', 'restart'), (b'n', ''),
                              (b'"', ''), (b'\x1b', ''), (b'x', '')):
            with self.subTest(key=key):
                self.tmux('set-option', '-gu', '@test-choice')
                with mock.patch.object(pi_update, 'dispatch', side_effect=test_dispatch):
                    command = pi_update.prompt(UPDATE, self.client_name())
                self.tmux(*command)
                self.press(key)
                if expected:
                    self.wait(lambda: self.option('@test-choice') == expected)
                else:
                    time.sleep(.3)
                    self.assertEqual(self.option('@test-choice'), '')
                if key == b'\x1b':
                    time.sleep(1.5)  # tmux briefly holds a lone Escape before the next key

    def test_f10_switches_on_the_monitor_option(self):
        self.tmux('set-option', '-g', pi_update.OPTION, '')
        self.press(b'\x1b[21~')  # F10
        self.press(b'y')
        self.wait(lambda: self.option('@test-f10') == 'confirmed')
        self.tmux('set-option', '-g', pi_update.OPTION, json.dumps(UPDATE))
        self.press(b'\x1b[21~')
        self.wait(lambda: self.option('@test-f10') == 'prompt')


if __name__ == '__main__':
    unittest.main()
