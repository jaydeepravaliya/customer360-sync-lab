from __future__ import annotations

from datetime import datetime, timezone


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def seed_time(minutes: int) -> str:
    return datetime(2026, 1, 1, 12, minutes, tzinfo=timezone.utc).isoformat()

