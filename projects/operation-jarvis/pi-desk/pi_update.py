"""Pi Coding Agent update indicator: validated labels and prompts. No network calls.

The host stream (status_stream.py) projects jarvisd's cached release check; this
module only renders it. Unknown, failed or expired checks show nothing.
"""
import re

UNAVAILABLE = {'status': 'unavailable'}
STATUSES = ('update', 'restart', 'current', 'unavailable')
VERSION = re.compile(r'[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}(?:[-+][0-9A-Za-z.+-]{1,40})?')
OPTION = '@pi-desk-pi-update'
UPDATE_COLOR = 'colour77'    # Green, like jarvis-app's oMLX update dot.
RESTART_COLOR = 'colour179'  # Amber: installed but not yet loaded by every session.
GLYPHS = {'update': '↑', 'restart': '↻'}
CLIENT = re.compile(r'[A-Za-z0-9/._-]{1,64}')
DISPATCH_LOG = '"$HOME/.local/state/pi-desk/restart-dispatch.log"'


def version(value):
    return value if isinstance(value, str) and VERSION.fullmatch(value) else None


def sessions(value):
    if not isinstance(value, list) or len(value) > 10:
        return []
    return sorted({n for n in value if type(n) is int and 1 <= n <= 10})


def normalize(value):
    """Re-validate every field that can reach tmux markup or a prompt."""
    if not isinstance(value, dict) or value.get('status') not in STATUSES:
        return dict(UNAVAILABLE)
    installed = version(value.get('installed'))
    if value['status'] == 'unavailable' or installed is None:
        return dict(UNAVAILABLE)
    result = {'status': value['status'], 'installed': installed,
              'outdated': sessions(value.get('outdated'))}
    running = value.get('running')
    if isinstance(running, dict) and len(running) <= 10:
        result['running'] = {str(n): running[str(n)] for n in range(1, 11)
                             if version(running.get(str(n)))}
    if value['status'] == 'update':
        latest = version(value.get('latest'))
        if latest is None or latest == installed:
            return dict(UNAVAILABLE)
        result['latest'] = latest
    elif value['status'] == 'restart' and not result['outdated']:
        result['status'] = 'current'
    return result


def visible(value):
    return isinstance(value, dict) and value.get('status') in GLYPHS


def glyph(value):
    """(glyph, colour) beside the PI-DESK brand, or None when nothing is due."""
    if not visible(value):
        return None
    color = UPDATE_COLOR if value['status'] == 'update' else RESTART_COLOR
    return GLYPHS[value['status']], color


def label_segments(value):
    """Right-hand header label as (text, colour) segments."""
    if not visible(value):
        return ()
    if value['status'] == 'update':
        return (('Pi ', '#8A8A8A'), ('↑' + value['latest'], UPDATE_COLOR))
    return (('Pi ' + value['installed'] + ' ', '#8A8A8A'),
            (f"↻{len(value['outdated'])}/10", RESTART_COLOR))


def running_summary(value):
    running = value.get('running') or {}
    counts = {}
    for item in running.values():
        counts[item] = counts.get(item, 0) + 1
    if not counts:
        return 'sessions not yet reporting their version'
    return 'sessions ' + ', '.join(f'{item} ×{count}' for item, count in sorted(counts.items()))


def details(value):
    value = normalize(value)
    if value['status'] == 'update':
        return (f"Pi {value['latest']} available · installed {value['installed']} · "
                f"{running_summary(value)} · F10 then u updates Pi and restarts all ten")
    if value['status'] == 'restart':
        numbers = ', '.join(f'#{n}' for n in value['outdated'])
        return (f"Pi {value['installed']} installed · not yet loaded by {numbers} · "
                "F10 then y restarts all ten when idle")
    if value['status'] == 'current':
        return f"Pi {value['installed']} · all reporting sessions current"
    return 'Pi update status unavailable'


def dispatch(client, update):
    """run-shell for the confirmed choice; only a validated client name is embedded."""
    flag = ' --update' if update else ''
    return ('run-shell -b \'"$HOME/.local/bin/pi-desk" restart --confirmed' + flag
            + f' --client "{client}" >>{DISPATCH_LOG} 2>&1 || true\'')


def prompt(value, client):
    """tmux command (argv) asking for confirmation in the top bar.

    With an update available: one key — y restart, u update Pi + restart, n or
    Escape cancel. tmux substitutes only the pressed key into format
    comparisons; it never reaches a shell. Otherwise the existing y/n prompt.
    """
    if not CLIENT.fullmatch(client or ''):
        raise ValueError('Invalid tmux client')
    value = normalize(value)
    if value['status'] == 'update':
        text = (f"Restart all ten agents when idle?  y restart · "
                f"u update Pi {value['installed']} → {value['latest']} + restart · n cancel ")
        template = ('if-shell -F "#{||:#{==:%1,u},#{==:%1,U}}" { ' + dispatch(client, True) + ' } '
                    '{ if-shell -F "#{||:#{==:%1,y},#{==:%1,Y}}" { ' + dispatch(client, False) + ' } }')
        # -b: return at once; the caller is a background helper, not the client.
        return ['command-prompt', '-b', '-1', '-t', client, '-p', text, template]
    text = 'Restart all ten agents when idle? (y/n)'
    if value['status'] == 'restart':
        text = f"Restart all ten agents when idle to load Pi {value['installed']}? (y/n)"
    return ['confirm-before', '-b', '-t', client, '-p', text, dispatch(client, False)]
