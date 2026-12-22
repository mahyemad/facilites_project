"""Shared helpers for the Complaints, Golf Cart, Locker, Lost & Found, and Maintenance services.

Every service keeps its own tables in the shared SQLite file. These helpers open the database,
check input, and convert stored text back to Python values. Invalid input raises ValueError with
the field name as its message, and wrong roles raise PermissionError.
"""

import sqlite3
import uuid
from contextlib import closing
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

CAMPUS_TIME = ZoneInfo("Africa/Cairo")


def connect(store, schema):
    """Open the database and create any missing tables from `schema` (a list of statements)."""
    conn = sqlite3.connect(store)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            for statement in schema:
                conn.execute(statement)
    except Exception:
        conn.close()
        raise
    return closing(conn)


def new_reference():
    return str(uuid.uuid4())


def campus(value, field):
    """Return a timezone-aware datetime in Cairo time, or raise ValueError(field)."""
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError(field)
    return value.astimezone(CAMPUS_TIME)


def text(value, field):
    """Return stripped text, or raise ValueError(field) when it is missing or blank."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(field)
    return value.strip()


def optional_text(value, field):
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ValueError(field)
    return value.strip()


def choice(value, options, field):
    if value not in options:
        raise ValueError(field)
    return value


def as_date(value, field):
    if isinstance(value, str):
        try:
            value = date.fromisoformat(value)
        except ValueError:
            raise ValueError(field) from None
    if not isinstance(value, date) or isinstance(value, datetime):
        raise ValueError(field)
    return value


def as_time(value, field):
    if isinstance(value, str):
        try:
            value = time.fromisoformat(value)
        except ValueError:
            raise ValueError(field) from None
    if not isinstance(value, time) or value.tzinfo is not None:
        raise ValueError(field)
    return value


def at_campus(day, clock):
    """Combine a date and a naive time into a Cairo datetime."""
    return datetime.combine(day, clock, CAMPUS_TIME)


def require_role(actual, *allowed):
    if actual not in allowed:
        raise PermissionError("Unauthorized")


DATETIME_FIELDS = {"submitted_at", "created_at", "at", "decided_at", "asked_at", "replied_at", "resolved_at",
                   "expires_at", "recorded_at", "start_at", "collected_at", "returned_at", "assigned_at",
                   "completed_at", "verified_at", "cancelled_at", "changed_at", "received_at"}
DATE_FIELDS = {"incident_date", "trip_date", "start_date", "end_date", "date_lost", "date_found", "item_date"}
TIME_FIELDS = {"incident_time", "requested_time", "confirmed_time", "pickup_time"}


def row(record, drop=()):
    """Turn a database row into a dict of Python values, leaving out the `drop` keys."""
    result = {}
    for key in record.keys():
        if key in drop:
            continue
        value = record[key]
        if value is not None:
            if key in DATETIME_FIELDS:
                value = datetime.fromisoformat(value)
            elif key in DATE_FIELDS:
                value = date.fromisoformat(value)
            elif key in TIME_FIELDS:
                value = time.fromisoformat(value)
        result[key] = value
    return result
