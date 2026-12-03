# Local dev start. DATABASE_URL and other secrets come from .env (never commit them).
uvicorn app.main:app --reload
