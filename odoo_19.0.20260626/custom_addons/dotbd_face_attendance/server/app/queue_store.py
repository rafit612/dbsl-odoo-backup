"""SQLite offline queue: buffers events so nothing is lost when Odoo is unreachable."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS event_queue (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    kind       TEXT NOT NULL,
    payload    TEXT NOT NULL,
    created_at REAL NOT NULL,
    attempts   INTEGER NOT NULL DEFAULT 0,
    sent       INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_queue_pending ON event_queue(sent, id);
"""


class QueueStore:
    def __init__(self, path: str | Path):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        with self._connect() as con:
            con.executescript(_SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.path, timeout=10)
        con.execute("PRAGMA journal_mode=WAL")
        return con

    def enqueue(self, kind: str, payload: dict) -> int:
        with self._lock, self._connect() as con:
            cur = con.execute(
                "INSERT INTO event_queue(kind, payload, created_at) VALUES (?, ?, ?)",
                (kind, json.dumps(payload), time.time()),
            )
            return cur.lastrowid

    def pending(self, limit: int = 100) -> list[tuple[int, str, dict, int]]:
        with self._connect() as con:
            rows = con.execute(
                "SELECT id, kind, payload, attempts FROM event_queue "
                "WHERE sent=0 ORDER BY id LIMIT ?",
                (limit,),
            ).fetchall()
        return [(r[0], r[1], json.loads(r[2]), r[3]) for r in rows]

    def mark_sent(self, event_id: int) -> None:
        with self._lock, self._connect() as con:
            con.execute("UPDATE event_queue SET sent=1 WHERE id=?", (event_id,))

    def mark_dead(self, event_id: int) -> None:
        """Quarantine a poison event (Odoo keeps rejecting it) so it stops blocking the queue.
        Uses sent=2 to keep it out of the pending set while distinguishing it from clean sends."""
        with self._lock, self._connect() as con:
            con.execute("UPDATE event_queue SET sent=2 WHERE id=?", (event_id,))

    def mark_attempt(self, event_id: int) -> None:
        with self._lock, self._connect() as con:
            con.execute("UPDATE event_queue SET attempts=attempts+1 WHERE id=?", (event_id,))

    def purge_sent(self, older_than_days: float = 7) -> int:
        cutoff = time.time() - older_than_days * 86400
        with self._lock, self._connect() as con:
            cur = con.execute(
                "DELETE FROM event_queue WHERE sent IN (1, 2) AND created_at < ?", (cutoff,)
            )
            return cur.rowcount

    def stats(self) -> dict:
        with self._connect() as con:
            pending = con.execute("SELECT COUNT(*) FROM event_queue WHERE sent=0").fetchone()[0]
            total = con.execute("SELECT COUNT(*) FROM event_queue").fetchone()[0]
        return {"pending": pending, "total": total}
