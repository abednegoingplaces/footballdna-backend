# 4. Threat map

Where someone could try to break in, and what stops them. Each line points to the protection and, where one exists, the test that proves it.

| Entry point | Attack | Protection | Proof |
|---|---|---|---|
| Sign-in form | Guess passwords | Rate limits per IP and per email; bcrypt hashing | `test_login_is_rate_limited_per_email` |
| Sign-up | Fake accounts in bulk | Rate limit per IP | `app/core/ratelimit.py` |
| Password reset | Flood someone's inbox, use up the mail quota | Rate limits per IP and per email; same reply whether or not the email exists | `app/modules/auth/router.py` |
| Password reset link | Reuse an old or stolen link | Expires in 1 hour, stops working after one use | `test_reset_link_works_once` |
| Tokens | Use a refresh or reset token as a login | Only `access` tokens accepted | `test_refresh_token_cannot_be_used_as_login`, `test_reset_token_cannot_be_used_as_login` |
| Tokens | Forge a token | Signed with `SECRET_KEY`; app won't start in production with the default key | `test_production_refuses_default_secret` |
| Google sign-in | Pre-register a victim's email, then keep access | Password removed when Google links an unverified account | `test_google_link_drops_password_on_unverified_account` |
| Predictions | Predict after kick-off, knowing the score | Lock at kick-off time, not only on status | `test_prediction_rejected_after_kickoff_even_if_status_is_stale` |
| Predictions | Edit another fan's prediction | Ownership check, 403 | `test_user_cannot_edit_someone_elses_prediction` |
| Admin API | Ordinary user reaches admin routes | `is_admin` check on every admin route | `test_admin_routes_need_admin` |
| Payments | Get a paid plan without paying | Payment routes removed from the API | `test_payment_routes_are_not_exposed` |
| Venue form | Spam submissions | Rate limit per IP; submissions need review | `test_venue_submissions_are_rate_limited` |
| Any form | SQL injection | ORM with bound parameters; schema validation | Code review |
| Any page | Script injection (XSS) | React escapes output; no raw HTML from users | Code review |
| Other websites | Call the API from a visitor's browser | CORS limited to FootballDNA's addresses | Checked on the live API |
| Repository | Leaked secrets | Secrets only in env vars; `.env` ignored | Code review |
| Sign-up | Copy someone's username with different capitals | Usernames unique regardless of case | `test_username_unique_ignoring_case` |
| Account deletion | Data left behind | Deletes all user-linked rows together | `test_deleting_account_removes_predictions` |

## Testing
These are covered by automated tests and a self-review of the code. **No independent penetration test has been done.** Arrange one before taking on paying clients or sensitive data.

Risks that are known and accepted for now are tracked privately by the owner, not in this public repository.
