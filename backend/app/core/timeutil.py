"""Datetimes as stored by both databases, made comparable."""

from datetime import datetime, timezone


def as_utc(moment: datetime | str) -> datetime:
    """A timezone-aware UTC datetime; SQLite hands timezone-aware columns back naive.

    An ISO string, as stored in JSON columns, is parsed first.
    """
    if isinstance(moment, str):
        moment = datetime.fromisoformat(moment)
    if moment.tzinfo is None:
        return moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)
