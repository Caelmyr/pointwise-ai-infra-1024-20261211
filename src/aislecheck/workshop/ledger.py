from contextlib import closing, contextmanager
from pathlib import Path
import sqlite3

DDL = """
CREATE TABLE IF NOT EXISTS work (
    number TEXT PRIMARY KEY,
    kit TEXT NOT NULL UNIQUE,
    rack TEXT NOT NULL,
    camera TEXT NOT NULL,
    sequence INTEGER NOT NULL,
    reserved_mount TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','closed')),
    promise TEXT,
    expected_clock TEXT,
    expected_epoch INTEGER,
    expected_source TEXT
);
CREATE TABLE IF NOT EXISTS returns (
    id TEXT PRIMARY KEY,
    work_order TEXT NOT NULL UNIQUE REFERENCES work (number),
    mount TEXT NOT NULL,
    clock TEXT NOT NULL,
    epoch INTEGER NOT NULL,
    source TEXT NOT NULL,
    inspector TEXT NOT NULL,
    sequence INTEGER NOT NULL,
    rack TEXT NOT NULL,
    camera TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS work_by_status ON work (status, number);
"""

SCOPE_COLUMNS = (
    ('promise', 'TEXT'),
    ('expected_clock', 'TEXT'),
    ('expected_epoch', 'INTEGER'),
    ('expected_source', 'TEXT'),
)


def migrate_scope(db):
    """Add appointment evidence-binding columns to ledgers created by earlier versions."""
    existing = {row['name'] for row in db.execute('PRAGMA table_info(work)')}
    for name, declaration in SCOPE_COLUMNS:
        if name not in existing:
            db.execute(f'ALTER TABLE work ADD COLUMN {name} {declaration}')


@contextmanager
def ledger(path, write=False):
    destination = Path(path)
    destination.parent.mkdir(exist_ok=True, parents=True)
    with closing(sqlite3.connect(destination)) as db:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        db.executescript(DDL)
        db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
        with db:
            migrate_scope(db)
            yield db


def get(db, number):
    work = db.execute('SELECT * FROM work WHERE number=?', (number,)).fetchone()
    if work is None:
        raise ValueError('unknown work order')
    return work


def accepted(db, number):
    return db.execute('SELECT * FROM returns WHERE work_order=?', (number,)).fetchone()