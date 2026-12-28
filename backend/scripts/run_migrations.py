"""Apply SQL migrations in backend/migrations/ to a PostgreSQL (Supabase Session Pooler) database.

Usage (from backend/):
    .\.venv\Scripts\python.exe scripts/run_migrations.py

Never prints DATABASE_URL or credentials.
"""

from pathlib import Path
import sys

from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import get_settings
from app.database import build_engine


def main() -> int:
    cfg = get_settings()
    if not cfg.is_postgres:
        print("DATABASE_URL is not PostgreSQL (currently using SQLite default). No SQL migrations needed.")
        return 0

    migrations_dir = Path(__file__).resolve().parent.parent / "migrations"
    sql_files = sorted(migrations_dir.glob("*.sql"))
    if not sql_files:
        print("No migration files found.")
        return 0

    engine = build_engine(cfg.DATABASE_URL)
    try:
        with engine.begin() as conn:
            for sql_file in sql_files:
                print(f"Applying {sql_file.name} ...")
                sql = sql_file.read_text(encoding="utf-8")
                conn.execute(text(sql))
        print(f"Applied {len(sql_files)} migration(s) successfully.")
        return 0
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
