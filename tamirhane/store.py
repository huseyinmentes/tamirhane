"""The record of everything that happens to a job: an append-only event log in SQLite.

The orchestrator writes, the web interface only reads. A job row holds what the
board needs (state, title); everything else is an event, in the order it happened.
"""

from __future__ import annotations

import json
import sqlite3
import time
import uuid
from contextlib import contextmanager
from collections.abc import Iterator, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

STATES = ("queued", "planning", "reproducing", "fixing", "gating", "reviewing", "awaiting_approval", "approved", "stuck")
ACTIVE = ("planning", "reproducing", "fixing", "gating", "reviewing")  # someone is working on the job right now
OVER = ("awaiting_approval", "approved", "stuck")  # nobody is going to write more events on their own

_SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY, title TEXT NOT NULL, recipe TEXT NOT NULL, base_commit TEXT NOT NULL, statement TEXT NOT NULL,
    task_id TEXT, mode TEXT NOT NULL, config TEXT NOT NULL, state TEXT NOT NULL, detail TEXT NOT NULL,
    created REAL NOT NULL, updated REAL NOT NULL, position INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
    seq INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT NOT NULL REFERENCES jobs(id), ts REAL NOT NULL,
    role TEXT NOT NULL, kind TEXT NOT NULL, data TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS events_by_job ON events (job_id, seq);
