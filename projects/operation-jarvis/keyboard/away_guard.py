"""Shared away confirmation for every Computer presence device controller.

Owner-requested 2026-12-01: an away action (keyboard ripples, mouse off, LED strip
off, display lock/sleep) needs AWAY_CHECKS consecutive fresh away checks AND no
keyboard/mouse/trackpad input in the last INPUT_GUARD_SECONDS. A veto keeps the
count, so the action proceeds once input has been idle. An unreadable idle time
does not block. Self-contained (no cycle import) to avoid import cycles.
"""
import ctypes
import math

AWAY_CHECKS = 6
INPUT_GUARD_SECONDS = 30
MAX_GAP = 30  # A longer polling gap restarts confirmation.


def _finite(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def input_idle_seconds():
    """Seconds since any real keyboard/mouse/trackpad input, or None if unreadable."""
    try:
        cg = ctypes.CDLL('/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics')
        read = cg.CGEventSourceSecondsSinceLastEventType
        read.argtypes = [ctypes.c_int32, ctypes.c_uint32]
        read.restype = ctypes.c_double
        value = read(1, 0xFFFFFFFF)  # HID system state, kCGAnyInputEventType.
    except (OSError, AttributeError, ctypes.ArgumentError):
        return None
    return value if _finite(value) else None


def recent_input(idle=None):
    """True only when input is positively known to be within the guard window."""
    seconds = (idle or input_idle_seconds)()
    return seconds is not None and _finite(seconds) and seconds < INPUT_GUARD_SECONDS


def initial():
    return dict(checks=0, last=None)


def validate(value):
    if (type(value) is not dict or set(value) != {'checks', 'last'}
            or type(value['checks']) is not int or not 0 <= value['checks'] <= AWAY_CHECKS
            or (value['last'] is not None and not _finite(value['last']))):
        return initial()  # Corrupt confirmation only delays an away action; never acts.
    return value


def reset(away):
    if away is not None:
        away.update(initial())


def confirmed(away, now, idle=None):
    """Count one fresh away check; True when the away action may proceed now."""
    last = away['last']
    if last is None or not 0 < now - last <= MAX_GAP:
        if last is not None and now == last:
            return False  # A repeated timestamp is not a distinct check.
        away['checks'] = 0
    away.update(checks=min(AWAY_CHECKS, away['checks'] + 1), last=now)
    return away['checks'] >= AWAY_CHECKS and not recent_input(idle)


def load(store, name):
    try:
        return validate(store.load(name, initial()))
    except Exception:
        return initial()
