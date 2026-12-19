# Database

The schema is owned by Alembic: `backend/alembic/versions/`. Models: `backend/app/models/`.
Design notes: `docs/DATABASE.md`. Setup commands: `docs/TASK_ALLOCATION.md` (Machine 3).

Backup / restore during the hackathon:
```bash
pg_dump -U firstgear -d firstgear -F c -f firstgear.dump
pg_restore -U firstgear -d firstgear --clean firstgear.dump
```
