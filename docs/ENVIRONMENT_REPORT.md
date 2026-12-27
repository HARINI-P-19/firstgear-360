# Environment report (from the build session)

## A0. Version 2.0 verification (this build)
Backend 59/59 tests; `alembic upgrade head` from empty and `alembic check` (no drift); seed and reset; frontend
`eslint`, `tsc`, 6/6 unit tests, `next build` (39 routes); FastAPI + `next start` together: cookie login and CSRF guard
through the proxy, per-role access matrix (admin, staff, instructor, learner), all 41 dashboard URLs opened in headless
Chrome with no page errors, expense entry and a business-rule change round-tripped through the UI.
`docker compose config` validated; images were **not** built (no Docker daemon in the build container).

## A. Where this package was built (1.0)
A cloud Linux container (Ubuntu 24.04, Python 3.12/3.13, Node 22, PostgreSQL 16.15, Docker CLI, Tesseract 5.3.4 installed for testing).
It is **not** one of the team machines, so GPU, Ollama and CARLA could not be checked here.

Verified here: backend tests (35/35), frontend unit tests (5/5), `next build`, Alembic migration, seed + reset,
end-to-end API flow (optimise 15 learners, breakdown reallocation, routes for Student A vs B, test analysis,
accessibility matching, payments, GST invoice), headless-Chrome screenshots, real Tesseract OCR on the demo card
with the regex fallback. **Not verified here:** real Gemma inference (no GPU/model download), CARLA, OSM tiles (blocked host).

## B. Run these on each machine and paste the output below
```bash
python --version; node --version; npm --version; git --version; docker --version
psql --version                      # Machine 3
nvidia-smi                          # Machines 1 and 3
ollama --version; ollama list       # Machine 1
tesseract --version                 # Machine 1 / 3
python ai-engine/check_ai.py        # Machine 1: GPU, OCR, Ollama, model, timed extraction, VRAM
```

| Machine | Python | Node | PostgreSQL | GPU / VRAM | Ollama / model | Gemma latency | Notes |
|---|---|---|---|---|---|---|---|
| 1 | | | n/a | RTX 4050 / 6 GB | | | |
| 2 | | | n/a | n/a | n/a | n/a | |
| 3 | | | | RTX 2050 / 4 GB | n/a | n/a | |
