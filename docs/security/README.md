# FootballDNA security documents

| # | Document | Answers |
|---|---|---|
| 1 | [Security rules](01-security-rules.md) | How input is handled, how secrets stay out of the code |
| 2 | [Login rules](02-login-rules.md) | Who signs in, how long they stay in, what each person can see |
| 3 | [Data rules](03-data-rules.md) | What personal data is kept, where, and when it is deleted |
| 4 | [Threat map](04-threat-map.md) | Where an attacker could try to get in, and what stops them |
| 5 | [Launch checklist](05-launch-checklist.md) | Proof that each protection exists (a test or a commit) |

These describe the code as it is in `main`. When the code changes, update the document in the same commit.
Automated checks live in [`tests/test_security.py`](../../tests/test_security.py); run them with:

```bash
pip install -r requirements-dev.txt
pytest -q tests
```
