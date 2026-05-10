from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from core.errors import not_found
from core.time import iso_z, parse_time
from models import Alarm, AlarmEvent, Sensor
from services.alarms import ALARM_FUNCTIONS, evaluate_alarm

router = APIRouter(prefix="/alarms", tags=["alarms"])

AlarmFunction = Literal["avg", "max", "min", "stddev"]


class AlarmCreate(BaseModel):
    sensor_id: str
    function: AlarmFunction
    window_minutes: int = Field(ge=1, le=60 * 24 * 30)
    threshold: float


class AlarmOut(BaseModel):
    id: int
    sensor_id: str
    sensor_name: str
    function: str
    window_minutes: int
    threshold: float
    state: str
    last_value: float | None
    last_evaluated_at: str | None
    last_fired_at: str | None
    created_at: str


class AlarmEventOut(BaseModel):
    id: int
    timestamp: str
    state: str
    aggregate_value: float | None
    threshold: float
    message: str


def alarm_to_out(alarm: Alarm) -> AlarmOut:
    return AlarmOut(
        id=alarm.id,
        sensor_id=alarm.sensor_id,
        sensor_name=alarm.sensor.name,
        function=alarm.function,
        window_minutes=alarm.window_minutes,
        threshold=alarm.threshold,
        state=alarm.state,
        last_value=alarm.last_value,
        last_evaluated_at=(
            iso_z(alarm.last_evaluated_at) if alarm.last_evaluated_at else None
        ),
        last_fired_at=iso_z(alarm.last_fired_at) if alarm.last_fired_at else None,
        created_at=iso_z(alarm.created_at),
    )


async def get_alarm_or_404(alarm_id: int) -> Alarm:
    alarm = await Alarm.get_or_none(id=alarm_id).prefetch_related("sensor")
    if alarm is None:
        raise not_found(f"alarm '{alarm_id}' does not exist")
    return alarm


@router.post("", response_model=AlarmOut, status_code=201)
async def create_alarm(payload: AlarmCreate) -> AlarmOut:
    if payload.function not in ALARM_FUNCTIONS:
        raise HTTPException(
            400,
            {
                "error": "invalid_parameter",
                "message": "function must be one of avg, max, min, stddev",
            },
        )
    sensor = await Sensor.get_or_none(id=payload.sensor_id)
    if sensor is None:
        raise not_found(f"sensor '{payload.sensor_id}' does not exist")
    alarm = await Alarm.create(
        sensor=sensor,
        function=payload.function,
        window_minutes=payload.window_minutes,
        threshold=payload.threshold,
    )
    alarm.sensor = sensor
    alarm = await evaluate_alarm(alarm)
    alarm.sensor = sensor
    return alarm_to_out(alarm)


@router.get("", response_model=list[AlarmOut])
async def list_alarms() -> list[AlarmOut]:
    alarms = await Alarm.all().prefetch_related("sensor").order_by("id")
    return [alarm_to_out(alarm) for alarm in alarms]


@router.delete("/{alarm_id}", status_code=204)
async def delete_alarm(alarm_id: int) -> None:
    deleted = await Alarm.filter(id=alarm_id).delete()
    if not deleted:
        raise not_found(f"alarm '{alarm_id}' does not exist")


@router.get("/{alarm_id}/history", response_model=list[AlarmEventOut])
async def get_alarm_history(
    alarm_id: int,
    since: str | None = None,
    limit: int = Query(default=100, ge=1, le=1000),
) -> list[AlarmEventOut]:
    await get_alarm_or_404(alarm_id)
    query = AlarmEvent.filter(alarm_id=alarm_id)
    since_at = parse_time(since, "since")
    if since_at is not None:
        query = query.filter(timestamp__gte=since_at)
    events = await query.order_by("-timestamp").limit(limit)
    return [
        AlarmEventOut(
            id=event.id,
            timestamp=iso_z(event.timestamp),
            state=event.state,
            aggregate_value=event.aggregate_value,
            threshold=event.threshold,
            message=event.message,
        )
        for event in events
    ]
