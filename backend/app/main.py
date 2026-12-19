import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1 import (accessibility, analytics, auth, courses, documents, enquiries, fleet, instructors, lessons, notifications,
                        payments, routes, scheduling, skills, students, system, vehicles)
from app.core.config import get_settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
settings = get_settings()

app = FastAPI(title="FirstGear 360 API", version="1.0.0",
              description="Intelligent Driving School Management & Adaptive Driving Intelligence Platform. "
                          "Login via POST /api/v1/auth/login, then click Authorize and paste the token.")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    # Friendly field errors without echoing submitted values (may contain personal data)
    errors = [{"field": ".".join(str(p) for p in e["loc"][1:]), "message": e["msg"].removeprefix("Value error, ")} for e in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": "Validation failed", "errors": errors})


for r in (auth, courses, students, enquiries, instructors, vehicles, fleet, lessons, scheduling, skills, accessibility, routes,
          documents, payments, analytics, notifications, system):
    app.include_router(r.router, prefix="/api/v1")


@app.get("/")
def root():
    return {"name": "FirstGear 360 API", "docs": "/docs", "status": "/api/v1/system/status"}
