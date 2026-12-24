#!/usr/bin/env python3
"""Persistent tmux selector with an optional warning row; no extra pane."""
import fcntl
import json
import os
from pathlib import Path
import subprocess
import signal
import shlex
import sys
import tempfile
import threading
import time

import workspace
from layout import RESIZE_DELAY, capacity, group as session_members, shape
from health import HealthMonitor
from backend import clean_environment
from tmux_runtime import command as tmux_command
import codex_quota
import glass
import provider_quotas
import pi_update
from core import ROOT, SOCKET, StatusFeed, GROUPS, ensure_group, session_group, tmux, prepare_workspace

STATE = Path.home() / '.local/state/pi-desk'
COLORS = {'running': 77, 'idle': 141, 'new': 80, 'compacting': '#8A8A8A',
          'offline': 245, 'unknown': 179}
ANIMATION_SECONDS = 0.08  # Match Pi TUI's default loader interval (80 ms).
SNAPSHOT_SECONDS = 0.5
SPINNER_FRAMES = ('⠋', '⠙', '⠹', '⠸', '⠼', '⠴', '⠦', '⠧', '⠇', '⠏')
ASCII_SPINNER_FRAMES = ('|', '/', '-', '\\')
STATE_ICONS = {'running': '●', 'compacting': '●', 'idle': '●',
               'new': '○', 'offline': '×', 'unknown': '?'}
ASCII_STATE_ICONS = {'running': '*', 'compacting': '*', 'idle': '.',
                     'new': 'o', 'offline': 'x', 'unknown': '?'}
# Each hint is (key, label) so the key can stand out from what it does.
HINTS = ((('F10', ' Restart'), ('Ctrl + ←/→', ' Switch')),
         (('F10', ''), ('Ctrl + ←/→', '')), (('F10', ' Restart'),), ())
DIVIDER_STYLE = '#[norange,fg=#8a8a8a,bg=#1e1e1e,nobold,nounderscore]'
HINT_STYLE = '#[norange,fg=colour245,bg=#1e1e1e,nobold,nounderscore]'
QUOTA_OPTION = '@pi-desk-codex-quota'


def footer_choices(quota, pi=None):
    """(cells, sections), longest first; a section is (click range, segments).

    Quota outranks the Pi update label, which outranks hints; none of them ever
    consumes space belonging to session tabs. Cells include one at each end and
    three between sections.
    """
    choices = provider_quotas.label_segments(quota) if quota is not None else ()
    click = 'quotas' if provider_quotas.is_bundle(quota) else 'codex'
    pi_label = pi_update.label_segments(pi)
    for segments in (*choices, ()):
        for update in ((pi_label, ()) if pi_label else ((),)):
            for hints in HINTS:
                sections = []
                if update:
                    sections.append(('piupdate', update))
                if segments:
                    sections.append((click, segments))
                sections.extend((None, ((key, glass.KEY), (label, codex_quota.GREY)))
                                for key, label in hints)
                size = sum(len(text) for _, section in sections for text, _ in section)
                yield size + max(0, 3 * len(sections) - 1), sections


def footer_candidates(quota, pi=None):
    """Flat markup for legacy groups, which size their header with formats."""
    for size, sections in footer_choices(quota, pi):
        rendered = []
        for target, segments in sections:
            if target is None:
                rendered.append(HINT_STYLE + ''.join(text for text, _ in segments))
                continue
            # status-format passes through strftime: literal % must be %%.
            label = ''.join(f'#[fg={foreground}]' + text.replace('%', '%%')
                            for text, foreground in segments)
            style = '' if target == 'piupdate' else f',fg={codex_quota.GREY}'
            reset = '#[norange]' if target == 'piupdate' else ''
            rendered.append(f'#[range=user|{target}{style}]{label}{reset}' + HINT_STYLE)
        edge = ' ' if sections else ''
        yield size, ('#[align=right,norange,fg=colour245,bg=#1e1e1e,nobold,nounderscore]'
                     + edge + (DIVIDER_STYLE + ' ┃ ').join(rendered) + edge)


def brand_marker(pi):
    """Clickable update/restart glyph after PI-DESK, like the oMLX update dot."""
    marker = pi_update.glyph(pi)
    if marker is None:
        return '', 0
    glyph, color = marker
    return (f'#[range=user|piupdate,fg={color}]{glyph}#[norange,fg=#D183E8] ', 2)

