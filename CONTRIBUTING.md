# Contributing (three developers, three machines)

## Branches
```
main                 demo-ready only. Never commit directly.
dev                  integration branch. Must always run.
feature/ai-engine    Machine 1: ai-engine/, simulation/, AI + algorithm services
feature/frontend     Machine 2: frontend/
feature/backend      Machine 3: backend api/models/core, migrations, scripts
```
Short-lived topic branches off your feature branch are fine (`feature/frontend-fleet-map`).

## First-time setup (one person)
```bash
unzip firstgear-360.zip && cd firstgear-360
git remote add origin https://github.com/<you>/firstgear-360.git
git push -u origin main dev feature/ai-engine feature/frontend feature/backend
```
In GitHub → Settings → Branches, protect `main` (require a PR + 1 approval) and add the other two as collaborators.

## Everyone
```bash
git clone https://github.com/<owner>/firstgear-360.git && cd firstgear-360
git config user.name "Your Name" && git config user.email "you@example.com"   # your own GitHub account
git switch feature/<yours>
```

## Daily loop
```bash
git pull --rebase origin dev          # stay close to dev
# work, then run your checks:
cd backend && pytest -q               # backend changes
cd frontend && npm run typecheck && npm test   # frontend changes
git add -p && git commit -m "scheduler: prefer same instructor when reallocating"
git push origin feature/<yours>
```
Open a PR into `dev`; the other two review. Merge `dev` → `main` together before each judging round.

## Commit messages
`<area>: <what changed in imperative mood>` e.g. `fleet: flag locations older than 120 s as stale`.
Areas: `api`, `db`, `scheduler`, `routes`, `docs-ai`, `fleet`, `ui`, `tests`, `docs`.

## Rules
1. The API contract (`docs/API_CONTRACT.md`) is the boundary. Changing a request/response shape = update the contract
   in the same PR and ping the frontend owner.
2. Schema changes only through Alembic migrations (`alembic revision --autogenerate`), reviewed by Machine 3.
3. Hard constraints live only in `backend/app/services/booking.py`.
4. No secrets in git: `.env` files are ignored; use `.env.example` for new settings.
5. Never use the real database in tests; `pytest` refuses non-test database URLs.
6. Label anything simulated or synthetic (`is_demo`, `DEMO_SIM`, `SYNTHETIC_DEMO`).
7. No UI element without a working API call behind it.
