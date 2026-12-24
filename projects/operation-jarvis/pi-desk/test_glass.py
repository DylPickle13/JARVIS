"""Glass header paint: exact columns, focus, click ranges and contrast. No agents."""
import datetime as dt
import fcntl
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import termios
import threading
import time
import unittest
import uuid
from typing import NamedTuple
from unittest import mock

import backend
import codex_quota
import core
import desktop
import glass
import install
import layout
import pi_update
import provider_quotas
import workspace

CAPS = ''.join(glass.CAPS.values())
STATES = dict(zip(map(str, range(1, 11)), ('idle', 'running', 'new', 'compacting', 'offline',
                                          'unknown', 'idle', 'new', 'running', 'idle')))


class Cell(NamedTuple):
    text: str
    fg: str
    bg: str
    bold: bool
    range: str | None


def split(text, count):
    """Split at top-level commas, as tmux does: skip nested formats and escapes."""
    parts, depth, start, i = [], 0, 0, 0
    while i < len(text):
        if text.startswith('#{', i):
            depth += 1
            i += 1
        elif text[i] == '#' and text[i + 1:i + 2] in (',', '#', '}'):
            i += 1
        elif text[i] == '}':
            depth -= 1
        elif text[i] == ',' and depth == 0 and len(parts) < count - 1:
            parts.append(text[start:i])
            start = i + 1
        i += 1
    return parts + [text[start:]]


def expand(text, values):
    """Evaluate the few tmux formats the header uses (proved against tmux below)."""
    out, i = [], 0
    while i < len(text):
        if text.startswith('#{', i):
            depth, end = 1, i + 2
            while depth:
                if text.startswith('#{', end):
                    depth += 1
                    end += 1
                elif text[end] == '#' and text[end + 1] in ',#}':
                    end += 1
                elif text[end] == '}':
                    depth -= 1
                end += 1
            body = text[i + 2:end - 1]
            if body.startswith('?'):
                condition, yes, no = split(body[1:], 3)
                body = expand(yes if expand(condition, values) not in ('', '0') else no, values)
            elif body.startswith('@'):
                body = str(values[body])
            else:
                operator, _, operands = body.partition(':')
                a, b = (expand(part, values) for part in split(operands, 2))
                body = str(int({'==': lambda: a == b, '&&': lambda: a == '1' == b,
                                'e|>=': lambda: int(a) >= int(b),
                                'e|<=': lambda: int(a) <= int(b)}[operator]()))
            out.append(body)
            i = end
        elif text[i] == '#' and text[i + 1:i + 2] in (',', '#', '}'):
            out.append(text[i + 1])
            i += 2
        else:
            out.append(text[i])
            i += 1
    return ''.join(out)


def options(selected, count):
    group = layout.group(selected, count)
    return {'@pi-desk-session': selected, '@pi-desk-first': group[0], '@pi-desk-end': group[-1]}


def row_cells(expanded):
    """Positioned cells of an expanded row; its three alignments fill it exactly."""
    row, fg, bg, bold, target = [], '', '', False, None
    for style, text in re.findall(r'#\[([^\]]*)\]|(%%|.)', expanded):
        if text:
            row.append(Cell(text[0], fg, bg, bold, target))
        for item in style.split(','):
            if item.startswith('fg='):
                fg = item[3:]
            elif item.startswith('bg='):
                bg = item[3:]
            elif item in ('bold', 'nobold'):
                bold = item == 'bold'
            elif item.startswith('range=user|'):
                target = item[11:]
            elif item == 'norange':
                target = None
    return row


def screen(bar, selected, count):
    return row_cells(expand(bar, options(selected, count)))


def legible(row):
    """What is legible: capsule ends read as blanks."""
    return ''.join(' ' if cell.text in CAPS else cell.text for cell in row)


def targets(row):
    return list(dict.fromkeys(cell.range for cell in row if cell.range))


def contrast(first, second):
    def luminance(color):
        channels = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
        return sum(c * weight for c, weight in zip(linear, (0.2126, 0.7152, 0.0722)))
    low, high = sorted((luminance(first), luminance(second)))
    return (high + .05) / (low + .05)


