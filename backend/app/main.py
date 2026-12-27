import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1 import (accessibility, admin, analytics, auth, client, courses, documents, enquiries, finance, fleet, instructor_portal,
                        instructors, leave, lessons, licences, maintenance, notifications, payments, reports, routes, scheduling, skills,
                        students, substitution, system, vehicles)
from app.core.config import check_production_safety, get_settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
settings = get_settings()
check_production_safety(settings)
log = logging.getLogger("firstgear")


@asynccontextmanager
async def lifespan(_: FastAPI):
    """On start: store today's vehicle health (expiry dates move on overnight). Skipped if the schema is not migrated yet."""
    if settings.environment != "test":
        from app.core.database import SessionLocal
        from app.services import vehicle_health
        db = SessionLocal()
        try:
            n = vehicle_health.refresh_all(db)
            db.commit()
            log.info("Vehicle health refreshed on start: %s status change(s)", n)
        except Exception as e:  # never block startup on this
            db.rollback()
            log.warning("Vehicle health refresh skipped: %s", type(e).__name__)
        finally:
            db.close()
    yield


app = FastAPI(title="FIRSTGEAR 360 API", version="2.0.0", lifespan=lifespan,
              description="Intelligent Driving School Management & Adaptive Driving Intelligence Platform. "
                          "Login via POST /api/v1/auth/login, then click Authorize and paste the token.")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    # Friendly field errors without echoing submitted values (may contain personal data)
    errors = [{"field": ".".join(str(p) for p in e["loc"][1:]), "message": e["msg"].removeprefix("Value error, ")} for e in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": "Validation failed", "errors": errors})


for r in (auth, client, instructor_portal, courses, students, enquiries, instructors, licences, vehicles, maintenance, fleet, lessons,
          scheduling, leave, substitution, skills, accessibility, routes, documents, payments, finance, analytics, reports, notifications,
          admin, system):
    app.include_router(r.router, prefix="/api/v1")


@app.get("/")
def root():
    return {"name": "FIRSTGEAR 360 API", "docs": "/docs", "status": "/api/v1/system/status"}
