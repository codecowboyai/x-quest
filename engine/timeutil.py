"""Time-zone helpers keep UTC evidence timestamps and local game dates distinct."""

from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def local_day(timestamp: str | datetime, time_zone: str) -> str:
    if isinstance(timestamp, str):
        value = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    else:
        value = timestamp
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    try:
        zone = ZoneInfo(time_zone)
    except ZoneInfoNotFoundError as exc:
        raise ValueError(f"Unknown time zone: {time_zone}") from exc
    return value.astimezone(zone).date().isoformat()


def utc_iso(value: datetime | None = None) -> str:
    value = (value or datetime.now(timezone.utc)).astimezone(timezone.utc)
    return value.isoformat().replace("+00:00", "Z")
