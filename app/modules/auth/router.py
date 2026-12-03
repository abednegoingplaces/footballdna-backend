from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.ratelimit import client_ip, hit
from app.modules.auth import service
from app.modules.users.usernames import check_format, is_taken
from app.modules.auth.schemas import (
    AuthResponse,
    GoogleLoginRequest,
    LoginRequest,
    PasswordResetConfirm,
    PasswordResetRequest,
    RefreshRequest,
    RegisterRequest,
    VerifyEmailRequest,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=AuthResponse, status_code=201)
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    hit(f"register:ip:{client_ip(request)}", 10, 3600)
    user, access, refresh = service.register(db, payload)
    return {
        "message": "Account created successfully!",
        "new_user": True,
        "access_token": access,
        "refresh_token": refresh,
        "user": user,
    }


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    hit(f"login:ip:{client_ip(request)}", 20, 300)
    hit(f"login:email:{payload.email.lower()}", 10, 900)
    user, access, refresh = service.login(db, payload)
    return {
        "message": "Login successful!",
        "access_token": access,
        "refresh_token": refresh,
        "user": user,
    }


@router.post("/refresh")
def refresh_token(payload: RefreshRequest, db: Session = Depends(get_db)):
    return {
        "access_token": service.refresh_access_token(db, payload.refresh_token),
        "token_type": "bearer",
    }


@router.post("/logout")
def logout():
    # Stateless JWT — the client discards the token. Endpoint kept for symmetry.
    return {"message": "Logged out successfully"}


@router.post("/verify-email")
def verify_email(payload: VerifyEmailRequest, db: Session = Depends(get_db)):
    service.verify_email(db, payload.token)
    return {"message": "Email verified successfully!"}


@router.post("/password-reset/request")
def password_reset_request(payload: PasswordResetRequest, request: Request, db: Session = Depends(get_db)):
    hit(f"reset:ip:{client_ip(request)}", 5, 3600)
    hit(f"reset:email:{payload.email.lower()}", 3, 3600)
    service.request_password_reset(db, payload.email)
    return {"message": "If an account uses that email, we've sent it a reset link."}


@router.post("/password-reset/confirm")
def password_reset_confirm(payload: PasswordResetConfirm, request: Request, db: Session = Depends(get_db)):
    hit(f"reset-confirm:ip:{client_ip(request)}", 10, 3600)
    service.confirm_password_reset(db, payload)
    return {"message": "Password reset successfully!"}


@router.get("/username-available")
def username_available(username: str, request: Request, db: Session = Depends(get_db)):
    """Live check for the sign-up form. Rate-limited so it can't list every name."""
    hit(f"username-check:ip:{client_ip(request)}", 60, 60)
    try:
        name = check_format(username)
    except ValueError as exc:
        return {"available": False, "reason": str(exc)}
    if is_taken(db, name):
        return {"available": False, "reason": "That username is taken."}
    return {"available": True, "reason": None}


@router.get("/features")
def auth_features():
    """Which optional sign-in features are switched on, so the site only shows working buttons."""
    return {
        "google_client_id": settings.GOOGLE_CLIENT_ID or None,
        "password_reset": settings.email_enabled and settings.PASSWORD_RESET_LIVE,
    }


@router.get("/google/config")
def google_config():
    """Public client ID for the site's Google button (null = not configured)."""
    return {"client_id": settings.GOOGLE_CLIENT_ID or None}


@router.post("/google", response_model=AuthResponse)
def google_login(payload: GoogleLoginRequest, request: Request, db: Session = Depends(get_db)):
    hit(f"google:ip:{client_ip(request)}", 20, 300)
    user, access, refresh, created = service.google_login(db, payload.credential)
    return {
        "message": "Account created with Google!" if created else "Login successful!",
        "new_user": created,
        "access_token": access,
        "refresh_token": refresh,
        "user": user,
    }
