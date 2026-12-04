from fastapi import FastAPI, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from app.core.redis_client import get_redis_client
from app.db import async_session_factory
from app.routers.ai import router as ai_router
from app.routers.arbitrage import router as arbitrage_router
from app.routers.attributions import router as attributions_router
from app.routers.auth import router as auth_router
from app.routers.calendar import router as calendar_router
from app.routers.dashboards import router as dashboards_router
from app.routers.interop import router as interop_router
from app.routers.inventory import router as inventory_router
from app.routers.maintenance import router as maintenance_router
from app.routers.notifications import router as notifications_router
from app.routers.priority_rules import router as priority_rules_router
from app.routers.reports import router as reports_router
from app.routers.reservations import router as reservations_router
from app.routers.rooms import router as rooms_router
from app.services.uploads import get_uploads_dir

app = FastAPI(
    title="UBMA R13 Patrimoine & Occupation des Salles API",
    version="0.1.0",
    openapi_url="/api/v1/openapi.json",
    docs_url="/api/v1/docs",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:3000",
        "http://localhost:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount(
    "/uploads",
    StaticFiles(directory=str(get_uploads_dir())),
    name="uploads",
)

app.include_router(auth_router)
app.include_router(rooms_router)
app.include_router(reservations_router)
app.include_router(priority_rules_router)
app.include_router(notifications_router)
app.include_router(calendar_router)
app.include_router(interop_router)
app.include_router(maintenance_router)
app.include_router(ai_router)
app.include_router(arbitrage_router)
app.include_router(reports_router)
app.include_router(attributions_router)
app.include_router(inventory_router)
app.include_router(dashboards_router)


@app.get("/api/v1/health")
async def health_check() -> JSONResponse:
    postgres_ok = False
    btree_gist_ok = False
    pgcrypto_ok = False
    redis_ok = False

    try:
        async with async_session_factory() as session:
            await session.execute(text("SELECT 1"))
            ext_rows = await session.execute(
                text(
                    "SELECT extname FROM pg_extension WHERE extname IN ('btree_gist', 'pgcrypto')"
                )
            )
            names = {row[0] for row in ext_rows.fetchall()}
            postgres_ok = True
            btree_gist_ok = "btree_gist" in names
            pgcrypto_ok = "pgcrypto" in names
    except Exception:
        postgres_ok = False

    try:
        redis_client = get_redis_client()
        redis_ok = bool(await redis_client.ping())
    except Exception:
        redis_ok = False

    healthy = postgres_ok and btree_gist_ok and pgcrypto_ok and redis_ok
    return JSONResponse(
        status_code=(
            status.HTTP_200_OK
            if healthy
            else status.HTTP_503_SERVICE_UNAVAILABLE
        ),
        content={
            "status": "ok" if healthy else "degraded",
            "postgres": postgres_ok,
            "redis": redis_ok,
            "extensions": {
                "btree_gist": btree_gist_ok,
                "pgcrypto": pgcrypto_ok,
            },
        },
    )
