"""Explicit offline selector migration: wake/processing keep only their live line.

Used for the 2026-12-18 owner request to delete every wake/processing recording
except `wake-straight-01` and `processing-straight-01`. Arrival/departure rows
must be unchanged; their remaining/last progress is preserved and only each bag's
catalogue hash is rebound. Wake/processing bags are dropped (one entry each now).
All claims are preserved. Caller MUST pause every selector consumer and back up
the database first. No automatic invocation, playback or service control.
"""
from contextlib import closing
import json
import sqlite3

from phrase_banks import digest, encoded

LIVE_IDS = {'wake-straight-01', 'processing-straight-01'}
REDUCED_EVENTS = ('wake', 'processing')


def migrate(path, old_rows, new_rows):
    old = {row['id']: row for row in old_rows}
    new = {row['id']: row for row in new_rows}
    removed = set(old) - set(new)
    if (set(new) - set(old) or not removed
            or any(old[key]['event'] not in REDUCED_EVENTS for key in removed)
            or {key for key, row in new.items() if row['event'] in REDUCED_EVENTS} != LIVE_IDS
            or any(row != old[key] for key, row in new.items())
            or [row['id'] for row in new_rows] != [row['id'] for row in old_rows if row['id'] in new]):
        raise ValueError('unexpected_catalogue_migration')
    old_hash, new_hash = digest(encoded(old_rows)), digest(encoded(new_rows))
    with closing(sqlite3.connect(path)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        before = db.execute('SELECT event,catalogue,remaining,last FROM bags ORDER BY event').fetchall()
        claims = db.execute('SELECT * FROM claims ORDER BY event,key').fetchall()
        dropped, rebound = [], []
        for event, catalogue_hash, remaining_raw, last in before:
            if catalogue_hash != old_hash:
                raise ValueError('unexpected_selector_catalogue')
            remaining = json.loads(remaining_raw)
            old_ids = {key for key, row in old.items() if row['event'] == event}
            if (not isinstance(remaining, list) or len(set(remaining)) != len(remaining)
                    or not set(remaining) <= old_ids or last not in old_ids):
                raise ValueError('invalid_selector_state')
            if event in REDUCED_EVENTS:
                db.execute('DELETE FROM bags WHERE event=?', (event,))
                dropped.append(event)
            else:
                db.execute('UPDATE bags SET catalogue=? WHERE event=?', (new_hash, event))
                rebound.append(event)
        after = db.execute('SELECT event,remaining,last FROM bags ORDER BY event').fetchall()
        if (after != [(event, remaining, last) for event, _, remaining, last in before
                      if event not in REDUCED_EVENTS]
                or claims != db.execute('SELECT * FROM claims ORDER BY event,key').fetchall()):
            raise ValueError('selector_progress_changed')
    return dict(old_catalogue=old_hash, new_catalogue=new_hash, removed_recordings=len(removed),
                preserved_claims=len(claims), rebound_bags=rebound, dropped_bags=dropped)
