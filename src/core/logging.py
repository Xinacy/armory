from typing import Any

from models import AppLog

from .config import LOG_RETENTION_LIMIT
from .time import utc_now

VALID_LEVELS = {"debug", "info", "warn", "error"}


async def log_event(level: str, component: str, message: str, **fields: Any) -> AppLog:
    normalized = level.lower()
    if normalized not in VALID_LEVELS:
        normalized = "info"
    entry = await AppLog.create(
        timestamp=utc_now(),
        level=normalized,
        component=component,
        message=message,
        fields=fields,
    )
    await trim_logs()
    return entry


async def trim_logs() -> None:
    if LOG_RETENTION_LIMIT <= 0:
        return
    overflow = await AppLog.all().order_by("-timestamp").offset(LOG_RETENTION_LIMIT).values_list("id", flat=True)
    if overflow:
        await AppLog.filter(id__in=overflow).delete()
