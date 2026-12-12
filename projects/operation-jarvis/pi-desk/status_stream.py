#!/usr/bin/env python3
"""Mac-side read-only status projection; no credentials or session contents emitted."""
import datetime as dt
import json
import time
import urllib.request

from codex_quota import project, timestamp, UNAVAILABLE
import pi_update

STATES = {'running', 'idle', 'new', 'compacting', 'offline', 'unknown'}
URL = 'http://127.0.0.1:8790/api/v1/state'
# Match jarvisd's release-check freshness: an expired check is not an update.
PI_LATEST_FRESH_SECONDS = 3 * 3600


def session_rows(data, now=None):
    # Aggregate staleness includes unrelated hardware; only Pi freshness matters here.
    if not isinstance(data, dict):
        return None
    subsystems = data.get('subsystems')
    if not isinstance(subsystems, dict):
        return None
    pi = subsystems.get('pi')
    if not isinstance(pi, dict):
        return None
    if pi.get('ok') is not True or pi.get('stale') is not False:
        return None
    # Do not make an old successful collector sample look fresh by re-streaming it.
    updated = timestamp(pi.get('updatedAt'))
    if updated is None:
        return None
    age = ((now or dt.datetime.now(dt.timezone.utc)) - updated).total_seconds()
    if age < -5 or age > 15:
        return None
    rows = pi.get('mobileSessions')
    return rows if isinstance(rows, list) else None


def extract(data, now=None):
    rows = session_rows(data, now)
    if rows is None:
        return {}
    result = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        n, state = row.get('sessionID'), row.get('lifecycle')
        if type(n) is int and 1 <= n <= 10 and isinstance(state, str) and state in STATES:
            result[str(n)] = state
    return result


def number(value):
    return type(value) in (int, float) and value == value and abs(value) != float('inf')


def project_pi_update(data, now=None):
    """Installed vs latest Pi release, and sessions still running another release."""
    subsystems = data.get('subsystems') if isinstance(data, dict) else None
    info = subsystems.get('piUpdate') if isinstance(subsystems, dict) else None
    if not isinstance(info, dict) or info.get('ok') is not True or info.get('stale') is not False:
        return dict(pi_update.UNAVAILABLE)
    installed = pi_update.version(info.get('installedVersion'))
    if installed is None:
        return dict(pi_update.UNAVAILABLE)
    running = {}
    for row in session_rows(data, now) or ():
        if isinstance(row, dict) and type(row.get('sessionID')) is int and 1 <= row['sessionID'] <= 10:
            reported = pi_update.version(row.get('piVersion'))
            if reported:
                running[str(row['sessionID'])] = reported
    # Sessions that do not report (older extension, offline, stale) are not evidence.
    outdated = sorted(int(n) for n, reported in running.items() if reported != installed)
    latest = pi_update.version(info.get('latestVersion'))
    age = info.get('latestAgeSeconds')
    fresh = (latest is not None and info.get('latestStale') is False and number(age)
             and 0 <= age <= PI_LATEST_FRESH_SECONDS)
    if fresh and info.get('updateAvailable') is True and latest != installed:
        return {'status': 'update', 'latest': latest, 'installed': installed,
                'outdated': outdated, 'running': running}
    return {'status': 'restart' if outdated else 'current', 'installed': installed,
            'outdated': outdated, 'running': running}


def snapshot(data, now=None):
    # Additive field: old viewers keep reading numeric session keys unchanged.
    subsystems = data.get('subsystems') if isinstance(data, dict) else None
    quota = project(subsystems.get('codexQuota'), now) if isinstance(subsystems, dict) else dict(UNAVAILABLE)
    claude = project(subsystems.get('claudeQuota'), now) if isinstance(subsystems, dict) else dict(UNAVAILABLE)
    return {**extract(data, now), 'codexQuota': quota, 'claudeQuota': claude,
            'piUpdate': project_pi_update(data, now)}


def collect():
    try:
        with urllib.request.urlopen(URL, timeout=4) as response:
            raw = response.read(2_000_001)
        if len(raw) > 2_000_000:
            return snapshot(None)
        return snapshot(json.loads(raw))
    except Exception:
        return snapshot(None)


def main():
    while True:
        try:
            print(json.dumps(collect()), flush=True)
        except (BrokenPipeError, OSError):
            return
        time.sleep(3)


if __name__ == '__main__':
    main()
