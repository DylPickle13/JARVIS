"""Explicit owner approval of a staged phrase bundle. Never run automatically.

Sets each event's duration ceiling to its measured maximum (departure must stay
within the protected 4.5-second cap), marks the manifest reviewed, records the
approval basis, validates the result and prints the manifest SHA-256 to pin.
No rendering, playback, pin changes, state migration or service restarts.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path

from phrase_banks import (Bundle, BankError, catalogue, digest, encoded, private_dir,
                          read_private, wav_info)

DEPARTURE_HARD_CAP_SECONDS = 4.5


def approve(directory, basis, *, auditioned=False):
    if not isinstance(basis, str) or not basis.strip():
        raise BankError('approval_basis_required')
    root = private_dir(directory)
    manifest = json.loads(read_private(root / 'manifest.json'))
    rows = catalogue()
    if manifest.get('reviewed') is not False:
        raise BankError('bundle_not_staged')
    if (manifest.get('catalogue_sha256') != digest(encoded(rows))
            or manifest.get('settings_sha256') != digest(encoded(manifest.get('settings')))):
        raise BankError('catalogue_or_settings_mismatch')
    measured = {}
    for row in rows:
        entry = manifest['recordings'][row['id']]
        data = read_private(root / entry['file'], 1024 * 1024)
        info = wav_info(data)
        if (info != entry.get('audio') or digest(data) != entry.get('sha256')
                or entry.get('quality', {}).get('clipped_samples') != 0):
            raise BankError('recording_validation_failed')
        measured[row['event']] = max(measured.get(row['event'], 0.0), info['seconds'])
    limits = {event: math.ceil(seconds * 1000) / 1000 for event, seconds in measured.items()}
    if limits.get('departure', 0.0) > DEPARTURE_HARD_CAP_SECONDS:
        raise BankError('departure_exceeds_hard_cap')
    manifest.update(reviewed=True, limits_seconds=limits, approval={
        'basis': basis.strip(), 'auditioned': bool(auditioned),
        'limit_rule': 'measured maximum per event',
        'approved_at': datetime.now(timezone.utc).isoformat(timespec='seconds')})
    raw = (json.dumps(manifest, indent=2) + '\n').encode()
    temporary = root / 'manifest.json.tmp'
    fd = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, 'wb') as out:
        out.write(raw)
        out.flush()
        os.fsync(out.fileno())
    os.replace(temporary, root / 'manifest.json')
    sha256 = digest(raw)
    Bundle(root, sha256)  # every event must load with the approved limits
    return sha256, limits


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle', type=Path, required=True)
    parser.add_argument('--basis', required=True, help='who approved this and on what basis')
    parser.add_argument('--auditioned', action='store_true', help='the owner listened to every clip')
    args = parser.parse_args()
    os.umask(0o077)
    sha256, limits = approve(args.bundle, args.basis, auditioned=args.auditioned)
    print(json.dumps({'manifest_sha256': sha256, 'limits_seconds': limits}))


if __name__ == '__main__':
    main()
