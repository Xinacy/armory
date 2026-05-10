from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status


def utc_now() -> datetime:
    return datetime.now(UTC)


def as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def parse_time(value: str | None, name: str) -> datetime | None:
    if value is None:
        return None
    try:
        if value.isdigit():
            return datetime.fromtimestamp(int(value), UTC)
        normalized = value.replace("Z", "+00:00")
        return as_utc(datetime.fromisoformat(normalized))
    except ValueError as exc:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {
                "error": "invalid_parameter",
                "message": f"{name} must be ISO 8601 or epoch seconds",
            },
        ) from exc


def resolve_time_range(
    start: str | None, end: str | None, default_minutes: int = 60
) -> tuple[datetime, datetime]:
    end_at = parse_time(end, "end") or utc_now()
    start_at = parse_time(start, "start") or (
        end_at - timedelta(minutes=default_minutes)
    )
    if start_at >= end_at:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {"error": "invalid_parameter", "message": "start must be before end"},
        )
    return start_at, end_at


def iso_z(value: datetime) -> str:
    return as_utc(value).isoformat(timespec="milliseconds").replace("+00:00", "Z")