def quotas(weekly=66, five_hour=93):
    now = dt.datetime.now(dt.timezone.utc)

    def window(percent, hours):
        return {'remainingPercent': percent,
                'resetAt': (now + dt.timedelta(hours=hours, minutes=30)).isoformat()}
    value = {'status': 'live', 'checkedAt': now.isoformat(), 'mainLabel': 'weekly',
             'weekly': window(weekly, 114), 'fiveHour': window(five_hour, 3)}
    return {'codexQuota': value, 'claudeQuota': value}


UPDATE = {'status': 'update', 'installed': '1.9.1', 'latest': '1.10.0', 'outdated': []}
WIDTHS = (1, 2, 3, 4, 5, 8, 9, 20, 29, 30, 31, 40, 49, 50, 51, 52, 53, 54, 55, 70, 88, 89, 99,
          100, 110, 118, 119, 120, 134, 150, 159, 160, 161, 184, 240)


class PaintTests(unittest.TestCase):
    def test_every_width_is_filled_and_keeps_tab_columns_and_click_targets(self):
        for width in WIDTHS:
            for count in (1, 2, 3):
                for selected in (1, 5, 10):
                    for quota, pi in ((None, None), (quotas(), None), (quotas(), UPDATE)):
                        with self.subTest(width=width, count=count, selected=selected, pi=bool(pi)):
                            bar = desktop.responsive_selector(STATES, width, count, selected, frame=1,
                                                              quota=quota, pi=pi, caps='round')
                            row = screen(bar, selected, count)
                            self.assertEqual(len(row), width)
                            shown = legible(row)
                            for n in range(1, 11):
                                tab = [x for x, cell in enumerate(row) if cell.range == str(n)]
                                if not tab or width < 4:
                                    continue
                                # All but the final blank, which tmux itself adds to the range.
                                self.assertEqual(tab, list(range(tab[0], tab[0] + (5 if width >= 100 else 3))))
                                icon = desktop.status_icon(STATES[str(n)], 1)[0]
                                expected = f' {n:02d} {icon} ' if width >= 100 else f'{n:02d}{icon} '
                                self.assertEqual(shown[tab[0]:tab[-1] + 2], expected)
                            self.assertIn(str(selected), targets(row))

    def test_bead_marks_only_the_focused_number_and_follows_tmux_focus(self):
        for width, count in ((184, 3), (134, 3), (110, 2), (80, 1), (40, 1), (3, 1)):
            for selected in range(1, 11):
                bar = desktop.responsive_selector(STATES, width, count, selected, caps='round')
                bead = [cell for cell in screen(bar, selected, count) if cell.bg == glass.BEAD]
                self.assertEqual(''.join(cell.text for cell in bead), f'{selected:02d}')
                self.assertTrue(all(cell.bold and cell.fg == glass.INK for cell in bead))
        # The same markup, re-evaluated by tmux after Ctrl+arrow, needs no redraw
        # from Python: bead and lit capsule move together.
        bar = desktop.responsive_selector(STATES, 184, 3, 4, caps='round')
        for selected in range(1, 11):
            row = screen(bar, selected, 3)
            self.assertEqual(''.join(cell.text for cell in row if cell.bg == glass.BEAD), f'{selected:02d}')
            lit = {cell.range for x, cell in enumerate(row) if cell.range
                   and cell.bg == glass.shades(184, glass.LIT)[x]}
            self.assertEqual(lit, {str(n) for n in layout.group(selected, 3)})

    def test_text_meets_vscode_contrast_at_every_position_and_state(self):
        # VS Code recolours text under 4.5:1. It exempts cap and line glyphs.
        readings = (quotas(), quotas(12, 5), {'codexQuota': {'status': 'stale'}, 'claudeQuota': None})
        for width, count in ((240, 3), (184, 3), (134, 3), (110, 2), (80, 1), (40, 1)):
            for selected in (1, 5, 10):
                for shift in range(6):
                    states = {str(n): tuple(desktop.COLORS)[(n + shift) % 6] for n in range(1, 11)}
                    for quota in readings:
                        rows = [screen(desktop.responsive_selector(
                            states, width, count, selected, quota=quota, pi=UPDATE, caps='round'), selected, count)]
                        rows += [row_cells(row) for row in desktop.quota_rows(quota, width, 'round')]
                        for cell in (cell for row in rows for cell in row):
                            if cell.text not in CAPS + ' ':
                                self.assertGreaterEqual(contrast(cell.fg, cell.bg), 4.5, cell)

    def test_square_caps_change_only_the_ends(self):
        for width, count in ((184, 3), (134, 3), (90, 2), (40, 1)):
            bars = [desktop.responsive_selector(STATES, width, count, 5, quota=quotas(), caps=caps)
                    for caps in ('round', 'square')]
            rounded, square = (screen(bar, 5, count) for bar in bars)
            self.assertFalse(any(cap in bars[1] for cap in CAPS))
            self.assertEqual(legible(rounded), legible(square))
            self.assertEqual([cell.range for cell in rounded], [cell.range for cell in square])
            for before, after in zip(rounded, square):
                if before.text in CAPS:
                    self.assertEqual((after.text, after.bg), (' ', before.fg))
                else:
                    self.assertEqual(before, after)

    def test_caps_follow_the_terminal_with_an_override(self):
        for environ, expected in (({'TERM_PROGRAM': 'vscode'}, 'round'), ({}, 'square'),
                                  ({'TERM_PROGRAM': 'Apple_Terminal'}, 'square'),
                                  ({'TERM_PROGRAM': 'vscode', 'PI_DESK_CAPS': 'square'}, 'square'),
                                  ({'PI_DESK_CAPS': 'round'}, 'round'),
                                  ({'TERM_PROGRAM': 'vscode', 'PI_DESK_CAPS': '#{evil}'}, 'round')):
            self.assertEqual(glass.cap_style(environ), expected)
        self.assertIn('glass.py', install.FILES)

    def test_every_flat_colour_has_a_glass_tone(self):
        flat = {f'colour{color}' if isinstance(color, int) else color for color in desktop.COLORS.values()}
        flat |= {codex_quota.GREY, codex_quota.ACCENT, codex_quota.CRITICAL,
                 pi_update.UPDATE_COLOR, pi_update.RESTART_COLOR}
        flat |= {color for _, _, marks in provider_quotas.PROVIDERS for _, color in marks}
        self.assertEqual(flat - set(glass.TONES), set())
        # tmux would expand #D or #F as an alias outside a style.
        for color in (*glass.TONES.values(), glass.BEAD, glass.ALERT, glass.BRAND, *glass.shades(184, glass.LIT)):
            self.assertRegex(color, r'^#[0-9a-f]{6}(,bold)?$')

    def test_only_a_critical_quota_is_painted_as_an_alert(self):
        bar = desktop.responsive_selector({}, 184, 3, 5, quota=quotas(29, 30), caps='round')
        alert = [cell for cell in screen(bar, 5, 3) if cell.bg == glass.ALERT]
        self.assertEqual(''.join(cell.text for cell in alert), '29%29%')
        self.assertTrue(all(cell.range == 'quotas' for cell in alert))

    def test_shortcut_keys_stand_out_from_their_labels(self):
        row = screen(desktop.responsive_selector({}, 184, 3, 5), 5, 3)
        shown = legible(row)
        for key, label in (('F10', ' Restart'), ('Ctrl + ←/→', ' Switch')):
            x = shown.index(key + label)
            self.assertEqual({(cell.fg, cell.bold) for cell in row[x:x + len(key)]}, {(glass.INK, True)})
            self.assertEqual({(cell.fg, cell.bold) for cell in row[x + len(key):x + len(key + label)]},
                             {(glass.tone(codex_quota.GREY), False)})

    def test_growing_and_shrinking_windows_reuse_a_stale_row_safely(self):
        # Until the next snapshot tmux re-aligns the old row: labels stay pinned
        # right, the centred gap is trimmed first, and new cells use the fill.
        bar = desktop.responsive_selector({}, 184, 3, 5, quota=quotas(), caps='round')
        self.assertTrue(bar.startswith(f'#[align=left,norange,fill={glass.shades(184, 0)[92]}]'))
        left, centre, right = re.split(r'#\[align=(?:centre|right),norange\]', bar)
        self.assertEqual(set(legible(row_cells(expand(centre, options(5, 3))))), {' '})
        self.assertIn('F10 Restart', legible(row_cells(right)))

    def test_opening_strip_matches_the_finished_header(self):
        for width in (1, 29, 30, 184):
            row = row_cells(glass.opening(width))
            self.assertEqual(len(row), width)
            self.assertEqual(legible(row).strip(), 'PI-DESK' if width >= 30 else '')
            self.assertEqual([cell.bg for cell in row], list(glass.shades(width, glass.STRIP)))


