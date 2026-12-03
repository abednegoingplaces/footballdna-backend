# 3. Data rules

## What we keep
| Data | Why | Visible to others? |
|---|---|---|
| Username | Identify you on leaderboards | Yes |
| Email address | Sign-in and password reset | No |
| Password hash (bcrypt) | Sign-in | No |
| Name (optional) | Greeting | No |
| Avatar URL (Google accounts) | Profile picture | No |
| Favourite club, league, style, rivalry level | Fan profile | Club shown on leaderboards |
| Predictions and points | The game | Points shown on leaderboards |
| Watch-party submissions | Venue suggestions | After review |

We don't keep payment details, location history, IP address logs in the database, or analytics profiles.

## How it's processed
- Stored in PostgreSQL on **Neon, region us-east-1 (United States)**. The API runs on **Render (Frankfurt)** and the site on **Vercel**.
- Match data comes from football-data.org and player photos from TheSportsDB. We send them player and club names, never personal data.
- Password-reset email is sent through **Brevo** (or SMTP as a fallback) from the FootballDNA sender address. Only the recipient's address, name and the reset link are sent. Brevo is a data processor for that email.

## When it's deleted
- **Delete account** (profile page, or `DELETE /users/me`) removes the user, their predictions, notifications and any submissions in one transaction. It can't be undone.
- Unused accounts are not deleted automatically (no retention period set yet; see below).
- Database backups follow Neon's point-in-time restore window (6 hours on the current plan), after which deleted data is gone from backups too.

## Law: to confirm (not legal advice)
FootballDNA is run from Kenya, so the **Kenya Data Protection Act, 2019** applies. Before relying on this document, the owner needs to confirm:
1. Whether FootballDNA must **register with the Office of the Data Protection Commissioner (ODPC)** as a data controller.
2. That storing data **in the United States** meets the Act's rules on transfers outside Kenya (for example consent or adequate safeguards), and that the privacy policy says so.
3. A **retention period** for inactive accounts.

If users from other countries join (for example the EU or UK), their local rules (GDPR) may also apply.
This document describes what the system does. It does not claim legal compliance.
