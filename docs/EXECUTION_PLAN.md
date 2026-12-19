# 24-hour execution plan and status

Status as delivered in this package. "Done" means implemented and exercised by tests or a live API/UI run.

| Phase | Item | Status |
|---|---|---|
| 1 Foundation | Repo structure, env config, PostgreSQL schema (30 tables) + Alembic, JWT auth with 4 roles, app shell | Done |
| 2 Management | Enquiries + conversion, registration, courses, instructors, vehicles, lessons, countdown, cancellation policy, payments (partial), extra-lesson billing, GST invoices, licence tracker, instructor payroll, fines tracing, notifications, audit log | Done |
| 3 Intelligence | CP-SAT scheduler + available slots + reallocation proposals; vehicle health scoring; skill history + progression; failure analysis; accessibility matching; adaptive routes; OCR + Gemma extraction with grounding and fallback | Done (Gemma path verified with mocks here; run `ai-engine/check_ai.py` on Machine 1) |
| 4 Integration | Frontend wired to every endpoint; Leaflet fleet + route maps; simulation mode; CARLA bridge script | Done (CARLA bridge untested here: needs a CARLA server) |
| 5 Demonstration | Seed + reset script, demo script, docs | Done; rehearse on the real LAN |

## Suggested split of the remaining hackathon hours
1. **Hour 0-1 (all):** unzip, push to GitHub, create branches, each machine runs its part (see TASK_ALLOCATION.md).
2. **Machine 1:** install Ollama + Gemma, run `check_ai.py`, record VRAM/time in ENVIRONMENT_REPORT.md; ground-verify
   2-3 real practice segments near your venue and add them via `POST /routes/segments` (replace demo geometry).
3. **Machine 2:** polish, run through every page on a phone-width screen, add a local tile server if the venue is offline.
4. **Machine 3:** set real `.env` secrets, rehearse `reset_demo`, add any judge-requested report.
5. **Everyone:** make your own commits on your branch (individual contributions are judged), open PRs into `dev`.

## Known limitations (say them before judges find them)
* Route segment geometry is DEMO data near a Chennai depot. Real use needs instructor ground verification.
* Straight-line × 1.3 distance unless an OSRM server is configured.
* CP-SAT may return FEASIBLE rather than proven OPTIMAL within its 5 s limit.
* Map tiles need internet or a local tile server; all other features work offline.
* Notifications are in-app only (no SMS/WhatsApp gateway: that would need an internet service).
