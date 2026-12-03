"""Authentication logic: registration, login, token refresh, password reset."""
import re
import uuid

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.mailer import send_email
from app.core.security import (
    create_access_token,
    create_reset_token,
    read_reset_token,
    reset_fingerprint_matches,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.modules.auth.schemas import (
    LoginRequest,
    PasswordResetConfirm,
    RegisterRequest,
)
from app.core.config import settings
from app.modules.users.models import User
from app.modules.users.usernames import is_taken


def _tokens_for(user: User) -> tuple[str, str]:
    return (
        create_access_token({"sub": user.id}),
        create_refresh_token({"sub": user.id}),
    )


def register(db: Session, payload: RegisterRequest) -> tuple[User, str, str]:
    if db.query(User).filter(User.email == payload.email).first():
        raise HTTPException(status_code=400, detail="Email already registered")
    if is_taken(db, payload.username):
        raise HTTPException(status_code=400, detail="Username already taken")

    user = User(
        username=payload.username,
        email=payload.email,
        hashed_password=hash_password(payload.password),
        full_name=payload.full_name,
        country=(payload.country or "").strip() or None,
        favorite_team=payload.favorite_team,
        tactical_style=payload.tactical_style,
        rivalry_level=payload.rivalry_level if payload.rivalry_level is not None else 5,
        verification_token=str(uuid.uuid4()),
        is_verified=False,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    access, refresh = _tokens_for(user)
    return user, access, refresh


def login(db: Session, payload: LoginRequest) -> tuple[User, str, str]:
    user = db.query(User).filter(User.email == payload.email).first()
    # Google-only accounts have no password; treat them like a wrong password.
    if not user or not user.hashed_password or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is inactive")

    access, refresh = _tokens_for(user)
    return user, access, refresh


def refresh_access_token(db: Session, refresh_token: str) -> str:
    payload = decode_token(refresh_token)
    if not payload or payload.get("type") != "refresh":
        raise HTTPException(status_code=401, detail="Invalid refresh token")
    user = db.query(User).filter(User.id == payload.get("sub")).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return create_access_token({"sub": user.id})


def verify_email(db: Session, token: str) -> None:
    user = db.query(User).filter(User.verification_token == token).first()
    if not user:
        raise HTTPException(status_code=400, detail="Invalid verification token")
    user.is_verified = True
    user.verification_token = None
    db.commit()


def request_password_reset(db: Session, email: str) -> None:
    """Email a one-hour reset link. Silent when the email is unknown, so the
    endpoint can't be used to find out who has an account."""
    if not settings.email_enabled:
        raise HTTPException(status_code=503, detail="Password reset by email isn't available yet.")
    user = db.query(User).filter(User.email == email.lower().strip()).first()
    if not user or not user.is_active:
        return
    token = create_reset_token(user.id, user.hashed_password)
    link = f"{settings.FRONTEND_URL.rstrip('/')}/reset-password?token={token}"
    name = (user.full_name or user.username).split()[0]
    send_email(
        user.email,
        "Reset your FootballDNA password",
        f"Hi {name},\n\nSomeone asked to reset the password for your FootballDNA account. "
        f"If it was you, open this link within an hour:\n\n{link}\n\n"
        "If you didn't ask for this, you can ignore this email. Your password won't change.\n",
        f"""<p>Hi {name},</p>
<p>Someone asked to reset the password for your FootballDNA account. If it was you, use the button below within an hour.</p>
<p><a href="{link}" style="display:inline-block;padding:12px 20px;background:#c6ff3d;color:#070b14;border-radius:8px;font-weight:bold;text-decoration:none">Reset password</a></p>
<p>If you didn't ask for this, you can ignore this email. Your password won't change.</p>""",
    )


def confirm_password_reset(db: Session, payload: PasswordResetConfirm) -> None:
    bad = HTTPException(status_code=400, detail="This reset link is invalid or has expired. Request a new one.")
    data = read_reset_token(payload.token)
    if not data:
        raise bad
    user = db.query(User).filter(User.id == data.get("sub")).first()
    if not user or not reset_fingerprint_matches(data, user.hashed_password):
        raise bad
    user.hashed_password = hash_password(payload.new_password)
    db.commit()


# --- Google sign-in -------------------------------------------------------------

def _unique_username(db: Session, email: str) -> str:
    base = re.sub(r"[^a-z0-9_]", "", email.split("@")[0].lower())[:16]
    if len(base) < 3:
        base = f"fan{base}"
    name, n = base, 1
    while is_taken(db, name):
        n += 1
        name = f"{base}{n}"
    return name


def google_login(db: Session, credential: str) -> tuple[User, str, str, bool]:
    """Verify a Google ID token, then log in or create the matching user.

    Returns (user, access, refresh, created)."""
    if not settings.GOOGLE_CLIENT_ID:
        raise HTTPException(status_code=503, detail="Google sign-in is not configured")
    from google.auth.transport import requests as google_requests
    from google.oauth2 import id_token

    try:
        info = id_token.verify_oauth2_token(
            credential, google_requests.Request(), settings.GOOGLE_CLIENT_ID
        )
    except ValueError:
        raise HTTPException(status_code=401, detail="Google sign-in failed. Please try again.")
    if not info.get("email") or not info.get("email_verified"):
        raise HTTPException(status_code=401, detail="Your Google email is not verified")

    google_id, email = info["sub"], info["email"].lower()
    user = db.query(User).filter(User.google_id == google_id).first()
    if not user:
        user = db.query(User).filter(User.email == email).first()
        if user:  # existing email account: link Google to it
            if not user.is_verified:
                # Nobody proved they own this email before, so a password set
                # on it may belong to someone else. Google has now proved
                # ownership; drop that password so only the real owner gets in.
                user.hashed_password = None
            user.google_id = google_id
            user.is_verified = True
    created = False
    if not user:
        user = User(
            username=_unique_username(db, email),
            email=email,
            hashed_password=None,
            full_name=info.get("name"),
            avatar_url=info.get("picture"),
            google_id=google_id,
            is_verified=True,
        )
        db.add(user)
        created = True
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account disabled")
    db.commit()
    db.refresh(user)
    access, refresh = _tokens_for(user)
    return user, access, refresh, created
