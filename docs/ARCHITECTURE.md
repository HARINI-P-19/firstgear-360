# FirstGear 360 architecture

**Style:** modular monolith. One FastAPI backend, one Next.js frontend, one PostgreSQL database, optional local AI.
No microservices: fewer moving parts to break during a 24-hour build and a live demo.

```
 Browser (any LAN device)      Machine 2 (Next.js server)             Machine 3 (FastAPI + PostgreSQL)              Machine 1 (AI + simulation)
 ┌────────────────────┐  HTTP  ┌──────────────────────────┐  /api/v1  ┌──────────────────────────────────┐ HTTP  ┌──────────────────────────┐
 │ /client            │──────▶ │ Next.js 15 + TS + Tailwind│─────────▶│ /api/v1 (25 routers, 167 ops)    │─────▶│ Ollama + Gemma 3 (GPU)   │
 │ /instructor        │ cookie │ three route groups        │  proxy   │ auth: httpOnly cookie or Bearer, │       └──────────────────────────┘
 │ /management        │        │ Leaflet + OSM, Recharts   │          │  CSRF header, token_version      │ POST /fleet/location (X-Device-Key)
 └────────────────────┘        └──────────────────────────┘          │ services: booking rules, leave & │◀───── CARLA bridge / GPS simulator
                                                                      │  recovery, CP-SAT scheduler +    │
                                                                      │  substitution, vehicle health,   │
                                                                      │  inspections, skills, routes,    │
                                                                      │  billing, licences, docs AI      │
                                                                      │ runtime business rules           │
                                                                      │ SQLAlchemy 2 + Alembic           │
                                                                      │ PostgreSQL 16 (btree_gist)       │
                                                                      └──────────────────────────────────┘
```

The browser never calls FastAPI directly: Next.js rewrites `/api/v1/*` to `API_PROXY_TARGET`. That keeps the session
cookie first-party on any LAN address and removes CORS from the browser path. Devices (GPS, CARLA bridge) still post to
the backend directly with their device key.

## Layers (backend/app)
| Layer | Where | Notes |
|---|---|---|
| Presentation | `frontend/src/app/{client,instructor,management}/*` | Three dashboards sharing `components/layout/DashboardLayout.tsx`, `components/ui*`, `components/shared.tsx`; `AuthGate` sends each role to its own dashboard; loading / empty / error states everywhere. Pages that predate 2.0 live in `src/views/` and are embedded as tabs |
| API | `app/api/v1/*.py` | Versioned REST, Pydantic request/response validation, consistent error bodies |
| Auth | `app/core/security.py`, `app/core/deps.py`, `app/api/v1/auth.py` | bcrypt passwords, HS256 JWT in an httpOnly cookie (Bearer for scripts), CSRF header on cookie writes, `token_version` revocation, DB-backed login throttling, `require_roles(...)`, row-level checks (`ensure_student_access`, `taught_students_stmt`) |
| Business rules | `app/core/rules.py` | Defaults from env; the owner overrides them at runtime (`app_settings`, 5 s cache, audited) |
| Business logic | `app/services/booking.py`, `leave.py`, `licences.py`, `analytics_svc.py` | Every hard constraint (including approved instructor leave and failed inspections) lives in `booking.py` once and is reused by manual booking, optimiser, reallocation, substitution and queue booking. `leave.py` owns the recovery queue and first-accept-wins offers (row locks + savepoints) |
| Optimisation | `app/services/scheduler.py`, `route_intel.py` | Google OR-Tools CP-SAT |
| AI services | `app/services/documents.py` | Tesseract + OpenCV + Ollama/Gemma with grounding and fallback |
| Data | `app/models/*.py`, `alembic/` | 47 tables, FK/unique/check/exclusion constraints |
| Messaging | `app/services/messaging.py` | In-app notifications always; optional SMS adapter (untested against a real provider) |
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
| SMS gateway | Not configured by default; slot offers and leave decisions arrive as in-app notifications. |
| Google Maps | Only used when a key is set; otherwise Leaflet + OSM (or a local tile server). |

## Technology choices (and why)
* **PostgreSQL without PostGIS**: coordinates are plain lat/lng columns with Haversine in Python. Volumes are tiny
  (18 vehicles, ~12-100 segments), PostGIS adds install friction on Windows team laptops. Upgrade path: add a
  `geography(Point)` column + GiST index if the segment dataset grows.
* **btree_gist exclusion constraints** guarantee no instructor/vehicle/student double booking even under concurrent requests.
* **CP-SAT** handles hard constraints natively (they are constraints, not penalties).
* **Rule-based scoring** for health, skills, routes and failure analysis: explainable, and there is no historical data to
  train a model honestly. We do not call these ML.
* **Gemma via Ollama**: runs on the RTX 4050 offline; used only where language understanding is genuinely needed (messy OCR text -> fields).
