# 5. Launch checklist

Tick an item only when there is a test or commit to point to.

## Done
- [x] Input validated by schemas; ORM only, no raw SQL with user input. *(code review)*
- [x] Passwords hashed with bcrypt. *(`app/core/security.py`)*
- [x] Secrets only in environment variables; `.env` git-ignored. *(commit `332bb7c`)*
- [x] Leaked database password rotated (3 Dec 2026). *(Neon + Render)*
- [x] App refuses to start in production with the default `SECRET_KEY`. *(test `test_production_refuses_default_secret`, commit `641cd84`)*
- [x] Only access tokens accepted for signed-in requests. *(tests `test_refresh_token_cannot_be_used_as_login`, `test_reset_token_cannot_be_used_as_login`)*
- [x] Admin routes need an admin. *(test `test_admin_routes_need_admin`)*
- [x] Fans can only change their own predictions. *(test `test_user_cannot_edit_someone_elses_prediction`)*
- [x] Predictions lock at kick-off time. *(test `test_prediction_rejected_after_kickoff_even_if_status_is_stale`, commit `641cd84`)*
- [x] Rate limits on login, sign-up, Google, password reset and venue submissions. *(tests, commits `641cd84`, `78b1347`)*
- [x] Password reset links expire after an hour and work once. *(test `test_reset_link_works_once`, commit `b13bbea`)*
- [x] Safe Google account linking. *(test `test_google_link_drops_password_on_unverified_account`)*
- [x] Unpaid subscription routes removed. *(test `test_payment_routes_are_not_exposed`)*
- [x] Account deletion removes all user data. *(test `test_deleting_account_removes_predictions`)*
- [x] CORS limited to FootballDNA's sites. *(Render `CORS_ORIGINS`, checked on the live API)*
- [x] Security headers and no source maps on the site. *(frontend `next.config.ts`)*
- [x] Privacy policy and terms published. *(`/privacy`, `/terms`)*
- [x] Usernames: letters, numbers and `_`, unique regardless of case. *(tests `test_username_*`)*
- [x] Python dependencies: `pip-audit` reports no known vulnerabilities (3 Dec 2026, after upgrading FastAPI/Starlette and replacing python-jose with PyJWT).

## Before switching on email or Google
- [x] Brevo: account activated, restricted API key (transactional email only) set on Render with `MAIL_FROM`. *(3 Dec 2026)*
- [x] Real reset email sent from the deployed API and received (3 Dec 2026); link switched on with `PASSWORD_RESET_LIVE=true`.
- [ ] Add Google sign-in to the privacy policy when it goes live.

## Before paying clients or sensitive data
- [ ] Owner confirms Kenya Data Protection Act points in [Data rules](03-data-rules.md) (ODPC registration, transfer to the US, retention period).
- [ ] Independent penetration test.
- [ ] Frontend `npm audit --omit=dev` with no high-severity findings.
- [ ] Content-Security-Policy header on the site.
