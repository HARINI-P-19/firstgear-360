# Three-machine setup and task allocation

| | Machine 1 | Machine 2 | Machine 3 |
|---|---|---|---|
| Hardware | Ryzen 7000 + RTX 4050, 16 GB | Core Ultra 5, 16 GB | Core i5 + RTX 2050, 16 GB |
| Role | AI + algorithms + simulation | Frontend + live ops UI | Backend + database + integration |
| Runs | Ollama/Gemma, Tesseract tests, CARLA bridge | `npm run dev` (port 3000) | PostgreSQL 5432, FastAPI 8000 |
| Branch | `feature/ai-engine` | `feature/frontend` | `feature/backend` |
| Owns | `ai-engine/`, `simulation/`, `backend/app/services/{documents,route_intel,failure_intel,skills,scheduler}.py` | `frontend/` | `backend/app/{api,models,core}`, `alembic/`, `scripts/`, other services |

Example LAN addresses (replace with yours: `ipconfig` / `ip a`): M1 `192.168.1.10`, M2 `192.168.1.20`, M3 `192.168.1.30`.
Nothing is hardcoded: hosts live in `backend/.env` and `frontend/.env.local`.

## Machine 3: backend + database
```bash
# PostgreSQL 16 (Windows installer from postgresql.org, or: sudo apt install postgresql)
psql -U postgres -c "CREATE USER firstgear WITH PASSWORD 'firstgear' CREATEDB;"
psql -U postgres -c "CREATE DATABASE firstgear OWNER firstgear;"
psql -U postgres -c "CREATE DATABASE firstgear_test OWNER firstgear;"
cd backend
python -m venv .venv && .venv\Scripts\activate          # Linux/mac: source .venv/bin/activate
pip install -r requirements-dev.txt
copy .env.example .env                                   # set OLLAMA_URL=http://192.168.1.10:11434, JWT_SECRET,
                                                         # TRUSTED_PROXIES=127.0.0.1/32,192.168.1.20/32 (Machine 2)
alembic upgrade head
python -m scripts.seed
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
pytest -q                                                # 59 tests, uses firstgear_test only
```
Allow inbound TCP 8000 from the LAN in the firewall. API docs: `http://192.168.1.30:8000/docs`.
Demo reset (before every judging round): `python -m scripts.reset_demo --yes`.

## Machine 2: frontend
```bash
cd frontend
npm install
copy .env.example .env.local        # API_PROXY_TARGET=http://192.168.1.30:8000  (browsers never call :8000 directly)
npm run dev                         # http://localhost:3000 (also reachable on the LAN)
npm run lint && npm run typecheck && npm test && npm run build
```

## Machine 1: AI + simulation
See `ai-engine/README.md` (Ollama install, LAN-only exposure, firewall rule, `check_ai.py`).
```bash
python simulation/gps_simulator.py --api http://192.168.1.30:8000/api/v1 --key <FLEET_INGEST_KEY>
python simulation/carla_bridge.py  --api http://192.168.1.30:8000/api/v1 --key <FLEET_INGEST_KEY>   # with CARLA running
```

## Working agreement
* The API contract (`docs/API_CONTRACT.md`, `docs/openapi.json`) is the interface between machines. Change an endpoint's
  shape only in a PR that updates the contract and tells the frontend owner.
* Rules live in `backend/app/services/booking.py` once; do not re-implement constraints in routers or the UI.
* Integrate into `dev` at least every 3 hours; `main` only receives reviewed PRs from `dev`.
