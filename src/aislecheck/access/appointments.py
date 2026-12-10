from contextlib import contextmanager
from pathlib import Path
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS visits (
    kit TEXT PRIMARY KEY,
    rack TEXT NOT NULL,
    camera TEXT NOT NULL,
    previous TEXT NOT NULL,
    active TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS mount_reservations (
    kit TEXT PRIMARY KEY REFERENCES visits (kit),
    position TEXT NOT NULL,
    reservation TEXT NOT NULL UNIQUE
);
CREATE INDEX IF NOT EXISTS visits_by_rack ON visits (rack, camera, kit);
"""


@contextmanager
def locks(file, update=False):
    location = Path(file)
    location.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(location, timeout=3.0)
    db.row_factory = sqlite3.Row
    try:
        db.execute('PRAGMA foreign_keys=ON')
        db.executescript(SCHEMA)
        db.execute('BEGIN IMMEDIATE' if update else 'BEGIN')
        with db:
            yield db
    finally:
        db.close()


def current(db, kit):
    record = db.execute("""        SELECT v.*, r.position, r.reservation FROM visits AS v
        LEFT JOIN mount_reservations AS r ON v.kit=r.kit WHERE v.kit=?
    """, (kit,)).fetchone()
    if record is None:
        raise ValueError('unknown service kit')
    return record


def release(db, kit, position, reservation):
    landed = db.execute('SELECT kit FROM mount_reservations WHERE reservation=?', (reservation,)).fetchone()
    if landed and landed['kit'] != kit:
        raise ValueError('reservation already belongs to another service kit')
    db.execute('INSERT OR IGNORE INTO mount_reservations VALUES (?, ?, ?)', (kit, position, reservation))