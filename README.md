# FIRSTGEAR 360

**Intelligent Driving School Management & Adaptive Driving Intelligence Platform**
*Beyond Driving Lessons. Intelligent Mobility. Personalized Learning.*

One offline-first operating system for a driving school (120 learners/month, 12 dual-control cars, 6 scooters,
10 instructors, 06:00-20:00): from enquiry to licence, with seven intelligence modules built in.

Three dashboards, one backend and one database:

| Dashboard | Who | Highlights |
|---|---|---|
| **Client** `/client` | learners | course and balance, progress and instructor feedback, schedule with countdown, live tracking from 30 min before a lesson, sick leave and replacement-slot offers, accessibility support, documents and licence status |
| **Instructor** `/instructor` | instructors | today's lessons, assigned and taught learners only, close lesson (attendance, feedback, skill scores), vehicle allocation and pre-drive inspection, leave requests and substitutions, performance |
| **Management** `/management` | owner (ADMIN) and office (STAFF) | operations overview with alerts, students and enquiries, instructors, fleet and live map, smart scheduling, leave and substitution, courses, driving intelligence, accessibility, documents and licences, finance, maintenance, reports, settings |

Version 2.0 changes, defaults chosen and what was not verified: [CHANGELOG.md](CHANGELOG.md).

| Module | What it does | Technique |
|---|---|---|
| 01 Live fleet intelligence | Map of every vehicle, status, lesson, stale-signal detection | One ingestion API for GPS / CARLA / demo sim, Leaflet + OSM |
| 02 Intelligent slot allocation | Allocates lessons under all hard constraints, handles breakdowns | Google OR-Tools CP-SAT |
| 03 Gemma smart form filling | Reads ID documents into forms for human verification | Tesseract + OpenCV + Gemma (Ollama) + grounding |
| 04 Vehicle condition intelligence | Explainable health score, compliance alerts, booking blocks | Rule-based bounded penalties |
| 05 Test failure intelligence | Separates RTO result, instructor view, generated plan | Weighted gap analysis |
| 06 Special care & accessibility | Consent-based profiles, verified adaptations, matching | Hard constraints in the scheduler |
| 07 Adaptive route intelligence | Practice routes targeting each learner's weaknesses | Gap × exposure × weight scoring + CP-SAT selection |

Plus the full management layer: enquiries, registration, courses, instructors, vehicles, booking, attendance,
countdown, cancellation policy, documents, licence tracking, RTO tests, payments (partial), extra-lesson billing,
GST invoices, instructor pay, maintenance expenses, fines tracing, analytics, notifications, audit log.

## Quick start (single machine)
**Docker:** `cp .env.example .env` and set `JWT_SECRET`, `FLEET_INGEST_KEY`, `POSTGRES_PASSWORD`; then
`docker compose up -d --build && docker compose exec backend python -m scripts.seed` → http://localhost:3000

**Without Docker** (PostgreSQL 16, Python 3.12+, Node 20+):
```bash
# database (once)
psql -U postgres -c "CREATE USER firstgear WITH PASSWORD 'firstgear' CREATEDB;"
psql -U postgres -c "CREATE DATABASE firstgear OWNER firstgear;"
psql -U postgres -c "CREATE DATABASE firstgear_test OWNER firstgear;"
# backend
cd backend && python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt && cp .env.example .env       # edit .env
alembic upgrade head && python -m scripts.seed
uvicorn app.main:app --host 0.0.0.0 --port 8000
# frontend (new terminal)
cd frontend && npm install && cp .env.example .env.local          # API_PROXY_TARGET=http://localhost:8000
npm run dev
```
The browser only talks to the frontend (port 3000). Next.js proxies `/api/v1/*` to FastAPI, so the httpOnly session
cookie is first-party. When the frontend runs on another machine, set `API_PROXY_TARGET` to the backend's LAN address
and add the frontend's address to the backend's `TRUSTED_PROXIES`.

Demo logins (password `FirstGear@360`): `admin@firstgear.demo` (owner), `office@firstgear.demo` (staff),
`instructor1@firstgear.demo` (Ravi), `instructor2@firstgear.demo` (Fathima), `student1@firstgear.demo` (Asha, taught by
Ravi), `student2@firstgear.demo` (Bala, taught by Fathima). Hide the demo buttons with `NEXT_PUBLIC_DEMO_LOGINS=false`.
Reset before each demo: `cd backend && python -m scripts.reset_demo --yes`.

## Tests
```bash
cd backend && pytest -q                       # 59 tests on a separate firstgear_test database
cd backend && alembic check                   # models and migrations agree
cd frontend && npm run lint && npm run typecheck && npm test && npm run build
```

## Documentation
| Doc | |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | layers, degradation, technology choices |
| [CHANGELOG.md](CHANGELOG.md) | 2.0: dashboards, security fixes, new modules, defaults, untested parts |
| [docs/DATABASE.md](docs/DATABASE.md) | 47 tables, constraints, demo-data flags |
| [docs/API_CONTRACT.md](docs/API_CONTRACT.md) | all 167 operations, authentication, who sees what (+ `openapi.json`) |
| [docs/ALGORITHMS.md](docs/ALGORITHMS.md) | every formula, with worked examples, for judges |
| [docs/TASK_ALLOCATION.md](docs/TASK_ALLOCATION.md) | 3-machine LAN setup, exact commands, ownership |
| [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) | flagship scenario across the three dashboards |
| [docs/EXECUTION_PLAN.md](docs/EXECUTION_PLAN.md) | status and known limitations |
| [docs/ENVIRONMENT_REPORT.md](docs/ENVIRONMENT_REPORT.md) | what was verified, what to run on each machine |
| [ai-engine/README.md](ai-engine/README.md) | Ollama + Gemma on the RTX 4050, LAN-only exposure |
| [simulation/README.md](simulation/README.md) | GPS simulator and CARLA bridge |
| [CONTRIBUTING.md](CONTRIBUTING.md) | branches, commits, PRs for the three developers |

## Repository layout
```
backend/      FastAPI app (app/api, app/services, app/models), Alembic, scripts (seed, reset), tests
frontend/     Next.js 15 + TypeScript + Tailwind: src/app/{client,instructor,management}, shared components, Leaflet, Recharts
ai-engine/    Machine 1 setup, check_ai.py, sample (fake) document generator
simulation/   gps_simulator.py, carla_bridge.py
database/     notes on database setup (schema lives in backend/alembic)
docs/         architecture, API contract, algorithms, plans
```
