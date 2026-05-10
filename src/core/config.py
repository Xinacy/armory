from decouple import config


DATABASE_URL = config("TORTOISE", default="sqlite://db.sqlite3")
POLL_INTERVAL_SECONDS = config("POLL_INTERVAL_SECONDS", default=5, cast=float)
LOG_RETENTION_LIMIT = config("LOG_RETENTION_LIMIT", default=5000, cast=int)
ALARM_EVALUATION_INTERVAL_SECONDS = config(
    "ALARM_EVALUATION_INTERVAL_SECONDS", default=10, cast=float
)
