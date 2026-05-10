import asyncio

from models import Sensor, SensorReading

from core.config import POLL_INTERVAL_SECONDS
from core.logging import log_event
from core.time import utc_now
from services.sensors import READERS, SensorSample


async def run_sensor_poller(
    stop_event: asyncio.Event,
    interval_seconds: float = POLL_INTERVAL_SECONDS,
) -> None:
    await log_event(
        "info",
        "poller",
        "sensor poller started",
        interval_seconds=interval_seconds,
    )
    while not stop_event.is_set():
        await poll_once()
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval_seconds)
        except TimeoutError:
            pass
    await log_event("info", "poller", "sensor poller stopped")


async def poll_once() -> None:
    for reader in READERS:
        try:
            sample = await reader()
            if sample is None:
                await log_event(
                    "warn",
                    "poller",
                    "sensor unavailable",
                    reader=reader.__name__,
                )
                continue
            await record_sample(sample)
        except Exception as exc:
            await log_event(
                "error",
                "poller",
                "sensor polling failed",
                reader=reader.__name__,
                error=str(exc),
            )


async def record_sample(sample: SensorSample) -> None:
    sensor, _ = await Sensor.get_or_create(
        id=sample.sensor_id,
        defaults={
            "name": sample.name,
            "unit": sample.unit,
            "description": sample.description,
            "is_active": True,
        },
    )
    changed = False
    if sensor.name != sample.name:
        sensor.name = sample.name
        changed = True
    if sensor.unit != sample.unit:
        sensor.unit = sample.unit
        changed = True
    if sensor.description != sample.description:
        sensor.description = sample.description
        changed = True
    if changed:
        await sensor.save()

    await SensorReading.create(
        sensor=sensor,
        timestamp=utc_now(),
        value=sample.value,
        unit=sample.unit,
    )
    await log_event(
        "info",
        "poller",
        "sensor reading recorded",
        sensor=sample.sensor_id,
        value=sample.value,
        unit=sample.unit,
    )
