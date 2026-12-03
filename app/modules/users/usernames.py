"""Username rules, shared by sign-up, profile edits and Google sign-in.

Allowed: letters, numbers and underscore, 3 to 20 characters.
Unique regardless of case: "Abeddy" and "abeddy" count as the same name.
"""
import re
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.modules.users.models import User

USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{3,20}$")
USERNAME_RULE = "Usernames are 3 to 20 characters: letters, numbers and _ only."


def check_format(value: str) -> str:
    """Pydantic validator body: trims, then enforces the pattern."""
    value = (value or "").strip()
    if not USERNAME_RE.fullmatch(value):
        raise ValueError(USERNAME_RULE)
    return value


def is_taken(db: Session, username: str, exclude_user_id: Optional[str] = None) -> bool:
    q = db.query(User.id).filter(func.lower(User.username) == username.lower())
    if exclude_user_id:
        q = q.filter(User.id != exclude_user_id)
    return q.first() is not None