VIEWER_STATUS_FORMAT = ('#{session_name}\t#{window_width}\t'
                        '#{@pi-desk-capacity}\t#{@pi-desk-session}\t#{@pi-desk-caps}')
FOCUS_FORMAT = ('#{session_name}\t#{window_width}\t#{@pi-desk-capacity}\t'
                '#{@pi-desk-min-columns}\t#{@pi-desk-changing}\t#{window_index}\t'
                '#{P:#{pane_index}:#{@pi-desk-session}:#{pane_dead}|}')


def ready_focus(number, details):
    """Validate live pane order/liveness and current sizing policy, never a cache."""
    if len(details) != 7:
        return False
    _, width, count, minimum, changing, window, actual = details
    if not all(value.isdecimal() for value in (width, count, minimum)):
        return False
    count, minimum = int(count), int(minimum)
    if count not in (1, 2, 3) or not 20 <= minimum <= 300:
        return False
    return (changing == '0' and window == '0'
            and capacity(int(width), count, minimum) == count
            # tmux's pane loop may iterate by pane ID, not pane index. Match
            # indexed entries rather than mistaking loop order for visual order.
            and sorted(actual.split('|')) == sorted(shape(session_members(number, count)).split('|')))


def viewer_attach_command(group, environ=None):
    """Advertise OSC 8 per viewer, not for every xterm-256color terminal."""
    environ = os.environ if environ is None else environ
    command = tmux_command(SOCKET)
    if environ.get('TERM_PROGRAM') == 'vscode':
        command += ['-T', 'hyperlinks']
    return command + ['attach-session', '-t', '=' + group]


def session_number(value):
    if value not in tuple(str(n) for n in range(1, 11)):
        raise ValueError('Choose a session from 1 to 10')
    return int(value)


def last_session():
    live = tmux('show-options', '-gv', '@pi-desk-last', check=False).stdout.strip()
    if live in tuple(str(n) for n in range(1, 11)):
        return int(live)
    try:
        return session_number((STATE / 'last-session').read_text().strip())
    except (OSError, ValueError):
        return 1


