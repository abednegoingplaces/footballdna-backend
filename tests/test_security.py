"""Security behaviour the launch checklist relies on (docs/security/)."""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException

from app.core.config import Settings, get_settings
from app.core.security import create_reset_token
from app.modules.matches.models import Match
from app.modules.predictions.models import Prediction
from app.modules.users.models import User
from tests.conftest import auth, register


def add_match(db, mid: str, kickoff: datetime, status: str = "scheduled") -> None:
    db.add(Match(id=mid, competition_code="PL", home_team="A", away_team="B", match_date=kickoff, status=status))
    db.commit()


def predict(client, tokens, mid, h=1, a=0):
    return client.post("/api/v1/predictions/", json={"match_id": mid, "predicted_home": h, "predicted_away": a}, headers=auth(tokens))


# --- Predictions ----------------------------------------------------------------

def test_prediction_open_before_kickoff(client, db):
    t = register(client, "early")
    add_match(db, "m1", datetime.now(timezone.utc) + timedelta(hours=2))
    assert predict(client, t, "m1").status_code in (200, 201)


def test_prediction_rejected_after_kickoff_even_if_status_is_stale(client, db):
    t = register(client, "late")
    # Kicked off 10 minutes ago but the synced status still says "scheduled".
    add_match(db, "m2", datetime.now(timezone.utc) - timedelta(minutes=10), status="scheduled")
    r = predict(client, t, "m2")
    assert r.status_code == 400
    assert "locked" in r.json()["detail"].lower()


def test_user_cannot_edit_someone_elses_prediction(client, db):
    alice, bob = register(client, "alice"), register(client, "bob")
    add_match(db, "m3", datetime.now(timezone.utc) + timedelta(hours=2))
    pid = predict(client, alice, "m3").json()["id"]
    r = client.patch(f"/api/v1/predictions/{pid}", json={"predicted_home": 5, "predicted_away": 5}, headers=auth(bob))
    assert r.status_code == 403


# --- Tokens ---------------------------------------------------------------------

def test_refresh_token_cannot_be_used_as_login(client):
    t = register(client, "tok")
    r = client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {t['refresh_token']}"})
    assert r.status_code == 401


def test_reset_token_cannot_be_used_as_login(client, db):
    register(client, "rst")
    u = db.query(User).filter_by(username="rst").one()
    r = client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {create_reset_token(u.id, u.hashed_password)}"})
    assert r.status_code == 401


def test_admin_routes_need_admin(client):
    t = register(client, "plain")
    assert client.get("/api/v1/admin/stats", headers=auth(t)).status_code == 403
    assert client.get("/api/v1/admin/stats").status_code == 401


# --- Password reset -------------------------------------------------------------

def test_reset_link_works_once(client, db):
    register(client, "once")
    u = db.query(User).filter_by(username="once").one()
    token = create_reset_token(u.id, u.hashed_password)
    url = "/api/v1/auth/password-reset/confirm"
    assert client.post(url, json={"token": token, "new_password": "newpass1"}).status_code == 200
    assert client.post(url, json={"token": token, "new_password": "again123"}).status_code == 400
    assert client.post("/api/v1/auth/login", json={"email": "once@example.com", "password": "newpass1"}).status_code == 200


def test_reset_request_refused_when_email_not_configured(client):
    r = client.post("/api/v1/auth/password-reset/request", json={"email": "x@example.com"})
    assert r.status_code == 503


# --- Account deletion -----------------------------------------------------------

def test_deleting_account_removes_predictions(client, db):
    t = register(client, "gone")
    add_match(db, "m4", datetime.now(timezone.utc) + timedelta(hours=2))
    predict(client, t, "m4")
    uid = db.query(User).filter_by(username="gone").one().id
    assert client.delete("/api/v1/users/me", headers=auth(t)).status_code in (200, 204)
    db.expire_all()
    assert db.query(User).filter_by(id=uid).first() is None
    assert db.query(Prediction).filter_by(user_id=uid).count() == 0


# --- Rate limits ----------------------------------------------------------------

def test_login_is_rate_limited_per_email(client):
    register(client, "brute")
    codes = [
        client.post("/api/v1/auth/login", json={"email": "brute@example.com", "password": "wrong"}).status_code
        for _ in range(12)
    ]
    assert 429 in codes
    assert codes[:10] == [401] * 10


# --- Google account linking -----------------------------------------------------

def test_google_link_drops_password_on_unverified_account(client, db, monkeypatch):
    # An attacker registers the victim's email with their own password first.
    register(client, "victim")
    from app.modules.auth import service

    monkeypatch.setattr(service.settings, "GOOGLE_CLIENT_ID", "test-client")
    import google.oauth2.id_token as idt

    monkeypatch.setattr(
        idt, "verify_oauth2_token",
        lambda *a, **k: {"sub": "g-123", "email": "victim@example.com", "email_verified": True, "name": "Victim"},
    )
    assert client.post("/api/v1/auth/google", json={"credential": "x"}).status_code == 200
    # The attacker's password no longer works.
    r = client.post("/api/v1/auth/login", json={"email": "victim@example.com", "password": "secret123"})
    assert r.status_code == 401


# --- Config ---------------------------------------------------------------------

def test_production_refuses_default_secret(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("SECRET_KEY", "change-me-in-production")
    get_settings.cache_clear()
    try:
        with pytest.raises(RuntimeError):
            get_settings()
    finally:
        get_settings.cache_clear()


def test_payment_routes_are_not_exposed(client):
    t = register(client, "payer")
    assert client.post("/api/v1/payments/subscribe", json={"plan": "premium"}, headers=auth(t)).status_code == 404


def test_venue_submissions_are_rate_limited(client):
    body = {"name": "Bar", "address": "1 Road", "city": "Nairobi"}
    codes = [client.post("/api/v1/venues/submit", json=body).status_code for _ in range(7)]
    assert codes[:5] == [201] * 5
    assert 429 in codes


# --- Usernames ------------------------------------------------------------------

def _signup(client, username, email):
    return client.post("/api/v1/auth/register", json={"username": username, "email": email, "password": "secret123"})


@pytest.mark.parametrize("bad", ["ab", "has space", "dot.name", "emoji😀", "a" * 21, "hash#tag", "dash-name"])
def test_username_format_rejected(client, bad):
    assert _signup(client, bad, "fmt@example.com").status_code == 422


def test_username_unique_ignoring_case(client):
    assert _signup(client, "Abeddy", "one@example.com").status_code == 201
    r = _signup(client, "abeddy", "two@example.com")
    assert r.status_code == 400 and "taken" in r.json()["detail"].lower()


def test_username_availability_endpoint(client):
    _signup(client, "Taken_1", "t@example.com")
    check = lambda n: client.get("/api/v1/auth/username-available", params={"username": n}).json()
    assert check("taken_1")["available"] is False
    assert check("free_name")["available"] is True
    assert check("no spaces")["available"] is False


def test_profile_rename_cannot_take_existing_name(client):
    _signup(client, "first", "f@example.com")
    t = register(client, "second")
    r = client.patch("/api/v1/users/me", json={"username": "FIRST"}, headers=auth(t))
    assert r.status_code == 400
