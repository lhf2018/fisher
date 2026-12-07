from __future__ import annotations

import json
import sqlite3
import threading
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from .config import default_settings
from .models import BrowserSnapshot, FocusSample

TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M:%S"
SCHEMA_VERSION = 2


def to_timestamp(value: datetime) -> str:
    return value.strftime(TIMESTAMP_FORMAT)


def from_timestamp(value: str) -> datetime:
    return datetime.strptime(value, TIMESTAMP_FORMAT)


class Database:
    def __init__(self, db_path: Path) -> None:
        self._lock = threading.Lock()
        self.connection = sqlite3.connect(str(db_path), check_same_thread=False)
        self.connection.row_factory = sqlite3.Row

    def initialize(self) -> None:
        with self._lock:
            cursor = self.connection.cursor()
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
            cursor.executescript(
                """
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS consent (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    accepted_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS focus_samples (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    sampled_at TEXT NOT NULL,
                    app_name TEXT NOT NULL,
                    window_title TEXT NOT NULL,
                    process_id INTEGER NOT NULL,
                    domain TEXT,
                    category TEXT
                );

                CREATE INDEX IF NOT EXISTS idx_focus_samples_sampled_at
                ON focus_samples(sampled_at);

                CREATE TABLE IF NOT EXISTS browser_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    observed_at TEXT NOT NULL,
                    browser TEXT NOT NULL,
                    domain TEXT NOT NULL,
                    title TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_browser_events_observed_at
                ON browser_events(observed_at);

                CREATE TABLE IF NOT EXISTS review_notes (
                    day TEXT PRIMARY KEY,
                    note TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )
            version = int(cursor.execute("PRAGMA user_version").fetchone()[0])
            if version < SCHEMA_VERSION:
                cursor.execute("PRAGMA user_version = {0}".format(SCHEMA_VERSION))
            self.connection.commit()
        self.ensure_default_settings()

    def close(self) -> None:
        with self._lock:
            self.connection.close()

    def ensure_default_settings(self) -> None:
        settings = default_settings()
        for key, value in settings.items():
            if self.get_setting(key) is None:
                self.set_setting(key, value)

    def get_setting(self, key: str, default: Optional[Any] = None) -> Any:
        with self._lock:
            row = self.connection.execute(
                "SELECT value FROM settings WHERE key = ?",
                (key,),
            ).fetchone()
        if row is None:
            return default
        return json.loads(row["value"])

    def set_setting(self, key: str, value: Any) -> None:
        payload = json.dumps(value)
        with self._lock:
            self.connection.execute(
                """
                INSERT OR REPLACE INTO settings(key, value)
                VALUES (?, ?)
                """,
                (key, payload),
            )
            self.connection.commit()

    def load_settings(self) -> Dict[str, Any]:
        result = default_settings()
        with self._lock:
            rows = self.connection.execute("SELECT key, value FROM settings").fetchall()
        for row in rows:
            result[row["key"]] = json.loads(row["value"])
        return result

    def has_consent(self) -> bool:
        with self._lock:
            row = self.connection.execute("SELECT accepted_at FROM consent WHERE id = 1").fetchone()
        return row is not None

    def record_consent(self, accepted_at: datetime) -> None:
        with self._lock:
            self.connection.execute(
                """
                INSERT OR REPLACE INTO consent(id, accepted_at)
                VALUES (1, ?)
                """,
                (to_timestamp(accepted_at),),
            )
            self.connection.commit()

    def insert_focus_sample(self, sample: FocusSample) -> None:
        with self._lock:
            self.connection.execute(
                """
                INSERT INTO focus_samples(
                    sampled_at, app_name, window_title, process_id, domain, category
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    to_timestamp(sample.sampled_at),
                    sample.app_name,
                    sample.window_title,
                    sample.process_id,
                    sample.domain,
                    sample.category,
                ),
            )
            self.connection.commit()

    def insert_browser_event(self, snapshot: BrowserSnapshot) -> None:
        with self._lock:
            self.connection.execute(
                """
                INSERT INTO browser_events(observed_at, browser, domain, title)
                VALUES (?, ?, ?, ?)
                """,
                (
                    to_timestamp(snapshot.observed_at),
                    snapshot.browser,
                    snapshot.domain,
                    snapshot.title,
                ),
            )
            self.connection.commit()

    def cleanup_old_data(self, retention_days: int) -> None:
        cutoff = datetime.now() - timedelta(days=retention_days)
        cutoff_value = to_timestamp(cutoff)
        with self._lock:
            self.connection.execute(
                "DELETE FROM focus_samples WHERE sampled_at < ?",
                (cutoff_value,),
            )
            self.connection.execute(
                "DELETE FROM browser_events WHERE observed_at < ?",
                (cutoff_value,),
            )
            self.connection.commit()

    def delete_all_data(self) -> None:
        with self._lock:
            self.connection.execute("DELETE FROM focus_samples")
            self.connection.execute("DELETE FROM browser_events")
            self.connection.execute("DELETE FROM review_notes")
            self.connection.commit()

    def fetch_focus_samples(self, start: datetime, end: datetime) -> List[sqlite3.Row]:
        with self._lock:
            rows = self.connection.execute(
                """
                SELECT sampled_at, app_name, window_title, process_id, domain, category
                FROM focus_samples
                WHERE sampled_at >= ? AND sampled_at < ?
                ORDER BY sampled_at ASC
                """,
                (to_timestamp(start), to_timestamp(end)),
            ).fetchall()
        return rows

    def fetch_today_focus_samples(self) -> List[sqlite3.Row]:
        today = date.today()
        start = datetime.combine(today, datetime.min.time())
        end = start + timedelta(days=1)
        return self.fetch_focus_samples(start, end)

    def get_review_note(self, day: date) -> str:
        with self._lock:
            row = self.connection.execute(
                "SELECT note FROM review_notes WHERE day = ?",
                (day.isoformat(),),
            ).fetchone()
        return str(row["note"]) if row is not None else ""

    def save_review_note(self, day: date, note: str) -> None:
        note = (note or "").strip()
        with self._lock:
            if note:
                self.connection.execute(
                    """
                    INSERT OR REPLACE INTO review_notes(day, note, updated_at)
                    VALUES (?, ?, ?)
                    """,
                    (day.isoformat(), note, to_timestamp(datetime.now())),
                )
            else:
                self.connection.execute(
                    "DELETE FROM review_notes WHERE day = ?",
                    (day.isoformat(),),
                )
            self.connection.commit()

    def latest_browser_event_at(self) -> Optional[datetime]:
        with self._lock:
            row = self.connection.execute(
                "SELECT MAX(observed_at) AS observed_at FROM browser_events"
            ).fetchone()
        if row is None or row["observed_at"] is None:
            return None
        return from_timestamp(row["observed_at"])

    def latest_focus_sample(self) -> Optional[sqlite3.Row]:
        with self._lock:
            row = self.connection.execute(
                """
                SELECT sampled_at, app_name, window_title, process_id, domain, category
                FROM focus_samples
                ORDER BY sampled_at DESC
                LIMIT 1
                """
            ).fetchone()
        return row
