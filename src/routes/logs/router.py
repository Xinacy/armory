from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from core.logging import VALID_LEVELS
from core.time import iso_z, parse_time
from models import AppLog

router = APIRouter(prefix="/logs", tags=["logs"])


class LogOut(BaseModel):
    timestamp: str
    level: str
    component: str
    message: str
    fields: dict


@router.get("", response_model=list[LogOut])
async def get_logs(
    level: str | None = None,
    since: str | None = None,
    limit: int = Query(default=100, ge=1, le=1000),
) -> list[LogOut]:
    query = AppLog.all()
    if level is not None:
        normalized = level.lower()
        if normalized not in VALID_LEVELS:
            raise HTTPException(
                400,
                {
                    "error": "invalid_parameter",
                    "message": "level must be one of debug, info, warn, error",
                },
            )
        query = query.filter(level=normalized)
    since_at = parse_time(since, "since")
    if since_at is not None:
        query = query.filter(timestamp__gte=since_at)
    rows = await query.order_by("-timestamp").limit(limit)
    return [
        LogOut(
            timestamp=iso_z(row.timestamp),
            level=row.level,
            component=row.component,
            message=row.message,
            fields=row.fields or {},
        )
        for row in rows
    ]
