# FirstGear 360

**Intelligent Driving School Management & Adaptive Driving Intelligence Platform**
*Beyond Driving Lessons. Intelligent Mobility. Personalized Learning.*

One offline-first operating system for a driving school (120 learners/month, 12 dual-control cars, 6 scooters,
10 instructors, 06:00-20:00): from enquiry to licence, with seven intelligence modules built in.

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
**Docker:** `docker compose up -d --build && docker compose exec backend python -m scripts.seed` → http://localhost:3000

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
cd frontend && npm install && cp .env.example .env.local          # set NEXT_PUBLIC_API_URL
npm run dev
```
Demo logins (password `FirstGear@360`): `admin@firstgear.demo`, `office@firstgear.demo`, `instructor1@firstgear.demo`, `student1@firstgear.demo`.
Reset before each demo: `cd backend && python -m scripts.reset_demo --yes`.

## Tests
```bash
cd backend && pytest -q                       # 35 tests on a separate firstgear_test database
cd frontend && npm run typecheck && npm test && npm run build
```

## Documentation
| Doc | |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | layers, degradation, technology choices |
| [docs/DATABASE.md](docs/DATABASE.md) | 30 tables, constraints, demo-data flags |
| [docs/API_CONTRACT.md](docs/API_CONTRACT.md) | all 89 endpoints (+ `openapi.json`) |
| [docs/ALGORITHMS.md](docs/ALGORITHMS.md) | every formula, with worked examples, for judges |
| [docs/TASK_ALLOCATION.md](docs/TASK_ALLOCATION.md) | 3-machine LAN setup, exact commands, ownership |
| [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) | 14-step flagship scenario |
| [docs/EXECUTION_PLAN.md](docs/EXECUTION_PLAN.md) | status and known limitations |
| [docs/ENVIRONMENT_REPORT.md](docs/ENVIRONMENT_REPORT.md) | what was verified, what to run on each machine |
| [ai-engine/README.md](ai-engine/README.md) | Ollama + Gemma on the RTX 4050, LAN-only exposure |
| [simulation/README.md](simulation/README.md) | GPS simulator and CARLA bridge |
| [CONTRIBUTING.md](CONTRIBUTING.md) | branches, commits, PRs for the three developers |

## Repository layout
```
backend/      FastAPI app (app/api, app/services, app/models), Alembic, scripts (seed, reset), tests
frontend/     Next.js 15 + TypeScript + Tailwind, role-based pages, Leaflet maps, Recharts
ai-engine/    Machine 1 setup, check_ai.py, sample (fake) document generator
simulation/   gps_simulator.py, carla_bridge.py
database/     notes on database setup (schema lives in backend/alembic)
docs/         architecture, API contract, algorithms, plans
```
