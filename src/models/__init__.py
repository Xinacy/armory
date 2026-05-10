from tortoise import fields, models


class TimestampedModel(models.Model):
    created_at = fields.DatetimeField(auto_now_add=True)
    updated_at = fields.DatetimeField(auto_now=True)

    class Meta:
        abstract = True


class Sensor(TimestampedModel):
    id = fields.CharField(pk=True, max_length=64)
    name = fields.CharField(max_length=128)
    unit = fields.CharField(max_length=32)
    description = fields.TextField(null=True)
    is_active = fields.BooleanField(default=True)

    readings: fields.ReverseRelation["SensorReading"]

    class Meta:
        table = "sensors"


class SensorReading(models.Model):
    id = fields.IntField(pk=True)
    sensor: fields.ForeignKeyRelation[Sensor] = fields.ForeignKeyField(
        "models.Sensor",
        related_name="readings",
        on_delete=fields.CASCADE,
    )
    timestamp = fields.DatetimeField(index=True)
    value = fields.FloatField()
    unit = fields.CharField(max_length=32)

    class Meta:
        table = "sensor_readings"
        ordering = ["-timestamp"]
        indexes = (("sensor_id", "timestamp"),)


class AppLog(models.Model):
    id = fields.IntField(pk=True)
    timestamp = fields.DatetimeField(index=True)
    level = fields.CharField(max_length=16, index=True)
    component = fields.CharField(max_length=64)
    message = fields.CharField(max_length=255)
    fields = fields.JSONField(default=dict)

    class Meta:
        table = "app_logs"
        ordering = ["-timestamp"]


class Alarm(TimestampedModel):
    id = fields.IntField(pk=True)
    sensor: fields.ForeignKeyRelation[Sensor] = fields.ForeignKeyField(
        "models.Sensor",
        related_name="alarms",
        on_delete=fields.CASCADE,
    )
    function = fields.CharField(max_length=16)
    window_minutes = fields.IntField()
    threshold = fields.FloatField()
    state = fields.CharField(max_length=16, default="unknown")
    last_evaluated_at = fields.DatetimeField(null=True)
    last_value = fields.FloatField(null=True)
    last_fired_at = fields.DatetimeField(null=True)

    events: fields.ReverseRelation["AlarmEvent"]

    class Meta:
        table = "alarms"
        indexes = (("sensor_id", "state"),)


class AlarmEvent(models.Model):
    id = fields.IntField(pk=True)
    alarm: fields.ForeignKeyRelation[Alarm] = fields.ForeignKeyField(
        "models.Alarm",
        related_name="events",
        on_delete=fields.CASCADE,
    )
    timestamp = fields.DatetimeField(index=True)
    state = fields.CharField(max_length=16)
    aggregate_value = fields.FloatField(null=True)
    threshold = fields.FloatField()
    message = fields.CharField(max_length=255)

    class Meta:
        table = "alarm_events"
        ordering = ["-timestamp"]
        indexes = (("alarm_id", "timestamp"),)
