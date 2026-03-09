from __future__ import annotations

from datetime import date, datetime
from functools import lru_cache
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.core.config import get_settings


@lru_cache(maxsize=1)
def get_app_timezone() -> ZoneInfo:
    name = get_settings().APP_TIMEZONE
    try:
        return ZoneInfo(name)
    except ZoneInfoNotFoundError:
        return ZoneInfo("America/New_York")


def now_in_app_tz() -> datetime:
    return datetime.now(get_app_timezone())


def today_in_app_tz() -> date:
    return now_in_app_tz().date()

