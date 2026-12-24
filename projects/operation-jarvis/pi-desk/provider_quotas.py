"""Compact, credential-free Codex + Claude labels with brand logos. No network calls."""
import datetime as dt

import codex_quota as base

# Brand marks drawn as text: Codex's lilac-to-blue `>_` prompt and Claude's coral
# spark (`✻`, as printed by Claude Code). Every logo glyph is one cell in Menlo,
# VS Code (xterm.js) and Pi Desk's tmux, so len() remains the cell count.
CODEX_LILAC = '#B9A3F5'
CODEX_BLUE = '#6F8CFF'
CLAUDE_CORAL = '#D97757'
# A segment's colour may carry tmux attributes: logos are bold and the segment
# after a logo restores normal weight.
BOLD, NORMAL = ',bold', ',nobold'
# (wire key, display name for the click detail, logo segments)
PROVIDERS = (('codexQuota', 'Codex', (('>', CODEX_LILAC), ('_', CODEX_BLUE))),
             ('claudeQuota', 'Claude', (('✻', CLAUDE_CORAL),)))
DIVIDER = ' ┃ '
# Header detail, longest first: two-unit resets (2d4h), one unit (2d), none.
PRECISIONS = (2, 1, 0)


def is_bundle(value):
    return isinstance(value, dict) and any(key in value for key, _, _ in PROVIDERS)


def normalize(value, now=None):
    value = value if isinstance(value, dict) else {}
    return {key: base.normalize(value.get(key), now) for key, _, _ in PROVIDERS}


def countdown(value, now, precision=2):
    """Time until reset: `2d4h`/`4h12m` at precision 2, `2d`/`4h` at 1."""
    date = base.timestamp(value.get('resetAt'))
    if date is None:
        return '?'
    seconds = max(0, int((date - now).total_seconds()))
    if seconds == 0:
        return 'due'
    if seconds < 60:
        return '<1m'
    for size, unit, minor_size, minor_unit in ((86400, 'd', 3600, 'h'), (3600, 'h', 60, 'm')):
        if seconds >= size:
            major, rest = divmod(seconds, size)
            minor = rest // minor_size
            return f'{major}{unit}' + (f'{minor}{minor_unit}' if precision > 1 and minor else '')
    return f'{seconds // 60}m'


def logo(key, live=True):
    """Brand colours only for a live reading; grey marks stale/unavailable."""
    marks = next(marks for name, _, marks in PROVIDERS if name == key)
    return tuple((text, (colour if live else base.GREY) + BOLD) for text, colour in marks)


def provider_segments(key, value, now, precision=2):
    """Logo, then main (weekly) and five-hour remaining, each with its reset."""
    quota = base.normalize(value.get(key), now)
    live = quota['status'] == 'live'
    segments = list(logo(key, live))
    if not live:
        segments.append((' ' + base.status_text(quota['status']), base.GREY + NORMAL))
        return tuple(segments)
    segments.append((' ', base.GREY + NORMAL))
    prefix = base.main_prefix(quota['mainLabel'])
    if prefix != 'W':
        segments.append((prefix + ':', base.GREY))  # Monthly/30d gauges stay labelled.
    for index, window in enumerate(('weekly', 'fiveHour')):
        if index:
            if quota['fiveHourNone']:
                break  # The plan has no five-hour limit; nothing to show.
            segments.append((' ', base.GREY))
        sample = quota[window]
        remaining = sample['remainingPercent']
        segments.append((base.percent(remaining), base.color(remaining)))
        if precision:
            segments.append(('↻' + countdown(sample, now, precision), base.GREY))
        if index and quota['fiveHourEnforced'] is False:
            segments.append(('p', base.GREY))  # Tracking only: enforcement paused.
    return tuple(segments)


def joined(parts):
    segments = []
    for part in parts:
        if segments:
            segments.append((DIVIDER, base.GREY))
        segments.extend(part)
    return tuple(segments)


def label_segments(value, now=None):
    if not is_bundle(value):
        return base.label_segments(value, now)  # Compatibility with older viewers/tests.
    now = now or dt.datetime.now(dt.timezone.utc)
    choices = []
    for precision in PRECISIONS:
        choice = joined(provider_segments(key, value, now, precision) for key, _, _ in PROVIDERS)
        if choice not in choices:
            choices.append(choice)
    return tuple(choices)


def cells(segments):
    return sum(len(text) for text, _ in segments)


def markup(segments):
    # Only allowlisted labels, finite numbers, and validated dates enter tmux.
    return ('#[align=left,norange,fg=' + base.GREY + ',bg=#1e1e1e,nobold,nounderscore]'
            + ''.join('#[fg=' + color + ']' + text.replace('%', '%%') for text, color in segments))


def row_segments(value, width, now=None):
    """Extra row(s) when the tab row cannot fit even the compact quota label."""
    now = now or dt.datetime.now(dt.timezone.utc)
    for segments in label_segments(value, now):
        if cells(segments) <= width:
            return (segments,)
    rows = []
    for key, _, _ in PROVIDERS:
        choices = [provider_segments(key, value, now, precision) for precision in PRECISIONS]
        segments = next((choice for choice in choices if cells(choice) <= width), choices[-1])
        # Terminals smaller than a single provider label are physically unable
        # to show every field. Clip safely; never overflow into session controls.
        bounded = []
        remaining = max(0, width)
        for text, color in segments:
            bounded.append((text[:remaining], color))
            remaining = max(0, remaining - len(text))
        rows.append(tuple(bounded))
    return tuple(rows)


def status_rows(value, width, now=None):
    return tuple(markup(segments) for segments in row_segments(value, width, now))


def details(value, now=None):
    if not is_bundle(value):
        return base.details(value, now)
    return ' · '.join(base.details(value.get(key), now).replace('Codex', name)
                      for key, name, _ in PROVIDERS)
