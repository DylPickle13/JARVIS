"""Glass-style header paint: lighter capsules on a violet-to-teal strip.

Terminals cannot blur or blend, so each capsule's colour is computed from the
strip directly behind it. This module only paints; desktop.py decides which tabs
and labels fit. Hex colours are lowercase because tmux expands #D, #F and other
capital letters as format aliases.
"""
from functools import lru_cache

import codex_quota
import provider_quotas

# Strip colours from the left edge to the right edge of the header.
STOPS = ((0, (0x3a, 0x17, 0x57)), (.34, (0x22, 0x1f, 0x5c)),
         (.66, (0x0f, 0x34, 0x50)), (1, (0x0b, 0x3d, 0x42)))
STEP = 4  # Cells per colour step: smooth enough, and keeps animated writes small.
# Surfaces: how much white "glass" lies over the strip, or one solid colour.
STRIP, PLAIN, LIT = 0, .11, .19
BEAD = '#8d4ca3'  # Focused number; the active pane's title pill matches it.
ALERT = '#c62835'  # Behind a critical quota: red text on teal glass turns salmon.

INK, DIM = '#ffffff', '#dcd8e6'
KEY = INK + ',bold'
NAME, BRAND = ' PI-DESK ', '#ecc2f8,bold'
# Flat palette (shared with the iPhone app) -> the same hue, readable on glass.
TONES = {
    codex_quota.GREY: '#d3d0de',  # Labels, countdowns, compacting, stale logos.
    codex_quota.ACCENT: KEY,      # Healthy quota: purple is reserved for focus.
    codex_quota.CRITICAL: KEY,    # Painted on ALERT.
    provider_quotas.CODEX_LILAC: '#cbb8ff',
    provider_quotas.CODEX_BLUE: '#a9bbff',
    provider_quotas.CLAUDE_CORAL: '#ffb59c',
    'colour77': '#6df08f',        # Running; Pi update available.
    'colour141': '#dfd0ff',       # Idle.
    'colour80': '#7fe9f2',        # New.
    'colour245': '#d3d0de',       # Offline.
    'colour179': '#f2c879',       # Unknown; Pi restart due.
}
# Powerline half circles. VS Code draws these itself; other terminals would need
# a patched font, so they get square ends in the same cells.
CAPS = {'left': '\ue0b6', 'right': '\ue0b4'}


def cap_style(environ):
    """End caps for this viewer's terminal; PI_DESK_CAPS overrides detection."""
    value = environ.get('PI_DESK_CAPS')
    if value in ('round', 'square'):
        return value
    return 'round' if environ.get('TERM_PROGRAM') == 'vscode' else 'square'


def tone(color):
    """On-glass equivalent of a flat colour (others pass through), keeping bold."""
    base, *attributes = color.split(',')
    lifted = TONES.get(base, base)
    return lifted + ',bold' if 'bold' in attributes and ',bold' not in lifted else lifted


def brand(width):
    return NAME if width >= 30 else ''


def opening(width):
    """A new viewer's bare strip, shown until the shared monitor draws its tabs."""
    pen, name = Pen(width), brand(width)
    return ('#[align=left,norange]' + pen.text(0, name, BRAND, STRIP)
            + pen.text(len(name), ' ' * (pen.width - len(name)), INK, STRIP))


@lru_cache(maxsize=64)
def shades(width, lift):
    """Background colour of every column in a header of this width."""
    colors = []
    for x in range(width):
        position = x // STEP * STEP / max(1, width - 1)
        for (start, low), (end, high) in zip(STOPS, STOPS[1:]):
            if position <= end:
                break
        share = (position - start) / (end - start)
        strip = (a + (b - a) * share for a, b in zip(low, high))
        colors.append('#' + ''.join(f'{round(c + (255 - c) * lift):02x}' for c in strip))
    return tuple(colors)


class Pen:
    """Paints one row of known width. Every method returns markup for column x.

    Text inside a tmux #{?...} branch must be painted with nested=True, which
    escapes the commas in its styles.
    """
    def __init__(self, width, caps='square'):
        self.width = max(1, width)
        self.rounded = caps == 'round'

    def shade(self, x, surface):
        if isinstance(surface, str):
            return surface
        return shades(self.width, surface)[min(x, self.width - 1)]

    def text(self, x, text, color, surface, nested=False):
        # The colour may itself be a #{?...} format, so only a suffix is a weight.
        weight = 'bold' if color.endswith(',bold') else 'nobold'
        color = color.removesuffix(',bold')
        comma = '#,' if nested else ','
        parts, previous = [], None
        for column, character in enumerate(text, x):
            background = self.shade(column, surface)
            if background != previous:
                parts.append(f'#[fg={color}{comma}bg={background}{comma}{weight}]')
                previous = background
            # status-format passes through strftime: literal % must be %%.
            parts.append('%%' if character == '%' else character)
        return ''.join(parts)

    def cap(self, x, side, inner, outer, nested=False):
        if self.rounded:
            return self.text(x, CAPS[side], self.shade(x, inner), outer, nested)
        return self.text(x, ' ', INK, inner, nested)

    def sections(self, x, sections, ends=True):
        """One capsule per label section, or per provider within the quota."""
        parts = []
        for index, (target, segments) in enumerate(sections):
            if index:
                parts.append(self.text(x, ' ', INK, STRIP))
                x += 1
            if target:
                parts.append(f'#[range=user|{target}]')
            if ends:
                parts.append(self.cap(x, 'left', PLAIN, STRIP))
                x += 1
            for text, color in segments:
                if text == provider_quotas.DIVIDER:
                    parts += [self.cap(x, 'right', PLAIN, STRIP), self.text(x + 1, ' ', INK, STRIP),
                              self.cap(x + 2, 'left', PLAIN, STRIP)]
                else:
                    surface = ALERT if color == codex_quota.CRITICAL else PLAIN
                    parts.append(self.text(x, text, tone(color), surface))
                x += len(text)
            if ends:
                parts.append(self.cap(x, 'right', PLAIN, STRIP))
                x += 1
            if target:
                parts.append('#[norange]')
        return ''.join(parts)
