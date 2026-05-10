# armory backend assignment

tiny mac sensor api. battery is easy. temps need extra setup.

## setup

```bash
uv sync
uv run src/main.py
```

api lives at `http://127.0.0.1:8000`.

for temperature readings install `ismc` first. couldn't find any other way to read these sensors on silicon macs

`ismc` source: [https://github.com/dkorunic/iSMC](https://github.com/dkorunic/iSMC)

docker, if you want it:

```bash
docker compose up --build
```

small note: docker doesn't work really, linux containers not compatible with this code, idk why i added this in first place

## config


| name                                | default               | what it does       |
| ----------------------------------- | --------------------- | ------------------ |
| `tortoise`                          | `sqlite://db.sqlite3` | database url       |
| `poll_interval_seconds`             | `5`                   | sensor poll speed  |
| `alarm_evaluation_interval_seconds` | `10`                  | alarm check speed  |
| `log_retention_limit`               | `5000`                | max saved log rows |


## sensors

battery charge comes from iokit.

temperature comes from `ismc`, so install it before running the app

if one sensor reader is missing, the app logs it and keeps going. chill.

## data

sqlite is the default because setup should not be a whole side quest.

tables:


| table             | vibe               |
| ----------------- | ------------------ |
| `sensors`         | known sensors      |
| `sensor_readings` | timestamped values |
| `app_logs`        | structured logs    |
| `alarms`          | alarm rules        |
| `alarm_events`    | alarm history      |


## api

### health

`get /`

returns:

```json
{ "status": "ok" }
```

### sensors

`get /sensors`

lists sensors.

`get /sensors/{id}/readings`

params:


| name    | notes                           |
| ------- | ------------------------------- |
| `start` | iso 8601 or epoch seconds       |
| `end`   | iso 8601 or epoch seconds       |
| `limit` | default `500`, max `5000`       |
| `order` | `asc` or `desc`, default `desc` |


`get /sensors/{id}/stats`

params:


| name     | notes                 |
| -------- | --------------------- |
| `window` | minutes, default `60` |


returns `avg`, `min`, `max`, `stddev`, and `count`.

`get /sensors/{id}/readings/export`

exports csv.

### logs

`get /logs`

params:


| name    | notes                               |
| ------- | ----------------------------------- |
| `level` | `debug`, `info`, `warn`, or `error` |
| `since` | iso 8601 or epoch seconds           |
| `limit` | default `100`, max `1000`           |


logs are saved in the local db, so restarts do not wipe the history.

### alarms

`post /alarms`

```json
{
  "sensor_id": "battery",
  "function": "avg",
  "window_minutes": 10,
  "threshold": 80
}
```

functions: `avg`, `max`, `min`, `stddev`.

fires when:

```text
function(sensor_value, last window_minutes) > threshold
```

`get /alarms`

lists alarms and state: `ok`, `firing`, or `unknown`.

`delete /alarms/{id}`

deletes an alarm and its history.

`get /alarms/{id}/history`

params:


| name    | notes                     |
| ------- | ------------------------- |
| `since` | iso 8601 or epoch seconds |
| `limit` | default `100`, max `1000` |


alarms run in the background, save events, and log fire/clear changes. no notifications though

## errors

same shape every time:

```json
{
  "error": "invalid_parameter",
  "message": "start must be before end"
}
```

status codes: `400`, `404`, `500`.