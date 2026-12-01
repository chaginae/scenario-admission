from __future__ import annotations

import sqlite3
import threading
import uuid
from pathlib import Path


class ReportStore:
    def __init__(self, path: str) -> None:
        self.path = path
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.execute(
            """
            create table if not exists reports (
                id text primary key,
                created_at text not null,
                scenario_name text not null,
                mode text not null,
                body text not null
            )
            """
        )
        self._conn.commit()

    def save(self, created_at: str, scenario_name: str, mode: str, body: str) -> str:
        report_id = str(uuid.uuid4())
        with self._lock:
            self._conn.execute(
                "insert into reports (id, created_at, scenario_name, mode, body) values (?, ?, ?, ?, ?)",
                (report_id, created_at, scenario_name, mode, body),
            )
            self._conn.commit()
        return report_id

    def get(self, report_id: str) -> str | None:
        with self._lock:
            row = self._conn.execute("select body from reports where id = ?", (report_id,)).fetchone()
        if row is None:
            return None
        return str(row[0])

    def close(self) -> None:
        with self._lock:
            self._conn.close()
