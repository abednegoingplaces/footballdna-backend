# 2. Login rules

## Who can sign in
- **Anyone** can create a free account with a username, email and password.
- **Google sign-in** (when switched on) verifies Google's signed ID token on the server, checking that it is for FootballDNA's client ID and that Google has verified the email.
- If Google signs in with an email that already has an **unverified** password account, the password on that account is removed before linking. This stops someone who registered another person's email from keeping access after the real owner arrives.

## How long people stay signed in
| Token | Lifetime | Used for |
|---|---|---|
| Access token | 1 day | Every signed-in request |
| Refresh token | 7 days | Getting a new access token |
| Password-reset link | 1 hour, single use | Setting a new password |

- Tokens are signed JWTs. Each carries a `type`, and the API only accepts `access` tokens for signed-in requests, so a refresh or reset token can't be used to log in.
- A reset link stops working as soon as the password changes, because it is tied to a fingerprint of the old password.
- Signing out removes the tokens from the browser.

## What each person can see and do
| Who | Can |
|---|---|
| Visitor (not signed in) | Read fixtures, tables, scorers, leaderboards and venues |
| Signed-in fan | All of the above, plus make and edit **their own** predictions, edit **their own** profile, delete **their own** account |
| Admin (`is_admin`) | Admin routes (`/admin/*`): set match scores, sync data, view platform stats and users |

- Every prediction and profile change checks that the record belongs to the signed-in user; anything else returns 403.
- Admin routes check `is_admin` on every request. Admin status can only be set directly in the database (`scripts/create_admin.py`), never through the API.
- Predictions lock at **kick-off time**, even if the synced match status hasn't updated yet.

## Failed sign-ins
Wrong email and wrong password give the same message. Repeated attempts hit the rate limits in [Security rules](01-security-rules.md).
