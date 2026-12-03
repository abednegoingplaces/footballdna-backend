"""Password hashing and JWT helpers.

We use the ``bcrypt`` library directly rather than passlib: passlib 1.7.x is
unmaintained and breaks against bcrypt >= 4.1. bcrypt has a hard 72-byte limit
on the input, so we truncate (after UTF-8 encoding) before hashing/verifying.
"""
import hashlib
from datetime import datetime, timedelta, timezone
from typing import Optional

import bcrypt
import jwt  # PyJWT (python-jose was unmaintained with open vulnerabilities)
from jwt import InvalidTokenError

from app.core.config import settings

_BCRYPT_MAX_BYTES = 72


def _encode(password: str) -> bytes:
    return password.encode("utf-8")[:_BCRYPT_MAX_BYTES]


def hash_password(password: str) -> str:
    return bcrypt.hashpw(_encode(password), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    if not hashed_password:
        return False
    try:
        return bcrypt.checkpw(_encode(plain_password), hashed_password.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def _create_token(data: dict, expires_delta: timedelta, token_type: str) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + expires_delta
    to_encode.update({"exp": expire, "type": token_type})
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    delta = expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    return _create_token(data, delta, "access")


def create_refresh_token(data: dict) -> str:
    delta = timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    return _create_token(data, delta, "refresh")


def decode_token(token: str) -> Optional[dict]:
    try:
        return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    except InvalidTokenError:
        return None


# --- Password reset tokens ------------------------------------------------------
# Signed, expire after an hour, and carry a fingerprint of the current password
# hash. Once the password changes the fingerprint no longer matches, so each
# link works only once and needs no database storage.

RESET_TOKEN_MINUTES = 60


def _password_fingerprint(hashed_password: Optional[str]) -> str:
    return hashlib.sha256((hashed_password or "none").encode()).hexdigest()[:16]


def create_reset_token(user_id: str, hashed_password: Optional[str]) -> str:
    return _create_token(
        {"sub": user_id, "fp": _password_fingerprint(hashed_password)},
        timedelta(minutes=RESET_TOKEN_MINUTES),
        "reset",
    )


def read_reset_token(token: str) -> Optional[dict]:
    data = decode_token(token)
    if not data or data.get("type") != "reset":
        return None
    return data


def reset_fingerprint_matches(data: dict, hashed_password: Optional[str]) -> bool:
    return data.get("fp") == _password_fingerprint(hashed_password)
