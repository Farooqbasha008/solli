"""Date and time helpers.

The model is asked to resolve relative Tamil time words itself, but its answer is
only trusted after it passes through here: a date it invents is dropped, not shown.
Everything is Asia/Kolkata by default, which is where the app runs.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TIME_RE = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")

WEEKDAYS = {
    "monday": 0, "mon": 0, "திங்கள்": 0, "திங்கட்கிழமை": 0,
    "tuesday": 1, "tue": 1, "செவ்வாய்": 1, "செவ்வாய்க்கிழமை": 1,
    "wednesday": 2, "wed": 2, "புதன்": 2, "புதன்கிழமை": 2,
    "thursday": 3, "thu": 3, "வியாழன்": 3, "வியாழக்கிழமை": 3,
    "friday": 4, "fri": 4, "வெள்ளி": 4, "வெள்ளிக்கிழமை": 4,
    "saturday": 5, "sat": 5, "சனி": 5, "சனிக்கிழமை": 5,
    "sunday": 6, "sun": 6, "ஞாயிறு": 6, "ஞாயிற்றுக்கிழமை": 6,
}


def today_ist() -> date:
    return datetime.now(IST).date()


def clean_date(value: object, today: date | None = None, horizon_days: int = 400) -> str | None:
    """Return YYYY-MM-DD only if it is a real date near today, else None."""
    if not isinstance(value, str):
        return None
    value = value.strip()
    if not DATE_RE.match(value):
        return None
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        return None
    base = today or today_ist()
    if not (base - timedelta(days=1) <= parsed <= base + timedelta(days=horizon_days)):
        return None
    return parsed.isoformat()


def clean_time(value: object) -> str | None:
    """Return HH:MM in 24h form, else None. Accepts 9:00, 09:00, 21:30."""
    if not isinstance(value, str):
        return None
    value = value.strip()
    if not TIME_RE.match(value):
        return None
    hours, minutes = value.split(":")
    return f"{int(hours):02d}:{minutes}"


def resolve_relative(word: str, today: date | None = None) -> str | None:
    """Resolve the handful of English words the prompt is allowed to echo back."""
    base = today or today_ist()
    key = word.strip().lower()
    if key in {"today", "இன்று"}:
        return base.isoformat()
    if key in {"tomorrow", "நாளை", "நாளைக்கு"}:
        return (base + timedelta(days=1)).isoformat()
    if key in {"day after tomorrow", "நாளை மறுநாள்"}:
        return (base + timedelta(days=2)).isoformat()
    if key in WEEKDAYS:
        delta = (WEEKDAYS[key] - base.weekday()) % 7
        return (base + timedelta(days=delta or 7)).isoformat()
    return None


def human_date(iso: str | None) -> str:
    """Small label for the UI: Today, Tomorrow, or Fri 2 Jan."""
    if not iso:
        return ""
    try:
        parsed = date.fromisoformat(iso)
    except ValueError:
        return ""
    base = today_ist()
    if parsed == base:
        return "Today"
    if parsed == base + timedelta(days=1):
        return "Tomorrow"
    if parsed == base - timedelta(days=1):
        return "Yesterday"
    return parsed.strftime("%a %-d %b")
