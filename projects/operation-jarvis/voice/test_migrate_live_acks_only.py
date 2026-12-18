from contextlib import closing
import json
import sqlite3
import tempfile
from pathlib import Path
import unittest

from phrase_banks import catalogue, digest, encoded
from migrate_live_acks_only import migrate


def old_catalogue(new):
    """Rebuild the former 72-row shape: 23 extra wake and processing lines after each live line."""
    rows = []
    for row in new:
        rows.append(row)
        if row['id'] in ('wake-straight-01', 'processing-straight-01'):
            event = row['event']
            rows += [dict(id=f'{event}-{style}-{n:02d}', event=event, style=style, text=f'Old {event} {style} {n}')
                     for style, start in (('straight', 2), ('dry', 1)) for n in range(start, 13)]
    return rows


class LiveAcksMigrationTests(unittest.TestCase):
    def setUp(self):
        self.new = catalogue()
        self.old = old_catalogue(self.new)
        self.assertEqual(len(self.old), 72)

    def test_drops_reduced_bags_and_rebinds_others(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'selection.sqlite3'
            h = digest(encoded(self.old))
            with closing(sqlite3.connect(path)) as db, db:
                db.executescript('CREATE TABLE bags(event TEXT PRIMARY KEY,catalogue TEXT,remaining TEXT,last TEXT);'
                                 'CREATE TABLE claims(event TEXT,key TEXT,created REAL,PRIMARY KEY(event,key));')
                db.executemany('INSERT INTO bags VALUES(?,?,?,?)', [
                    ('arrival', h, '["arrival-dry-01"]', 'arrival-straight-01'),
                    ('departure', h, '["departure-straight-03"]', 'departure-straight-01'),
                    ('processing', h, '["processing-dry-04"]', 'processing-dry-02'),
                    ('wake', h, '[]', 'wake-dry-02')])
                db.executemany('INSERT INTO claims VALUES(?,?,?)', [('wake', 'k1', 1), ('departure', 'k2', 2)])
            result = migrate(path, self.old, self.new)
            self.assertEqual((result['removed_recordings'], result['preserved_claims']), (46, 2))
            self.assertEqual(result['dropped_bags'], ['processing', 'wake'])
            with closing(sqlite3.connect(path)) as db, db:
                self.assertEqual(db.execute('SELECT * FROM bags ORDER BY event').fetchall(), [
                    ('arrival', digest(encoded(self.new)), '["arrival-dry-01"]', 'arrival-straight-01'),
                    ('departure', digest(encoded(self.new)), '["departure-straight-03"]', 'departure-straight-01')])
                self.assertEqual(len(db.execute('SELECT * FROM claims').fetchall()), 2)
            with self.assertRaises(ValueError):
                migrate(path, self.old, self.new)

    def test_rejects_other_catalogue_changes(self):
        changed = [dict(row, text='Different') if row['event'] == 'arrival' else row for row in self.new]
        without_live = [row for row in self.new if row['id'] != 'wake-straight-01']
        for old, new in ((self.new, self.new), (self.old, changed), (self.old, without_live)):
            with self.subTest(), self.assertRaises(ValueError):
                migrate('unused-never-opened', old, new)


if __name__ == '__main__':
    unittest.main()
