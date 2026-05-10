import asyncio
import json
import re
from .battery import read_battery
from dataclasses import dataclass


@dataclass(frozen=True)
class SensorSample:
    sensor_id: str
    name: str
    value: float
    unit: str
    description: str


async def _run_command(*args: str) -> str | None:
    try:
        process = await asyncio.create_subprocess_exec(
            *args,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        stdout, _ = await asyncio.wait_for(process.communicate(), timeout=5)
    except (FileNotFoundError, TimeoutError, OSError):
        return None
    if process.returncode != 0:
        return None
    return stdout.decode("utf-8", errors="ignore")


# async def read_battery_percent() -> SensorSample | None:
#     output = await _run_command("pmset", "-g", "batt")
#     if not output:
#         return None
#     match = re.search(r"(\d+)%", output)
#     if not match:
#         return None
#     return SensorSample(
#         sensor_id="battery",
#         name="Battery Charge",
#         value=float(match.group(1)),
#         unit="percent",
#         description="Battery state of charge reported by macOS pmset.",
#     )


def _coerce_float(value: object) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        match = re.search(r"-?\d+(?:\.\d+)?", value)
        if match:
            return float(match.group(0))
    return None


def _json_text(output: str) -> object | None:
    output = output.strip()
    if not output:
        return None
    start = min(
        [idx for idx in (output.find("{"), output.find("[")) if idx >= 0],
        default=-1,
    )
    if start < 0:
        return None
    try:
        return json.loads(output[start:])
    except json.JSONDecodeError:
        return None


def _name_from_mapping(item: dict[object, object]) -> str:
    parts = []
    for key in ("name", "Name", "description", "Description", "key", "Key", "id", "ID"):
        value = item.get(key)
        if value is not None:
            parts.append(str(value))
    return " ".join(parts)


def _value_from_mapping(item: dict[object, object]) -> float | None:
    for key in (
        "value",
        "Value",
        "temperature",
        "Temperature",
        "temp",
        "Temp",
        "celsius",
        "Celsius",
    ):
        if key in item:
            value = _coerce_float(item[key])
            if value is not None:
                return value
    for value in item.values():
        coerced = _coerce_float(value)
        if coerced is not None:
            return coerced
    return None


def _walk_json_values(data: object) -> list[tuple[str, float]]:
    values: list[tuple[str, float]] = []
    if isinstance(data, dict):
        name = _name_from_mapping(data)
        value = _value_from_mapping(data)
        if name and value is not None:
            values.append((name, value))
        for key, child in data.items():
            child_values = _walk_json_values(child)
            values.extend(
                (f"{key} {child_name}", child_value)
                for child_name, child_value in child_values
            )
    elif isinstance(data, list):
        for item in data:
            values.extend(_walk_json_values(item))
    return values


def _best_named_value(
    values: list[tuple[str, float]], include: tuple[str, ...]
) -> float | None:
    for name, value in values:
        lowered = name.lower()
        if all(token in lowered for token in include):
            return value
    return None


def _parse_ismc_temperature(output: str, include: tuple[str, ...]) -> float | None:
    data = _json_text(output)
    if data is not None:
        value = _best_named_value(_walk_json_values(data), include)
        if value is not None:
            return value

    for line in output.splitlines():
        lowered = line.lower()
        if all(token in lowered for token in include):
            value = _coerce_float(line)
            if value is not None:
                return value
    return None


async def _read_ismc_temperature(sensor_name: tuple[str, ...]) -> float | None:
    output = await _run_command("ismc", "temp", "-o", "json")
    if output:
        value = _parse_ismc_temperature(output, sensor_name)
        if value is not None:
            return value

    output = await _run_command("ismc", "temp")
    if output:
        return _parse_ismc_temperature(output, sensor_name)
    return None


async def _read_battery_percent_from_iokit() -> float | None:
    try:
        battery = read_battery()
    except Exception:
        return None
    if not battery:
        return None

    percentage = _coerce_float(battery.get("percentage"))
    return percentage


async def read_cpu_temperature() -> SensorSample | None:
    value = await _read_ismc_temperature(("cpu",))
    if value is None:
        return None
    return SensorSample(
        sensor_id="cpu_temperature",
        name="CPU Temperature",
        value=value,
        unit="celsius",
        description="CPU temperature reported by iSMC.",
    )


async def read_battery_temperature() -> SensorSample | None:
    value = await _read_ismc_temperature(("battery",))
    if value is None:
        value = await _read_ismc_temperature(("batt",))
    if value is None:
        return None
    return SensorSample(
        sensor_id="battery_temperature",
        name="Battery Temperature",
        value=value,
        unit="celsius",
        description="Battery temperature reported by iSMC.",
    )


async def read_battery_percent() -> SensorSample | None:
    value = await _read_battery_percent_from_iokit()
    description = "Battery state of charge reported by macOS IOKit power sources."
    return SensorSample(
        sensor_id="battery",
        name="Battery Charge",
        value=value,
        unit="percent",
        description=description,
    )


READERS = (
    read_battery_percent,
    read_battery_temperature,
    read_cpu_temperature,
    # read_ambient_light,
)

# https://github.com/dkorunic/iSMC
# install this beforehand