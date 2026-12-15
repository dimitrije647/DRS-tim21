"""UTC time conventions.

- Store timestamps as timezone-aware UTC (``DateTime(timezone=True)``).
- Create them with ``utc_now()``, never ``datetime.now()`` / ``datetime.utcnow()``.
- Serialise with ``to_iso()``: ISO 8601 with offset, e.g. 2026-12-14T19:47:50.736337+00:00.
- Calendar dates (e.g. date of birth) are serialised as YYYY-MM-DD.
"""

from datetime import date, datetime, timezone


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def to_iso(value: datetime | date | None) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).isoformat()
    return value.isoformat()
