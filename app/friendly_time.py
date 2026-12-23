"""Dates the way a learner would say them. No Tk, no I/O."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Optional

import config
from srs import parse_utc

_WEEKDAYS = (
    ("Thứ Hai", "Mon"),
    ("Thứ Ba", "Tue"),
    ("Thứ Tư", "Wed"),
    ("Thứ Năm", "Thu"),
    ("Thứ Sáu", "Fri"),
    ("Thứ Bảy", "Sat"),
    ("Chủ Nhật", "Sun"),
)


def friendly_day(day: date, *, today: Optional[date] = None) -> str:
    """Today, Yesterday, Tomorrow, or a short weekday and date."""
    today = today or date.today()
    if day == today:
        return config.ui("Hôm nay", "Today")
    if day == today - timedelta(days=1):
        return config.ui("Hôm qua", "Yesterday")
    if day == today + timedelta(days=1):
        return config.ui("Ngày mai", "Tomorrow")
    if day.year != today.year:
        return config.ui(f"{day:%d/%m/%Y}", f"{day.day} {day:%b %Y}")
    vi, en = _WEEKDAYS[day.weekday()]
    return config.ui(f"{vi} {day:%d/%m}", f"{en} {day.day} {day:%b}")


def friendly_iso_day(value: str, *, today: Optional[date] = None) -> str:
    """``friendly_day`` for a stored YYYY-MM-DD. Unknown text comes back unchanged."""
    try:
        return friendly_day(date.fromisoformat(str(value or "")), today=today)
    except ValueError:
        return str(value or "")


def friendly_moment(timestamp: str, *, today: Optional[date] = None) -> str:
    """Local day and time for a stored UTC timestamp. Empty when unreadable."""
    moment: Optional[datetime] = parse_utc(timestamp)
    if moment is None:
        return ""
    local = moment.astimezone()
    return f"{friendly_day(local.date(), today=today)}, {local:%H:%M}"
