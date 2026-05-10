import asyncio
import platform
from contextlib import asynccontextmanager

import aiohttp
import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from tortoise import BaseDBAsyncClient, Tortoise
from tortoise.context import TortoiseContext

from core.config import DATABASE_URL
from core.errors import register_error_handlers
from core.logging import log_event
from routes import router
from services.alarms import run_alarm_evaluator
from services.poller import run_sensor_poller


class TFastAPI(FastAPI):
    def __init__(self, *args, **kwargs):
        super().__init__(lifespan=lifespan, *args, **kwargs)
        self.add_middleware(
            CORSMiddleware,
            allow_origins=["*"],
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )
        self.session: aiohttp.ClientSession | None = None
        self.db: BaseDBAsyncClient | None = None
        self.poller_stop: asyncio.Event | None = None
        self.poller_task: asyncio.Task[None] | None = None
        self.alarm_stop: asyncio.Event | None = None
        self.alarm_task: asyncio.Task[None] | None = None
        self.tortoise_context: TortoiseContext | None = None
        self.include_router(router)


@asynccontextmanager
async def lifespan(api: TFastAPI):
    api.tortoise_context = await Tortoise.init(
        db_url=DATABASE_URL,
        modules={"models": ["models"]},
        _enable_global_fallback=True,
    )
    api.tortoise_context.__enter__()
    await api.tortoise_context.generate_schemas(safe=True)
    api.db = api.tortoise_context.default_connection
    api.session = aiohttp.ClientSession()
    api.poller_stop = asyncio.Event()
    api.poller_task = asyncio.create_task(
        run_sensor_poller(api.poller_stop),
        name="sensor-poller",
    )
    api.alarm_stop = asyncio.Event()
    api.alarm_task = asyncio.create_task(
        run_alarm_evaluator(api.alarm_stop),
        name="alarm-evaluator",
    )
    await log_event("info", "api", "application started")
    try:
        yield
    finally:
        if api.alarm_stop is not None:
            api.alarm_stop.set()
        if api.alarm_task is not None:
            await api.alarm_task
        if api.poller_stop is not None:
            api.poller_stop.set()
        if api.poller_task is not None:
            await api.poller_task
        await log_event("info", "api", "application stopped")
        if api.tortoise_context is not None:
            await api.tortoise_context.close_connections()
            api.tortoise_context.__exit__(None, None, None)
        await api.session.close()


app = TFastAPI()
register_error_handlers(app)


@app.get("/")
async def index():
    return {"status": "ok"}


if __name__ == "__main__":
    uvicorn.run("main:app", use_colors=True, reload=platform.system() == "Darwin")
