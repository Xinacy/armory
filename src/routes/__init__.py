from fastapi import APIRouter

from routes.alarms.router import router as alarms_router
from routes.logs.router import router as logs_router
from routes.sensors.router import router as sensors_router

router = APIRouter()
router.include_router(sensors_router)
router.include_router(logs_router)
router.include_router(alarms_router)
