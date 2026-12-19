import httpx
from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.services import documents

router = APIRouter(prefix="/system", tags=["system"])


@router.get("/status")
def status(db: Session = Depends(get_db)):
    """Public health check: which optional services are up. The app keeps working when they are not."""
    s = get_settings()
    try:
        db.execute(text("select 1"))
        db_ok = True
    except Exception:
        db_ok = False
    osrm = None
    if s.osrm_url:
        try:
            osrm = httpx.get(f"{s.osrm_url}/nearest/v1/driving/{s.school_lng},{s.school_lat}", timeout=2).status_code == 200
        except Exception:
            osrm = False
    o = documents.ollama_status()
    return {"app": s.app_name, "environment": s.environment, "database": db_ok,
            "ai": {"ollama_reachable": o["reachable"], "model": o["model"], "model_installed": o["model_installed"],
                   "fallback": "regex extraction" if not o["model_installed"] else None},
            "ocr": documents.ocr_available(), "routing": {"osrm_configured": bool(s.osrm_url), "osrm_reachable": osrm},
            "map_tiles": "OpenStreetMap (frontend; set NEXT_PUBLIC_TILE_URL for a local tile server)"}