"""


@dataclass
class Job:
    id: str
    title: str
    recipe: str
    base_commit: str
    statement: str
    task_id: str | None
    mode: str  # one of orchestrator.MODES
    config: dict
    state: str
    detail: str
    created: float
    updated: float


@dataclass
class Event:
    seq: int
    job_id: str
    ts: float
    role: str  # who caused it: a role id, "gate", "system" or "human"
    kind: str
    data: dict


_JOB_COLUMNS = "id, title, recipe, base_commit, statement, task_id, mode, config, state, detail, created, updated"


def _job(row: tuple) -> Job:
    values = list(row)
    values[7] = json.loads(values[7])
    return Job(*values)


class Store:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._open() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(_SCHEMA)

    @contextmanager
    def _open(self, write: bool = False) -> Iterator[sqlite3.Connection]:
        # One connection per call: jobs run in their own threads and the web server reads from others.
        db = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        try:
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db
            if write:
                db.execute("COMMIT")
        except BaseException:
            if write and db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    @staticmethod
    def _event(db: sqlite3.Connection, job_id: str, role: str, kind: str, data: dict) -> int:
        cursor = db.execute("INSERT INTO events (job_id, ts, role, kind, data) VALUES (?, ?, ?, ?, ?)",
                            (job_id, time.time(), role, kind, json.dumps(data, ensure_ascii=False)))
        return cursor.lastrowid

    def create_job(self, *, title: str, recipe: str, base_commit: str, statement: str, task_id: str | None = None,
                   mode: str = "team", config: dict | None = None) -> Job:
        now = time.time()
        job = Job(id=uuid.uuid4().hex[:10], title=title, recipe=recipe, base_commit=base_commit, statement=statement,
                  task_id=task_id, mode=mode, config=config or {}, state="queued", detail="", created=now, updated=now)
        with self._open(write=True) as db:
            position = db.execute("SELECT COALESCE(MAX(position), 0) + 1 FROM jobs").fetchone()[0]
            db.execute(f"INSERT INTO jobs ({_JOB_COLUMNS}, position) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                       (job.id, job.title, job.recipe, job.base_commit, job.statement, job.task_id, job.mode,
                        json.dumps(job.config, ensure_ascii=False), job.state, job.detail, job.created, job.updated, position))
            self._event(db, job.id, "system", "state", {"from": None, "to": "queued", "detail": ""})
        return job

    def job(self, job_id: str) -> Job | None:
        with self._open() as db:
            row = db.execute(f"SELECT {_JOB_COLUMNS} FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return _job(row) if row else None

    def jobs(self) -> list[Job]:
        """Every job, newest first."""
        with self._open() as db:
            rows = db.execute(f"SELECT {_JOB_COLUMNS} FROM jobs ORDER BY position DESC").fetchall()
        return [_job(row) for row in rows]

    def set_state(self, job_id: str, state: str, detail: str = "") -> None:
        if state not in STATES:
            raise ValueError(f"unknown state: {state}")
        with self._open(write=True) as db:
            row = db.execute("SELECT state FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if row is None:
                raise KeyError(job_id)
            db.execute("UPDATE jobs SET state = ?, detail = ?, updated = ? WHERE id = ?", (state, detail, time.time(), job_id))
            self._event(db, job_id, "system", "state", {"from": row[0], "to": state, "detail": detail})

    def add(self, job_id: str, role: str, kind: str, data: dict) -> int:
        """Append one event and return its sequence number."""
        with self._open(write=True) as db:
            if db.execute("SELECT 1 FROM jobs WHERE id = ?", (job_id,)).fetchone() is None:
                raise KeyError(job_id)
            return self._event(db, job_id, role, kind, data)

    def events(self, job_id: str | None = None, after: int = 0, limit: int = 1000,
               kinds: Sequence[str] | None = None) -> list[Event]:
        """Events with a sequence number above `after`, oldest first; of one job or of all, of every kind or of some."""
        query = "SELECT seq, job_id, ts, role, kind, data FROM events WHERE seq > ?"
        args: list = [after]
        if job_id is not None:
            query += " AND job_id = ?"
            args.append(job_id)
        if kinds is not None:
            query += f" AND kind IN ({', '.join('?' for _ in kinds)})"
            args += list(kinds)
        with self._open() as db:
            rows = db.execute(query + " ORDER BY seq LIMIT ?", (*args, limit)).fetchall()
        return [Event(seq, job, ts, role, kind, json.loads(data)) for seq, job, ts, role, kind, data in rows]

    def export_job(self, job_id: str) -> dict | None:
        """A job and everything that happened to it, as plain data that can be kept in a file."""
        job = self.job(job_id)
        if job is None:
            return None
        events = self.events(job_id, limit=-1)
        return {"job": asdict(job), "events": [{"ts": e.ts, "role": e.role, "kind": e.kind, "data": e.data} for e in events]}

    def import_job(self, record: dict) -> bool:
        """Put an exported job into this store as a recording. A job that is already here is left alone (False)."""
        job = Job(**record["job"])
        job.config = {**job.config, "recorded": True}
        with self._open(write=True) as db:
            if db.execute("SELECT 1 FROM jobs WHERE id = ?", (job.id,)).fetchone() is not None:
                return False
            position = db.execute("SELECT COALESCE(MAX(position), 0) + 1 FROM jobs").fetchone()[0]
            db.execute(f"INSERT INTO jobs ({_JOB_COLUMNS}, position) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                       (job.id, job.title, job.recipe, job.base_commit, job.statement, job.task_id, job.mode,
                        json.dumps(job.config, ensure_ascii=False), job.state, job.detail, job.created, job.updated, position))
            db.executemany("INSERT INTO events (job_id, ts, role, kind, data) VALUES (?, ?, ?, ?, ?)",
                           [(job.id, e["ts"], e["role"], e["kind"], json.dumps(e["data"], ensure_ascii=False)) for e in record["events"]])
        return True

    def interrupt_running(self) -> int:
        """After a restart nobody is working on the jobs that were in progress, and nobody will start the ones that
        were waiting: their queue lived in the server that is gone. Say so instead of showing them as running or waiting."""
        left = ("queued", *ACTIVE)
        marks = ", ".join("?" for _ in left)
        with self._open(write=True) as db:
            rows = db.execute(f"SELECT id, state FROM jobs WHERE state IN ({marks})", left).fetchall()
            for job_id, state in rows:
                db.execute("UPDATE jobs SET state = 'stuck', detail = 'interrupted', updated = ? WHERE id = ?", (time.time(), job_id))
                self._event(db, job_id, "system", "state", {"from": state, "to": "stuck", "detail": "interrupted"})
        return len(rows)
