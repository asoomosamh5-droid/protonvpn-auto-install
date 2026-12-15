from fastapi import APIRouter, Depends

from app.schemas.common import HealthResponse, ReadinessCheck, ReadinessResponse
from app.core.config import settings
from app.core.database import check_db_connection
from app.core.redis_client import check_redis_connection


router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health_check():
    return HealthResponse(
        status="ok",
        version=settings.version,
        environment=settings.environment,
    )


@router.get("/health/ready", response_model=ReadinessResponse)
async def readiness_check():
    db_healthy = await check_db_connection()
    redis_healthy = await check_redis_connection()

    checks = [
        ReadinessCheck(name="database", healthy=db_healthy, detail="PostgreSQL connection" if db_healthy else "Failed to connect"),
        ReadinessCheck(name="redis", healthy=redis_healthy, detail="Redis connection" if redis_healthy else "Failed to connect"),
    ]

    overall = all(c.healthy for c in checks)

    return ReadinessResponse(
        status="ready" if overall else "not_ready",
        checks=checks,
        version=settings.version,
    )
