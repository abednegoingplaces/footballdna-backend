"""Sync fixtures & results for every configured league from football-data.org into the DB.

Run:  python -m scripts.sync_matches

Run this on a schedule (e.g. a Render cron job every 10-15 minutes) to keep
scores and statuses fresh. It makes one request per league with a pause
between them to stay inside the free tier's 10 requests/minute.
"""
from app.core.config import settings
from app.core.database import Base, SessionLocal, engine
from app import models_registry  # noqa: F401
from app.modules.matches import service


def main() -> None:
    if not settings.FOOTBALL_API_KEY:
        raise SystemExit("FOOTBALL_API_KEY is not set — cannot sync matches.")
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        counts = service.sync_all(db)
        for code, count in counts.items():
            print(f"✅ {code}: synced {count} matches")
    finally:
        db.close()


if __name__ == "__main__":
    main()
