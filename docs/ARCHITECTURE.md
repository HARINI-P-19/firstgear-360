# FirstGear 360 architecture

**Style:** modular monolith. One FastAPI backend, one Next.js frontend, one PostgreSQL database, optional local AI.
No microservices: fewer moving parts to break during a 24-hour build and a live demo.

```
 Machine 2 (browser / Next.js)          Machine 3 (FastAPI + PostgreSQL)              Machine 1 (AI + simulation)
 ┌──────────────────────────┐  HTTPS/JSON ┌──────────────────────────────────┐ HTTP  ┌──────────────────────────┐
 │ Next.js 15 + TS + Tailwind│──────────▶ │ /api/v1  (17 routers, 89 ops)    │─────▶│ Ollama + Gemma 3 (GPU)   │
 │ Leaflet + OSM tiles       │            │ auth (JWT, 4 roles)              │       └──────────────────────────┘
 │ Recharts                  │            │ services: booking rules,         │ POST /fleet/location (X-Device-Key)
 └──────────────────────────┘            │  CP-SAT scheduler, reallocation, │◀───── CARLA bridge / GPS simulator
                                          │  vehicle health, skills, routes,  │
                                          │  failure intel, billing, docs AI  │
                                          │ SQLAlchemy 2 + Alembic            │
                                          │ PostgreSQL 16 (btree_gist)        │
                                          └──────────────────────────────────┘
```

## Layers (backend/app)
| Layer | Where | Notes |
|---|---|---|
| Presentation | `frontend/src/app/(app)/*` | One page per module, role-filtered navigation, loading / empty / error states everywhere |
| API | `app/api/v1/*.py` | Versioned REST, Pydantic request/response validation, consistent error bodies |
| Auth | `app/core/security.py`, `app/core/deps.py` | bcrypt passwords, HS256 JWT, `require_roles(...)` dependency, row-level checks (`ensure_student_access`) |
| Business logic | `app/services/booking.py` | Every hard constraint lives here once and is reused by manual booking, optimiser and reallocation |
| Optimisation | `app/services/scheduler.py`, `route_intel.py` | Google OR-Tools CP-SAT |
| AI services | `app/services/documents.py` | Tesseract + OpenCV + Ollama/Gemma with grounding and fallback |
| Data | `app/models/*.py`, `alembic/` | 30 tables, FK/unique/check/exclusion constraints |
| Adapters | `app/api/v1/fleet.py`, `simulation/` | One location interface for GPS, CARLA and demo simulation |

Dependency injection: database sessions and the current user are FastAPI dependencies (`Depends(get_db)`,
`Depends(require_roles(...))`), so routers never create sessions or parse tokens themselves and tests swap the database by env var.

## Degradation (offline-first)
| Component down | Effect |
|---|---|
| Ollama / Gemma | Regex fallback extraction, UI shows "Gemma offline (fallback)". Everything else works. |
| Tesseract | Upload still stored; staff enter values manually. |
| Internet | Map tiles need a local tile server (`NEXT_PUBLIC_TILE_URL`); markers, routes and all data still work. OSRM optional. |
| CARLA | Use `simulation/gps_simulator.py` or the Fleet page simulation button. |

## Technology choices (and why)
* **PostgreSQL without PostGIS**: coordinates are plain lat/lng columns with Haversine in Python. Volumes are tiny
  (18 vehicles, ~12-100 segments), PostGIS adds install friction on Windows team laptops. Upgrade path: add a
  `geography(Point)` column + GiST index if the segment dataset grows.
* **btree_gist exclusion constraints** guarantee no instructor/vehicle/student double booking even under concurrent requests.
* **CP-SAT** handles hard constraints natively (they are constraints, not penalties).
* **Rule-based scoring** for health, skills, routes and failure analysis: explainable, and there is no historical data to
  train a model honestly. We do not call these ML.
* **Gemma via Ollama**: runs on the RTX 4050 offline; used only where language understanding is genuinely needed (messy OCR text -> fields).