@unittest.skipUnless(shutil.which('tmux'), 'tmux not installed')
class GlassTmuxTests(unittest.TestCase):
    def setUp(self):
        for patch in (mock.patch.object(core, 'SOCKET', 'pi-desk-glass-test-' + uuid.uuid4().hex),
                      mock.patch.object(core, 'connection_command', return_value='sleep 120')):
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(lambda: core.tmux('kill-server', check=False))

    def test_tmux_expands_headers_exactly_as_the_test_evaluator_does(self):
        name = workspace.create(1, 184, 45)
        for width, count in ((184, 3), (110, 2), (80, 1), (62, 3), (40, 2), (3, 1)):
            for selected in (1, 5, 10):
                values = options(selected, count)
                core.tmux(*[part for key, value in values.items() for part in
                            ('set-option', '-p', '-t', name + ':0.0', key, str(value), ';')][:-1])
                bar = desktop.responsive_selector(STATES, width, count, selected, quota=quotas(),
                                                  pi=UPDATE, caps='round')
                actual = core.tmux('display-message', '-p', '-t', name + ':0.0', bar).stdout.rstrip('\n')
                # Like status-format, this passes through strftime: %% prints one %.
                self.assertEqual(actual, expand(bar, values).replace('%%', '%'))

    def test_every_cell_of_a_tab_clicks_that_session_and_no_other(self):
        # A real mouse on a real viewer: tmux's own idea of where a range ends
        # decides this, so markup alone cannot prove it.
        core.tmux('new-session', '-d', '-s', 'keep', 'sleep 120')
        for button in (1, 2):
            for place in ('Status', 'StatusDefault'):  # Default: a cell outside every range.
                core.tmux('bind-key', '-n', f'MouseDown{button}{place}', 'set-option', '-gaF',
                          '@clicked', '#{mouse_status_range},')
        for width, count in ((184, 3), (110, 2), (90, 2), (60, 1), (40, 1)):
            with self.subTest(width=width):
                name = workspace.create(5, width, 30)
                bar = desktop.render_viewers(STATES, 0, {}, '')[name][0]
                row = screen(bar, 5, count)
                tab_width = 6 if width >= 100 else 4
                expected = [''] * width
                for n in range(1, 11):
                    first = next((x for x, cell in enumerate(row) if cell.range == str(n)), None)
                    if first is not None:
                        expected[first:first + tab_width] = [str(n)] * tab_width
                last = max(x for x, target in enumerate(expected) if target)
                clicked = self.click(name, width, range(min(last + 2, width)))
                self.assertEqual(clicked, expected[:len(clicked)])

    def click(self, name, width, columns):
        """Click each column of the top row; return the range tmux reports for it."""
        master, slave = os.openpty()
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack('HHHH', 30, width, 0, 0))
        viewer = subprocess.Popen(['tmux', '-L', core.SOCKET, 'attach-session', '-t', '=' + name],
                                  stdin=slave, stdout=slave, stderr=slave,
                                  env=dict(backend.clean_environment(), TERM='xterm-256color'))
        output = bytearray()

        def drain():
            try:
                while data := os.read(master, 65536):
                    output.extend(data)
            except OSError:
                pass
        threading.Thread(target=drain, daemon=True).start()

        def wait(condition):
            for _ in range(300):
                if condition():
                    return
                time.sleep(.01)
            self.fail('Isolated viewer did not respond')
        try:
            # Colour steps split the name, so compare what is legible.
            wait(lambda: b'PI-DESK' in re.sub(rb'\x1b\[[0-?]*[ -/]*[@-~]', b'', bytes(output)))
            core.tmux('set-option', '-g', '@clicked', '')
            for x in columns:
                # Alternate buttons: tmux turns repeated ones into double clicks.
                button = x % 2
                os.write(master, f'\x1b[<{button};{x + 1};1M\x1b[<{button};{x + 1};1m'.encode())

            def reported():
                return core.tmux('show-options', '-gv', '@clicked').stdout.strip().split(',')[:-1]
            wait(lambda: len(reported()) == len(columns))
            return reported()
        finally:
            viewer.terminate()
            viewer.wait(timeout=3)
            os.close(slave)
            os.close(master)

    def test_new_viewer_is_glass_before_the_monitor_can_see_it(self):
        with mock.patch.dict(os.environ, TERM_PROGRAM='vscode'):
            os.environ.pop('PI_DESK_CAPS', None)
            seen = []
            reconcile = workspace.reconcile

            def observe(name, *args, **kwargs):
                seen.append(core.tmux('show-options', '-v', '-t', name, 'status-format[0]').stdout.rstrip('\n'))
                # No capacity yet: the shared monitor skips this viewer entirely.
                self.assertEqual(desktop.render_viewers({}, 0, {}, ''), {})
                return reconcile(name, *args, **kwargs)
            with mock.patch.object(workspace, 'reconcile', side_effect=observe):
                name = workspace.create(1, 184, 45)
        self.assertEqual(seen, [glass.opening(184)])
        self.assertEqual(core.tmux('show-options', '-v', '-t', name, '@pi-desk-caps').stdout.strip(), 'round')
        self.assertTrue(any(cap in desktop.render_viewers({}, 0, {}, '')[name][0] for cap in CAPS))

    def test_title_pills_match_the_bead_and_the_viewers_caps(self):
        for caps, ends in (('round', CAPS), ('square', '  ')):
            with mock.patch.dict(os.environ, PI_DESK_CAPS=caps):
                name = workspace.create(5, 184, 45)
            border = core.tmux('show-options', '-gwv', 'pane-border-format').stdout.rstrip('\n')
            rows = core.tmux('list-panes', '-t', name + ':0', '-F', '#{pane_id}:#{@pi-desk-session}').stdout
            for pane, session in (row.split(':') for row in rows.splitlines()):
                label = row_cells(core.tmux('display-message', '-p', '-t', pane, border).stdout.rstrip('\n'))
                fill = glass.BEAD if session == '5' else '#3a3448'
                self.assertEqual(''.join(cell.text for cell in label), f' {ends[0]}Session {session}{ends[1]} ')
                name_cells = label[2:-2]
                self.assertEqual({(cell.fg, cell.bg, cell.bold) for cell in name_cells},
                                 {('#ffffff', fill, session == '5')})
                self.assertGreaterEqual(contrast('#ffffff', fill), 4.5)
                for cap in (label[1], label[-2]):
                    self.assertEqual(cap.fg if caps == 'round' else cap.bg, fill)

    def test_caps_are_one_cell_in_the_viewer_tmux(self):
        bundled = Path.home() / '.local/share/pi-desk/bin/tmux'
        binary = str(bundled) if bundled.is_file() else 'tmux'
        socket = ['-L', 'pi-desk-caps-test-' + uuid.uuid4().hex]
        self.addCleanup(subprocess.run, [binary, *socket, 'kill-server'], capture_output=True)
        subprocess.run([binary, *socket, '-f', str(core.ROOT / 'config/tmux.conf'), 'new-session', '-d',
                        '-x', '40', '-y', '5', f"printf '%s' '{CAPS}'; sleep 30"], check=True,
                       env={**os.environ, 'LANG': 'en_US.UTF-8'})
        for _ in range(100):
            column = subprocess.run([binary, *socket, 'display-message', '-p', '#{cursor_x}'],
                                    capture_output=True, text=True).stdout.strip()
            if column == '2':
                break
            time.sleep(.02)
        self.assertEqual(column, '2')


if __name__ == '__main__':
    unittest.main()
