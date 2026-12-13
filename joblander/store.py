"""SQLite: every job ever seen, so nothing is scored or sent twice."""

import re
import sqlite3

from . import DATA

FIELDS = ("id", "source", "title", "company", "location", "url", "description", "posted")


def key(job):
    """The same offer posted on two boards gets one key."""
    return re.sub(r"[^a-z0-9]+", "", f"{job['company']}{job['title']}".lower())


class Store:
    def __init__(self, path=None):
        if path is None:
            DATA.mkdir(exist_ok=True)
            path = DATA / "jobs.db"
        self.db = sqlite3.connect(path, timeout=30)
        self.db.row_factory = sqlite3.Row
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, key TEXT UNIQUE, source TEXT,"
            " title TEXT, company TEXT, location TEXT, url TEXT, description TEXT, posted TEXT,"
            " score INTEGER, reason TEXT, status TEXT NOT NULL DEFAULT 'new',"
            " seen TEXT DEFAULT CURRENT_TIMESTAMP)"
        )
        self.db.commit()

    def add(self, jobs):
        before = self.db.total_changes
        self.db.executemany(
            f"INSERT OR IGNORE INTO jobs (key, {', '.join(FIELDS)}) VALUES ({', '.join('?' * 9)})",
            [(key(j), *(j[f] for f in FIELDS)) for j in jobs],
        )
        self.db.commit()
        return self.db.total_changes - before

    def with_status(self, status, limit=10_000):
        rows = self.db.execute(
            "SELECT * FROM jobs WHERE status = ? ORDER BY score DESC, posted DESC LIMIT ?",
            (status, limit),
        )
        return [dict(r) for r in rows]

    def get(self, job_id):
        row = self.db.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return dict(row) if row else None

    def by_ref(self, ref):
        row = self.db.execute("SELECT * FROM jobs WHERE rowid = ?", (ref,)).fetchone()
        return dict(row) if row else None

    def ref(self, job_id):
        """Small number for Telegram buttons (their data is limited to 64 bytes)."""
        return self.db.execute("SELECT rowid FROM jobs WHERE id = ?", (job_id,)).fetchone()[0]

    def set(self, job_id, **values):
        allowed = {"score", "reason", "status", "description"}
        if not values or not set(values) <= allowed:
            raise ValueError(f"can only set {allowed}")
        clause = ", ".join(f"{k} = ?" for k in values)
        self.db.execute(f"UPDATE jobs SET {clause} WHERE id = ?", (*values.values(), job_id))
        self.db.commit()

    def counts(self):
        return dict(self.db.execute("SELECT status, COUNT(*) FROM jobs GROUP BY status").fetchall())
