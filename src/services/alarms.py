import asyncio
from datetime import timedelta

import numpy as np

from core.config import ALARM_EVALUATION_INTERVAL_SECONDS
from core.logging import log_event
from core.time import utc_now
from models import Alarm, AlarmEvent, SensorReading

ALARM_FUNCTIONS = {"avg", "max", "min", "stddev"}
ALARM_STATES = {"ok", "firing", "unknown"}


def solve_values(function: str, values: list[float]) -> float | None:
    if not values:
        return None
    value_array = np.asarray(values, dtype=float)
    if function == "avg":
        return float(np.mean(value_array))
    if function == "max":
        return float(np.max(value_array))
    if function == "min":
        return float(np.min(value_array))
    if function == "stddev":
        return float(np.std(value_array))
    raise ValueError(f"unsupported alarm function: {function}")


async def run_alarm_evaluator(
    stop_event: asyncio.Event,
    interval_seconds: float = ALARM_EVALUATION_INTERVAL_SECONDS,
) -> None:
    await log_event(
        "info",
        "alarms",
        "alarm evaluator started",
        interval_seconds=interval_seconds,
    )
    while not stop_event.is_set():
        await evaluate_once()
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval_seconds)
        except TimeoutError:
            pass
    await log_event("info", "alarms", "alarm evaluator stopped")


async def evaluate_once() -> None:
    alarms = await Alarm.all().prefetch_related("sensor")
    for alarm in alarms:
        try:
            await evaluate_alarm(alarm)
        except Exception as exc:
            await log_event(
                "error",
                "alarms",
                "alarm evaluation failed",
                alarm_id=alarm.id,
                error=str(exc),
            )


async def evaluate_alarm(alarm: Alarm) -> Alarm:
    now = utc_now()
    start_at = now - timedelta(minutes=alarm.window_minutes)
    values = await SensorReading.filter(
        sensor_id=alarm.sensor_id,
        timestamp__gte=start_at,
        timestamp__lte=now,
    ).values_list("value", flat=True)
    aggregate_value = solve_values(alarm.function, values)
    previous_state = alarm.state
    state = "unknown" if aggregate_value is None else (
        "firing" if aggregate_value > alarm.threshold else "ok"
    )

    alarm.state = state
    alarm.last_evaluated_at = now
    alarm.last_value = aggregate_value
    if state == "firing":
        alarm.last_fired_at = now
    await alarm.save()

    if state == "firing" and previous_state != "firing":
        message = (
            f"{alarm.function} over {alarm.window_minutes}m exceeded "
            f"{alarm.threshold:g}"
        )
        await AlarmEvent.create(
            alarm=alarm,
            timestamp=now,
            state=state,
            aggregate_value=aggregate_value,
            threshold=alarm.threshold,
            message=message,
        )
        await log_event(
            "warn",
            "alarms",
            "alarm firing",
            alarm_id=alarm.id,
            sensor_id=alarm.sensor_id,
            function=alarm.function,
            window_minutes=alarm.window_minutes,
            threshold=alarm.threshold,
            value=aggregate_value,
        )
    elif previous_state == "firing" and state == "ok":
        await log_event(
            "info",
            "alarms",
            "alarm cleared",
            alarm_id=alarm.id,
            sensor_id=alarm.sensor_id,
            value=aggregate_value,
        )

    return alarm
