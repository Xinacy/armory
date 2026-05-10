import csv
import io
from datetime import timedelta
from typing import Literal

import numpy as np
from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from core.errors import not_found
from core.time import iso_z, resolve_time_range, utc_now
from models import Sensor, SensorReading

router = APIRouter(prefix="/sensors", tags=["sensors"])


class SensorOut(BaseModel):
    id: str
    name: str
    unit: str
    description: str | None
    is_active: bool


class ReadingOut(BaseModel):
    timestamp: str
    value: float
    unit: str


class ReadingsResponse(BaseModel):
    sensor: SensorOut
    start: str
    end: str
    count: int
    readings: list[ReadingOut]


class StatsResponse(BaseModel):
    sensor: SensorOut
    start: str
    end: str
    stats: dict[str, float | int | None]


def sensor_to_out(sensor: Sensor) -> SensorOut:
    return SensorOut(
        id=sensor.id,
        name=sensor.name,
        unit=sensor.unit,
        description=sensor.description,
        is_active=sensor.is_active,
    )


async def get_sensor_or_404(sensor_id: str) -> Sensor:
    sensor = await Sensor.get_or_none(id=sensor_id)
    if sensor is None:
        raise not_found(f"sensor '{sensor_id}' does not exist")
    return sensor


def readings_query(sensor_id: str, start_at, end_at, order: Literal["asc", "desc"]):
    ordering = "timestamp" if order == "asc" else "-timestamp"
    return SensorReading.filter(
        sensor_id=sensor_id, timestamp__gte=start_at, timestamp__lte=end_at
    ).order_by(ordering)


@router.get("", response_model=list[SensorOut])
async def list_sensors() -> list[SensorOut]:
    sensors = await Sensor.all().order_by("id")
    return [sensor_to_out(sensor) for sensor in sensors]


@router.get("/{sensor_id}/readings", response_model=ReadingsResponse)
async def get_readings(
    sensor_id: str,
    start: str | None = None,
    end: str | None = None,
    limit: int = Query(default=500, ge=1, le=5000),
    order: Literal["asc", "desc"] = "desc",
) -> ReadingsResponse:
    sensor = await get_sensor_or_404(sensor_id)
    start_at, end_at = resolve_time_range(start, end)
    rows = await readings_query(sensor_id, start_at, end_at, order).limit(limit)
    readings = [
        ReadingOut(timestamp=iso_z(row.timestamp), value=row.value, unit=row.unit)
        for row in rows
    ]
    return ReadingsResponse(
        sensor=sensor_to_out(sensor),
        start=iso_z(start_at),
        end=iso_z(end_at),
        count=len(readings),
        readings=readings,
    )


@router.get("/{sensor_id}/stats", response_model=StatsResponse)
async def get_stats(
    sensor_id: str,
    window: int = Query(default=60, ge=1, le=60 * 24 * 30),
) -> StatsResponse:
    sensor = await get_sensor_or_404(sensor_id)
    end_at = utc_now()
    start_at = end_at - timedelta(minutes=window)
    values = await SensorReading.filter(
        sensor_id=sensor_id,
        timestamp__gte=start_at,
        timestamp__lte=end_at,
    ).values_list("value", flat=True)
    count = len(values)
    value_array = np.asarray(values, dtype=float) if count else None
    stats = {
        "avg": float(np.mean(value_array)) if value_array is not None else None,
        "min": float(np.min(value_array)) if value_array is not None else None,
        "max": float(np.max(value_array)) if value_array is not None else None,
        "stddev": float(np.std(value_array)) if value_array is not None else None,
        "count": count,
    }
    return StatsResponse(
        sensor=sensor_to_out(sensor),
        start=iso_z(start_at),
        end=iso_z(end_at),
        stats=stats,
    )


@router.get("/{sensor_id}/readings/export")
async def export_readings(
    sensor_id: str,
    start: str | None = None,
    end: str | None = None,
    limit: int = Query(default=5000, ge=1, le=50000),
) -> StreamingResponse:
    sensor = await get_sensor_or_404(sensor_id)
    start_at, end_at = resolve_time_range(start, end)
    rows = await readings_query(sensor_id, start_at, end_at, "asc").limit(limit)

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["timestamp", "sensor_id", "sensor_name", "value", "unit"])
    for row in rows:
        writer.writerow(
            [iso_z(row.timestamp), sensor.id, sensor.name, row.value, row.unit]
        )
    buffer.seek(0)

    filename = f"{sensor.id}_readings.csv"
    return StreamingResponse(
        iter([buffer.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