def choose(number=None, client_pid=None, step=None):
    STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    # Serialize rapid mouse clicks and pane reconciliation.
    with (STATE / 'selection.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        client = None
        if client_pid is not None:
            clients = tmux('list-clients', '-F', '#{client_pid}\t#{client_name}\t#{pane_id}').stdout.splitlines()
            match = next((row.split('\t') for row in clients
                          if row.split('\t', 1)[0] == str(client_pid)), None)
            if match is None:
                raise ValueError('Display client is no longer connected')
            client = match[1]
            if step is not None:
                current = session_number(tmux('display-message', '-p', '-t', match[2],
                                              '#{@pi-desk-session}').stdout.strip())
                number = max(1, min(10, current + step))
        if client is not None:
            details = tmux('display-message', '-p', '-t', match[2],
                           FOCUS_FORMAT).stdout.rstrip('\n').split('\t')
            if len(details) >= 2 and workspace.is_viewer(details[0]):
                group = details[0]
                if ready_focus(number, details):
                    index = session_members(number, int(details[2])).index(number)
                    tmux('select-pane', '-t', f'{group}:0.{index}', ';',
                         'set-option', '-g', '@pi-desk-last', str(number))
                    save_selection(number, publish=False)
                else:
                    workspace.reconcile(group, number, int(details[1]))
                    save_selection(number)
                return group
        key, index = session_group(number)
        group = f'group-{key}'
        existing = tmux('list-panes', '-t', f'{group}:0', '-F',
                        '#{@pi-desk-session}:#{pane_dead}', check=False)
        if existing.returncode or existing.stdout.splitlines() != [f'{n}:0' for n in GROUPS[key]]:
            group = ensure_group(key)
        tmux('select-pane', '-t', f'{group}:0.{index}')
        if client is not None:
            tmux('switch-client', '-c', client, '-t', '=' + group)
        save_selection(number)
    return group


def write_selection(value):
    # Caller holds selection.lock; avoid rewriting an unchanged selection.
    if value not in tuple(str(n) for n in range(1, 11)):
        return
    target = STATE / 'last-session'
    if target.exists() and target.read_text().strip() == value:
        return
    temporary = STATE / 'last-session.tmp'
    temporary.write_text(value + '\n')
    os.replace(temporary, target)


def save_selection(number, publish=True):
    # Focus-only navigation already publishes in the same queue as select-pane.
    if publish:
        tmux('set-option', '-g', '@pi-desk-last', str(number))
    write_selection(str(number))


def animation_frame(now=None):
    now = time.monotonic() if now is None else now
    return int(now / ANIMATION_SECONDS)


def working(states):
    return (os.environ.get('PI_DESK_SPINNER') != 'off'
            and any(state in ('running', 'compacting') for state in states.values()))


def tab_style(number, visible):
    active = '#{==:#{@pi-desk-session},' + str(number) + '}'
    background = '#1e1e1e'
    foreground = '#{?' + active + ',##D183E8,#{?' + visible + ',##B28CBD,colour252}}'
    attributes = ('#{?' + active + ',bold,nobold},'
                  '#{?' + active + ',underscore,nounderscore}')
    return background, foreground, attributes


def status_icon(state, frame):
    """(glyph, flat colour) for a lifecycle state in this animation frame."""
    color = COLORS.get(state, COLORS['unknown'])
    color = f'colour{color}' if isinstance(color, int) else color
    mode = os.environ.get('PI_DESK_SPINNER', 'unicode')
    icons = ASCII_STATE_ICONS if mode == 'ascii' else STATE_ICONS
    glyph = icons.get(state, icons['unknown'])
    if state in ('running', 'compacting') and mode != 'off':
        frames = ASCII_SPINNER_FRAMES if mode == 'ascii' else SPINNER_FRAMES
        # Both busy states match Pi; lifecycle colour distinguishes compaction.
        glyph = frames[frame % len(frames)]
    return glyph, color


def status_indicator(state, frame, background):
    glyph, color = status_icon(state, frame)
    # Indicators and padding share the flat header background. Number-only focus
    # decoration must never leak into lifecycle glyphs or neighbouring controls.
    return f'#[fg={color},bg={background},nobold,nounderscore]{glyph} '


def selector(states, *, frame=0, quota=None, pi=None):
    marker, marker_width = brand_marker(pi)
    parts = ['#[align=left,norange,fg=#D183E8,bg=#1e1e1e,nobold,nounderscore] PI-DESK ' + marker
             + '#[fg=#8a8a8a]#{?#{e|>=:#{client_width},' + str(86 + marker_width) + '},┃ ,}']
    for n in range(1, 11):
        key, _ = session_group(n)
        group = '#{==:#{session_name},group-' + key + '}'
        background, foreground, attributes = tab_style(n, group)
        dot = status_indicator(states.get(str(n)), frame, background)
        parts.append(f'#[range=user|{n},bg={background},fg={foreground},nobold,nounderscore] '
                     f'#[{attributes}]{n:02d}#[nobold,nounderscore] '
                     f'{dot}#[norange,bg=#1e1e1e,nobold,nounderscore]')
        if n in (3, 6, 9):
            parts.append('#[fg=#8a8a8a] ┃ ')
        elif n != 10:
            parts.append(' ')
    # Legacy groups still use client-width formats rather than viewer metadata.
    right = ''
    used = 11 + 10 * 6 + 3 * 3 + 6 + marker_width
    for size, markup in reversed(list(footer_candidates(quota, pi))):
        # Nested branches may pass through strftime repeatedly; generate
        # literal % only after those passes. Compare widths numerically.
        escaped = markup.replace(',', '#,').replace('%%', '#{a:37}')
        right = '#{?#{e|>=:#{client_width},' + str(used + size) + '},' + escaped + ',' + right + '}'
    parts.append(right)
    return ''.join(parts)


def responsive_selector(states, width, count, selected, *, frame=0, quota=None, pi=None,
                        caps='square'):
    """Fit actual terminal cells; retain clickable numbers even on tiny displays.

    Capsule ends only ever use blank cells: padding, separators or the free gap.
    """
    width = max(1, width)
    pen = glass.Pen(width, caps)
    compact = width < 100
    brand = glass.brand(width)
    pad = 0 if compact else 1
    tab_width = 4 + 2 * pad
    separator = 1 + 2 * pad
    boundaries = tuple(n for n in range(1, 10) if count > 1 and n % count == 0)
    total = len(brand) + 10 * tab_width + len(boundaries) * separator
    # Decoration must not turn an otherwise complete tab row into sliding tabs.
    # The update glyph outranks spacing: it is the only always-visible cue.
    marker = pi_update.glyph(pi) if brand and total + 2 <= width else None
    first = len(brand) + (2 if marker else 0)
    total += 2 if marker else 0
    if brand and total + 2 <= width:
        first += 2
        total += 2
    # Mid-strip fill covers the cells a growing window exposes before redrawing.
    parts = [f'#[align=left,norange,fill={pen.shade(width // 2, glass.STRIP)}]']
    if width < 4:
        # Too narrow for tabs: just the focused number, with no clipped indicator.
        label = f'{selected:02d}' if width >= 2 else str(selected % 10)
        parts += [f'#[range=user|{selected}]', pen.text(0, label, glass.KEY, glass.BEAD), '#[norange]']
        return ''.join(parts) + gap(pen, len(label), width)

    numbers = list(range(1, 11))
    overflow = total > width
    before = after = False
    if overflow:
        # Reserve cells for explicit hidden-tab indicators; omit group separators.
        available = max(1, (width - len(brand) - 2) // tab_width)
        start = max(1, min(selected - available // 2, 11 - available))
        numbers = list(range(start, min(11, start + available)))
        boundaries = ()
        before = numbers[0] > 1 and first + len(numbers) * tab_width < width
        after = numbers[-1] < 10 and first + before + len(numbers) * tab_width < width
    groups = [[]]
    for n in numbers:
        groups[-1].append(n)
        if n in boundaries:
            groups.append([])
    tabs_end = (first + before + len(numbers) * tab_width + after
                + (len(groups) - 1) * separator)
    size, sections = next(choice for choice in footer_choices(quota, pi)
                          if choice[0] <= width - tabs_end)

    if brand:
        written = len(brand) - 1
        parts.append(pen.text(0, brand[:-1], glass.BRAND, glass.STRIP))
        if marker:
            glyph, color = marker
            parts += [pen.text(written, ' ', glass.INK, glass.STRIP), '#[range=user|piupdate]',
                      pen.text(written + 1, glyph, glass.tone(color), glass.STRIP), '#[norange]']
            written += 2
        parts.append(pen.text(written, ' ' * (first - 1 - written), glass.INK, glass.STRIP))

    def tab(n, x, surface, ink, focusable, closes):
        # tmux picks the branch, so the bead follows focus without Python. In a
        # grouped header the whole capsule is a branch too: escape its commas.
        nested = len(groups) > 1
        label = pen.text(x, ' ' * pad + f'{n:02d}' + ' ' * pad, ink, surface, nested or focusable)
        if focusable:
            bead = pen.text(x + pad, f'{n:02d}', glass.KEY, glass.BEAD, True)
            if pad:
                bead = (pen.cap(x, 'left', glass.BEAD, surface, True) + bead
                        + pen.cap(x + 3, 'right', glass.BEAD, surface, True))
            label = '#{?#{==:#{@pi-desk-session},' + str(n) + '},' + bead + ',' + label + '}'
        x += 2 + 2 * pad
        icon, color = status_icon(states.get(str(n)), frame)
        icon = pen.text(x, icon, glass.tone(color), surface, nested)
        blank = (pen.cap(x + 1, 'right', surface, glass.STRIP, nested) if closes
                 else pen.text(x + 1, ' ', glass.INK, surface, nested))
        # tmux ends a click range one cell late, which would give this tab the
        # first cell of the next one. Ending it before the blank covers exactly
        # this tab (test_glass.py clicks every cell on a real viewer).
        return f'#[range=user|{n}]{label}{icon}#[norange]{blank}'

    def capsule(members, x, borrow, surface, ink=None, focusable=True):
        """One group of tabs. borrow: the last tab's own blank is the closing cap."""
        nested = len(groups) > 1
        painted = [pen.cap(x - 1, 'left', surface, glass.STRIP, nested)] if x else []
        if before:
            painted.append(pen.text(x, '‹', glass.DIM, surface, nested))
            x += 1
        for n in members:
            painted.append(tab(n, x, surface, ink or visible_ink(n), focusable,
                               borrow and n == members[-1]))
            x += tab_width
        if after:
            painted.append(pen.text(x, '›', glass.DIM, surface, nested))
            x += 1
        if not borrow and x < width:
            painted.append(pen.cap(x, 'right', surface, glass.STRIP, nested))
        return ''.join(painted)

    x = first
    for members in groups:
        end = x + before + len(members) * tab_width + after
        last = members is groups[-1]
        # Compact tabs, or a header with no free cell left, close in their blank.
        borrow = not after and (compact or (last and size == width - end))
        if len(groups) == 1:
            # One capsule for every tab: visible sessions differ by ink alone.
            parts.append(capsule(members, x, borrow, glass.PLAIN))
        else:
            focused = ('#{&&:#{e|>=:#{@pi-desk-session},' + str(members[0]) + '},'
                       '#{e|<=:#{@pi-desk-session},' + str(members[-1]) + '}}')
            parts.append('#{?' + focused + ',' + capsule(members, x, borrow, glass.LIT, glass.INK)
                         + ',' + capsule(members, x, borrow, glass.PLAIN, glass.DIM, False) + '}')
        used = end if borrow else min(end + 1, width)
        if not last:
            x = end + separator
            parts.append(pen.text(used, ' ' * (x - 1 - used), glass.INK, glass.STRIP))
    parts.append(gap(pen, used, width - size))
    if sections:
        parts.append('#[align=right,norange]' + pen.sections(width - size, sections))
    return ''.join(parts)


def visible_ink(n):
    return ('#{?#{&&:#{e|>=:' + str(n) + ',#{@pi-desk-first}},#{e|<=:' + str(n)
            + ',#{@pi-desk-end}}},#' + glass.INK + ',#' + glass.DIM + '}')


def gap(pen, start, end):
    """Bare strip, centred so a shrinking window trims it before any label."""
    return '#[align=centre,norange]' + pen.text(start, ' ' * (end - start), glass.INK, glass.STRIP)


def quota_rows(quota, width, caps):
    """Extra row(s) when the tab row cannot fit even the compact quota label."""
    pen, rows = glass.Pen(width, caps), []
    for segments in provider_quotas.row_segments(quota, width):
        size = provider_quotas.cells(segments)
        ends = size + 2 <= width
        rows.append('#[align=left,norange]'
                    + pen.sections(0, ((None, segments),), ends)
                    + pen.text(size + 2 * ends, ' ' * (width - size - 2 * ends), glass.INK, glass.STRIP))
    return tuple(rows)


def apply_status_commands(commands):
    if not commands:
        return
    # Several full headers can exceed tmux's argv message-size limit. A private
    # command file batches every write without truncating headers or extra clients.
    with tempfile.NamedTemporaryFile(mode='w', suffix='.tmux') as stream:
        stream.write('\n'.join(shlex.join(command) for command in commands) + '\n')
        stream.flush()
        tmux('source-file', stream.name)


def render_viewers(states, frame, previous, warning=None, *, session_rows=None,
                   global_rows=None, previous_global_rows=None, quota=None, quota_payload=None,
                   pi=None, pi_payload=None):
    # A local tmux array shadows the entire global array, not just index 0.
    if warning is None:
        warning = (global_rows[-1] if global_rows is not None else
                   tmux('show-options', '-gv', 'status-format[1]').stdout.rstrip('\n'))
    if session_rows is None:
        session_rows = tmux('list-sessions', '-F', VIEWER_STATUS_FORMAT).stdout
    commands = []
    if quota_payload is not None:
        commands.append(['set-option', '-g', QUOTA_OPTION, quota_payload])
    if pi_payload is not None:
        # Empty unless an update/restart is due; F10 switches prompts on it.
        commands.append(['set-option', '-g', pi_update.OPTION, pi_payload])
    if global_rows is not None:
        for index, value in enumerate(global_rows):
            if previous_global_rows is None or index >= len(previous_global_rows) or previous_global_rows[index] != value:
                commands.append(['set-option', '-g', f'status-format[{index}]', value])
        row_count = len(global_rows) - (1 if not global_rows[-1] else 0)
        previous_count = (len(previous_global_rows) - (1 if not previous_global_rows[-1] else 0)
                          if previous_global_rows is not None else None)
        if row_count != previous_count:
            commands.append(['set-option', '-g', 'status', str(row_count) if row_count > 1 else 'on'])
    current = {}
    for row in session_rows.splitlines():
        fields = row.split('\t')
        if len(fields) != 5:
            continue
        name, width, count, selected, caps = fields
        if (not workspace.is_viewer(name) or not all(v.isdecimal() for v in fields[1:4])
                or int(count) not in (1, 2, 3) or int(selected) not in range(1, 11)):
            continue
        bar = responsive_selector(states, int(width), int(count), int(selected), frame=frame,
                                  quota=quota, pi=pi, caps=caps)
        if provider_quotas.is_bundle(quota):
            extra = () if 'range=user|quotas' in bar else quota_rows(quota, int(width), caps)
            current[name] = (bar, *extra, *((warning,) if warning else ()))
        else:
            current[name] = (bar, warning)
        cached = previous.get(name)
        if cached != current[name]:
            writes = [['set-option', '-t', name, f'status-format[{index}]', value]
                      for index, value in enumerate(current[name])
                      if cached is None or index >= len(cached) or cached[index] != value]
            if provider_quotas.is_bundle(quota):
                if cached is None or len(cached) != len(current[name]):
                    writes.append(['set-option', '-t', name, 'status', str(len(current[name])) if len(current[name]) > 1 else 'on'])
                for index in range(len(current[name]), len(cached or ())):
                    writes.append(['set-option', '-u', '-t', name, f'status-format[{index}]'])
            # A viewer may close after the snapshot. Guard at execution time so
            # its disappearance cannot abort updates for the surviving viewers.
            exists = '#{S:#{?#{==:#{session_name},' + name + '},1,}}'
            commands.append(['if-shell', '-F', exists,
                             ' ; '.join(shlex.join(command) for command in writes)])
    apply_status_commands(commands)
    return current


def health_line(connection, health):
    # Only unhealthy fields are visible; an empty string removes the entire row.
    summary = connection.replace('Mac connected · Session status ', 'Status: ')
    fields = [summary] + [field.strip() for line in health for field in line.split('|')]
    markers = ('disconnected', 'unavailable', 'unknown', 'no reply', '--', 'retry',
               'invalid', 'inactive', 'connecting', 'activating', 'failed', 'stale')
    warnings = [field for field in fields if any(word in field.lower() for word in markers)]
    if not warnings:
        return ''
    text = (' Warning: ' + ' | '.join(warnings)).replace('#', '##').replace('\n', ' ')
    color = 203 if 'failed' in text.lower() else 179
    return f'#[align=left,norange,bg=#1e1e1e,fg=colour{color},nobold]{text}'


def render_status(rows):
    # One queue keeps both rows and their count together, with one client spawn.
    tmux('set-option', '-g', 'status-format[0]', rows[0], ';',
         'set-option', '-g', 'status-format[1]', rows[1], ';',
         'set-option', '-g', 'status', '2' if rows[1] else 'on')


def persist_selection(*, include_viewers=False):
    # Native key events update one server option synchronously. Sample and write
    # under the recovery lock; optionally fetch viewer metadata in the same client.
    with (STATE / 'selection.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if include_viewers:
            output = tmux('display-message', '-p', '#{@pi-desk-last}', ';',
                          'list-sessions', '-F', VIEWER_STATUS_FORMAT).stdout
            value, _, session_rows = output.partition('\n')
        else:
            value = tmux('show-options', '-gv', '@pi-desk-last', check=False).stdout.strip()
            session_rows = None
        write_selection(value)
        return session_rows


def configuration_version():
    import hashlib
    digest = hashlib.sha256(str(ROOT).encode())
    for name in ('desktop.py', 'glass.py', 'native_navigation.py', 'core.py', 'layout.py',
                 'workspace.py', 'navigate.py', 'codex_quota.py', 'provider_quotas.py',
                 'pi_update.py', 'config/tmux.conf'):
        digest.update((ROOT / name).read_bytes())
    return digest.hexdigest()


def configure(force=False):
    # Cache configuration only, never pane health. A new server or changed file
    # invalidates this marker; choose() still validates live panes on every open.
    version = configuration_version()
    if not force and tmux('show-options', '-gv', '@pi-desk-config', check=False).stdout.strip() == version:
        return
    from native_navigation import script
    with script() as path:
        current = tmux('source-file', str(ROOT / 'config/tmux.conf'), ';',
                       'source-file', path, ';',
                       'show-options', '-gv', 'status-format[0]').stdout
    if 'PI-DESK' not in current and 'PI DESK' not in current:
        render_status((selector({}), health_line('Connecting to Mac…', ())))
    else:
        tmux('if-shell', '-F', '#{==:#{status-format[1]},}',
             'set-option -g status on', 'set-option -g status 2')
    # Publish only after every configuration command succeeds.
    tmux('set-option', '-g', '@pi-desk-config', version)


def watch_status(stop):
    from restart_status import status_line
    feed = StatusFeed()
    health = HealthMonitor(feed.backend.host)
    previous = None
    previous_quota = None
    previous_pi = None
    viewer_rows = {}
    next_snapshot = 0
    try:
        while not stop.is_set():
            now = time.monotonic()
            try:
                if now >= next_snapshot:
                    # Keep the existing metadata/health cadence and three-second
                    # host stream. Intermediate animation frames use this snapshot.
                    session_rows = persist_selection(include_viewers=True)
                    states = feed.poll()
                    quota = provider_quotas.normalize({'codexQuota': feed.quota, 'claudeQuota': feed.claude_quota})
                    encoded = json.dumps(quota, separators=(',', ':'), sort_keys=True)
                    pi = feed.pi_update
                    pi_encoded = (json.dumps(pi, separators=(',', ':'), sort_keys=True)
                                  if pi_update.visible(pi) else '')
                    warning = ' '.join(filter(None, (status_line(), health_line(feed.connection, health.poll()))))
                    next_snapshot = now + SNAPSHOT_SECONDS
                frame = animation_frame(now)
                # Legacy groups lack viewer widths: dedicate one quota row rather
                # than silently drop a provider. Modern viewers fit adaptively below.
                rows = (selector(states, frame=frame, pi=pi), *provider_quotas.status_rows(quota, 100), warning)
                viewer_rows = render_viewers(states, frame, viewer_rows, warning,
                    session_rows=session_rows, global_rows=rows if rows != previous else None,
                    previous_global_rows=previous, quota=quota,
                    quota_payload=encoded if encoded != previous_quota else None,
                    pi=pi, pi_payload=pi_encoded if pi_encoded != previous_pi else None)
                previous = rows
                previous_quota = encoded
                previous_pi = pi_encoded
            except (OSError, RuntimeError, subprocess.TimeoutExpired):
                feed.close()
                previous = None
                previous_quota = None
                previous_pi = None
                viewer_rows = {}
                next_snapshot = 0
                stop.wait(SNAPSHOT_SECONDS)
                continue
            # No busy sessions means no animation wakeups or redundant writes.
            # Snapshot deadlines can fall between animation ticks. Keep frames
            # on their own clock so a 500 ms refresh does not shift the cadence.
            next_frame = (frame + 1) * ANIMATION_SECONDS
            due = min(next_frame if working(states) else now + SNAPSHOT_SECONDS,
                      next_snapshot)
            stop.wait(max(0, due - time.monotonic()))
    finally:
        feed.close()


def monitor(stop):
    # One status stream per machine; another open terminal takes over on exit.
    with (STATE / 'display.lock').open('a') as lock:
        while not stop.is_set():
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                stop.wait(.5)
                continue
            try:
                watch_status(stop)
            finally:
                fcntl.flock(lock, fcntl.LOCK_UN)
            return


def terminal_size():
    try:
        return os.get_terminal_size(sys.stdin.fileno())
    except (OSError, ValueError):
        return os.terminal_size((184, 45))


def resize_viewer(client_pid, expected_size=None):
    """Read tmux's latest size/focus, not the dimensions of a stale resize event."""
    with (STATE / 'selection.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        clients = tmux('list-clients', '-F',
                       '#{client_pid}\t#{session_name}\t#{client_width}\t#{client_height}').stdout.splitlines()
        match = next((row.split('\t') for row in clients
                      if row.split('\t', 1)[0] == str(client_pid)), None)
        if match is None:
            return False  # Initial attach may not yet be registered.
        if expected_size is not None and tuple(map(int, match[2:4])) != tuple(expected_size):
            return False  # tmux has not handled SIGWINCH yet; do not lose the event.
        if workspace.is_viewer(match[1]):
            workspace.reconcile(match[1], None, int(match[2]))
        return True


def watch_dimensions(stop, client_pid):
    # Query the parent terminal directly: no subprocess polling during idle use,
    # and no Python process per resize event. tmux still handles pane geometry.
    pending = None
    applied = None
    changed_at = 0
    while not stop.wait(.05):
        size = terminal_size()
        if size != pending:
            pending, changed_at = size, time.monotonic()
        if pending != applied and time.monotonic() - changed_at >= RESIZE_DELAY:
            try:
                if resize_viewer(client_pid, pending):
                    applied = pending
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
                # Leave the size pending for recovery; never restart an agent.
                changed_at = time.monotonic() + .5


def attach_viewer(group):
    """Own only this display client; reap it on terminal hangup or termination."""
    child = None
    handlers = {}
    resize_stop = threading.Event()
    resize_worker = None

    def interrupted(number, frame):
        raise SystemExit(128 + number)

    try:
        for number in (signal.SIGHUP, signal.SIGTERM):
            handlers[number] = signal.signal(number, interrupted)
        child = subprocess.Popen(
            viewer_attach_command(group),
            env=clean_environment(),
        )
        if workspace.is_viewer(group):
            resize_worker = threading.Thread(target=watch_dimensions,
                args=(resize_stop, child.pid), daemon=True)
            resize_worker.start()
        return child.wait()
    finally:
        resize_stop.set()
        # Ignore repeated shutdown signals while reaping our own child. Never
        # signal the server, a process group, or any hosted agent.
        for number in handlers:
            signal.signal(number, signal.SIG_IGN)
        try:
            if resize_worker is not None:
                resize_worker.join(timeout=10)
            if child is not None and child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    child.kill()  # A job-control-stopped client cannot handle TERM.
                    child.wait(timeout=2)
        finally:
            for number, handler in handlers.items():
                signal.signal(number, handler)


def main():
    prepare_workspace()
    STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    size = terminal_size()
    with (STATE / 'selection.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        workspace.cleanup_orphans()
        group = workspace.create(last_session(), size.columns, size.lines)
    stop = threading.Event()
    worker = None
    try:
        configure()
        worker = threading.Thread(target=monitor, args=(stop,), daemon=True)
        worker.start()
        return attach_viewer(group)
    finally:
        stop.set()
        if worker is not None:
            worker.join(timeout=12)
        try:
            persist_selection()
        finally:
            workspace.destroy(group)


def show_quota(client_pid):
    """Transient, client-scoped status message; never write to a coding pane."""
    clients = tmux('list-clients', '-F', '#{client_pid}\t#{client_name}').stdout.splitlines()
    client = next((fields[1] for row in clients
                   if len(fields := row.split('\t')) == 2 and fields[0] == str(client_pid)), None)
    if client is None:
        return
    raw = tmux('show-options', '-gv', QUOTA_OPTION, check=False).stdout.strip()
    try:
        quota = json.loads(raw) if len(raw) <= 4096 else None
    except (ValueError, TypeError):
        quota = None
    tmux('display-message', '-c', client, '-d', '8000', '-l', provider_quotas.details(quota), check=False)


def client_name(client_pid):
    clients = tmux('list-clients', '-F', '#{client_pid}\t#{client_name}').stdout.splitlines()
    return next((fields[1] for row in clients
                 if len(fields := row.split('\t')) == 2 and fields[0] == str(client_pid)), None)


def restart_prompt(client_pid):
    """F10/indicator confirmation for one client; adds `u` only when an update exists."""
    client = client_name(client_pid)
    if client is None:
        return
    raw = tmux('show-options', '-gv', pi_update.OPTION, check=False).stdout.strip()
    try:
        value = json.loads(raw) if raw and len(raw) <= 4096 else None
    except (ValueError, TypeError):
        value = None
    try:
        command = pi_update.prompt(value, client)
    except ValueError:
        return
    tmux(*command, check=False)


def dispatch(args):
    if not args:
        return main()
    if len(args) == 2 and args[0] == 'restart-prompt':
        try:
            restart_prompt(int(args[1]))
        except (ValueError, OSError, RuntimeError, subprocess.TimeoutExpired):
            pass  # A vanished client must not open tmux's run-shell view-mode.
        return 0
    if len(args) != 3 or args[0] not in ('select', 'click', 'step'):
        return 2
    action, value, client = args
    if action == 'click':
        if value == 'piupdate':
            try:
                restart_prompt(int(client))
            except (ValueError, OSError, RuntimeError, subprocess.TimeoutExpired):
                pass
            return 0
        if value in ('codex', 'quotas'):
            try:
                show_quota(int(client))
            except (ValueError, OSError, RuntimeError, subprocess.TimeoutExpired):
                pass  # A vanished client must not open tmux's run-shell view-mode.
            return 0
        try:
            session_number(value)
        except ValueError:
            return 0  # Health readings and blank status-bar space are not buttons.
    try:
        if action in ('select', 'click'):
            choose(session_number(value), int(client))
        else:
            if value not in ('-1', '1'):
                raise ValueError('Invalid navigation direction')
            choose(client_pid=int(client), step=int(value))
    except (ValueError, OSError, RuntimeError, subprocess.TimeoutExpired):
        # Never expose remote output or inject data into a coding pane.
        tmux('display-message', 'Pi Desk: selection unavailable; click a session to retry', check=False)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(dispatch(sys.argv[1:]))
