"""Display UTC database timestamps in Beijing time without changing storage."""
from datetime import timezone, timedelta

BEIJING = timezone(timedelta(hours=8))


def format_beijing(value):
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(BEIJING).strftime("%Y-%m-%d %H:%M")
