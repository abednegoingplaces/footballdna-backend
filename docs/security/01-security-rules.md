# 1. Security rules

## What people type in
- **Every request body is validated** by a Pydantic schema before any code runs: types, lengths and formats (for example `EmailStr`, password at least 6 characters). Unknown or malformed input gets a 422 response.
- **Usernames** are 3 to 20 characters of letters, numbers and `_` only, and unique regardless of case (`app/modules/users/usernames.py`).
- **No hand-written SQL with user input.** All database access goes through SQLAlchemy, which sends values as bound parameters, so input can't change a query.
- **Output is escaped by default.** The frontend is React, which escapes text it renders. The site never inserts user text as raw HTML.
- **Rate limits** stop guessing and spam (`app/core/ratelimit.py`):

  | Endpoint | Limit |
  |---|---|
  | `POST /auth/login` | 20 per IP per 5 min, 10 per email per 15 min |
  | `POST /auth/register` | 10 per IP per hour |
  | `POST /auth/google` | 20 per IP per 5 min |
  | `POST /auth/password-reset/request` | 5 per IP and 3 per email per hour |
  | `POST /auth/password-reset/confirm` | 10 per IP per hour |
  | `POST /venues/submit` | 5 per IP per hour |
  | `GET /auth/username-available` | 60 per IP per minute |

## Secrets stay out of the code
- Secrets come **only from environment variables** (`app/core/config.py`): `DATABASE_URL`, `SECRET_KEY`, `FOOTBALL_API_KEY`, `GOOGLE_CLIENT_ID`, `BREVO_API_KEY`, `SMTP_*`. Locally they live in `.env`, which is git-ignored. In production they live in Render's environment settings.
- `.env.example` lists the variable names with no values.
- **The app refuses to start in production with the default `SECRET_KEY`**, so a missing setting can't leave login tokens forgeable.
- Nothing secret is sent to the browser. The only public setting is the Google client ID, which Google designs to be public.

## Passwords
- Stored only as **bcrypt** hashes, never in readable form and never logged.
- Google-only accounts have no password at all.

## Transport and browser
- HTTPS everywhere (Vercel and Render terminate TLS). The site sends `Strict-Transport-Security`, `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy` and `Permissions-Policy` headers, and hides `X-Powered-By`.
- **CORS** only allows the FootballDNA site addresses (and localhost for development) to call the API from a browser.
- No source maps are published in production.

## Dependencies
- Versions are pinned in `requirements.txt` and `package-lock.json`. Check them for known vulnerabilities before each release (`pip-audit -r requirements.txt`, `npm audit --omit=dev`).
- Login tokens use **PyJWT**. python-jose was replaced on 3 Dec 2026 because it was unmaintained and had open vulnerabilities.

## Incident basics
If a secret leaks: rotate it at the provider first (Neon password, Render variable, Google client), redeploy, then clean up. Rotating is what makes a leaked value useless; deleting it from git history alone does not.
