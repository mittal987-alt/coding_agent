from datetime import UTC, datetime

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.core.config import settings

router = APIRouter()


@router.get("/")
@router.get("/health")
async def health():
    return {
        "status": "healthy",
        "timestamp": datetime.now(UTC).isoformat(),
        "version": settings.APP_VERSION,
    }


@router.get("/live")
@router.get("/health/live")
async def live():
    return {
        "alive": True,
        "status": "alive",
        "timestamp": datetime.now(UTC).isoformat(),
    }


@router.get("/ready")
@router.get("/health/ready")
@router.get("/startup")
@router.get("/health/startup")
async def ready():
    from app.database.session import engine

    if engine is None:
        return JSONResponse(
            status_code=503,
            content={
                "ready": False,
                "status": "not_configured",
                "detail": "DATABASE_URL is not configured.",
            },
        )

    try:
        with engine.connect() as connection:
            connection.exec_driver_sql("SELECT 1")
    except Exception:
        return JSONResponse(
            status_code=503,
            content={
                "ready": False,
                "status": "unavailable",
                "detail": "The database is unavailable.",
            },
        )

    return {"ready": True, "status": "ready"}