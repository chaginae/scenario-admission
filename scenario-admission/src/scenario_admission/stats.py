from __future__ import annotations

import threading
from collections import Counter
from datetime import datetime, timezone


class RequestStats:
    def __init__(self) -> None:
        self.started_at = datetime.now(timezone.utc)
        self._counts: Counter[str] = Counter()
        self._lock = threading.Lock()

    def record(self, status_code: int) -> None:
        with self._lock:
            self._counts[str(status_code)] += 1

    def snapshot(self) -> dict:
        with self._lock:
            by_status = dict(sorted(self._counts.items()))
            total = sum(self._counts.values())
        return {
            "started_at": self.started_at.isoformat(),
            "requests": {"total": total, "by_status": by_status},
        }
