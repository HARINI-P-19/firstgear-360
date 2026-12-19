"""Rebuild the demo database from scratch: drop schema -> alembic upgrade -> seed.
Refuses to run unless ENVIRONMENT is development or demo, and requires --yes.

    python -m scripts.reset_demo --yes
"""
import subprocess
import sys

from sqlalchemy import text

from app.core.config import get_settings
from app.core.database import engine


def main() -> None:
    s = get_settings()
    if s.environment not in ("development", "demo"):
        sys.exit(f"Refusing to reset: ENVIRONMENT={s.environment}")
    if "--yes" not in sys.argv:
        sys.exit("This deletes ALL data in the configured database. Re-run with --yes")
    with engine.begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)
    subprocess.run([sys.executable, "-m", "scripts.seed"], check=True)


if __name__ == "__main__":
    main()
