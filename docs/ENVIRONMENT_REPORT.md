# Environment report (from the build session)

## A. Where this package was built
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
