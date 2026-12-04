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


def test_venue_submissions_are_rate_limited(client, monkeypatch):
    from app.modules.venues import service as venues

    monkeypatch.setattr(venues, "geocode", lambda *a, **k: None)
    body = {"name": "Bar", "address": "1 Road", "city": "Nairobi", "country": "Kenya"}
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


# --- Watch parties worldwide ----------------------------------------------------

def _venue(db, name, city, country, lat, lng):
    from app.modules.venues.models import Venue

    db.add(Venue(name=name, address=f"1 {city} St", city=city, country=country, lat=lat, lng=lng, verified=True))
    db.commit()


def test_venues_search_any_country_and_sort_by_distance(client, db):
    _venue(db, "Nairobi Bar", "Nairobi", "Kenya", -1.29, 36.82)
    _venue(db, "London Pub", "London", "United Kingdom", 51.51, -0.13)
    _venue(db, "Lagos Lounge", "Lagos", "Nigeria", 6.52, 3.38)
    names = lambda r: [v["name"] for v in r.json()["venues"]]
    assert names(client.get("/api/v1/venues/", params={"q": "united kingdom"})) == ["London Pub"]
    # Standing in Paris, London is nearest, Nairobi farthest.
    near = names(client.get("/api/v1/venues/", params={"lat": 48.85, "lng": 2.35}))
    assert near[0] == "London Pub" and near[-1] == "Nairobi Bar"
    assert names(client.get("/api/v1/venues/", params={"lat": 48.85, "lng": 2.35, "radius_km": 500})) == ["London Pub"]


def test_venue_submission_ignores_submitted_by_from_body(client, db, monkeypatch):
    from app.modules.venues import service as venues
    from app.modules.venues.models import VenueSubmission

    monkeypatch.setattr(venues, "geocode", lambda *a, **k: (40.0, -3.7))
    body = {"name": "Madrid Bar", "address": "Calle 1", "city": "Madrid", "country": "Spain", "submitted_by": "someone-else"}
    assert client.post("/api/v1/venues/submit", json=body).status_code == 201
    sub = db.query(VenueSubmission).filter_by(name="Madrid Bar").one()
    assert sub.submitted_by is None and sub.lat == 40.0


def test_venue_submission_needs_country(client):
    assert client.post("/api/v1/venues/submit", json={"name": "X Bar", "address": "1 Road", "city": "Lima"}).status_code == 422


def test_signup_saves_country(client):
    r = client.post(
        "/api/v1/auth/register",
        json={"username": "kenyafan", "email": "ke@example.com", "password": "secret123", "country": "Kenya"},
    )
    assert r.status_code == 201 and r.json()["user"]["country"] == "Kenya"
    me = client.get("/api/v1/users/me", headers=auth(r.json()))
    assert me.json()["country"] == "Kenya"
    upd = client.put("/api/v1/users/me/interests", json={"country": "Nigeria"}, headers=auth(r.json()))
    assert upd.json()["country"] == "Nigeria"


# --- Featured venues ------------------------------------------------------------

def test_featured_venue_listed_first_with_deal(client, db):
    from app.modules.users.models import User as U

    _venue(db, "Plain Bar", "Nairobi", "Kenya", -1.29, 36.82)
    _venue(db, "Paid Bar", "Nairobi", "Kenya", -1.30, 36.80)
    admin = register(client, "boss")
    u = db.query(U).filter_by(username="boss").one()
    u.is_admin = True
    db.commit()
    vid = [v for v in client.get("/api/v1/venues/").json()["venues"] if v["name"] == "Paid Bar"][0]["id"]
    r = client.patch(f"/api/v1/admin/venues/{vid}/feature", json={"days": 30, "deal": "Free soda for fans"}, headers=auth(admin))
    assert r.status_code == 200
    first = client.get("/api/v1/venues/", params={"country": "Kenya"}).json()["venues"][0]
    assert first["name"] == "Paid Bar" and first["featured"] is True and first["deal"] == "Free soda for fans"
    # days=0 removes it
    client.patch(f"/api/v1/admin/venues/{vid}/feature", json={"days": 0}, headers=auth(admin))
    paid = [v for v in client.get("/api/v1/venues/").json()["venues"] if v["name"] == "Paid Bar"][0]
    assert paid["featured"] is False


def test_only_admin_can_feature(client, db):
    _venue(db, "Some Bar", "Lagos", "Nigeria", 6.5, 3.4)
    t = register(client, "notadmin")
    vid = client.get("/api/v1/venues/").json()["venues"][0]["id"]
    assert client.patch(f"/api/v1/admin/venues/{vid}/feature", json={"days": 7}, headers=auth(t)).status_code == 403


def test_promotion_request_saved_and_rate_limited(client):
    body = {"venue_name": "Goal Lounge", "city": "Kisumu", "country": "Kenya", "contact_name": "Owner", "contact": "+254700000000"}
    codes = [client.post("/api/v1/venues/promote", json=body).status_code for _ in range(4)]
    assert codes[:3] == [201] * 3 and codes[3] == 429


# --- OpenStreetMap import ---------------------------------------------------------

def test_osm_import_creates_then_updates_without_duplicates(client, db, monkeypatch):
    from app.modules.venues import osm_import
    from app.modules.venues.models import Venue

    fake = [
        {"type": "node", "id": 1, "lat": -0.0917, "lon": 34.768, "tags": {"name": "Kisumu Sports Bar", "amenity": "bar", "addr:city": "Kisumu"}},
        {"type": "way", "id": 2, "center": {"lat": -4.04, "lon": 39.66}, "tags": {"name": "Mombasa Pub", "amenity": "pub"}},
        {"type": "node", "id": 3, "lat": 0.5, "lon": 35.2, "tags": {"amenity": "bar"}},  # no name: skipped
    ]
    monkeypatch.setattr(osm_import, "_fetch", lambda iso, full: fake)
    assert osm_import.import_country("KE", "Kenya", True) == 2
    fake[0]["tags"]["name"] = "Kisumu Sports Bar & Grill"
    assert osm_import.import_country("KE", "Kenya", True) == 2
    db.expire_all()
    rows = db.query(Venue).filter_by(source="osm").all()
    assert len(rows) == 2
    kisumu = [v for v in rows if v.external_id == "node/1"][0]
    assert kisumu.name == "Kisumu Sports Bar & Grill" and kisumu.city == "Kisumu" and abs(kisumu.lat + 0.0917) < 1e-6
    assert client.get("/api/v1/venues/", params={"country": "Kenya"}).json()["total"] == 2


def test_osm_import_admin_only(client):
    t = register(client, "nobody")
    r = client.post("/api/v1/admin/venues/import-osm", json=[{"code": "KE", "name": "Kenya", "full": True}], headers=auth(t))
    assert r.status_code == 403


# --- Season stats -------------------------------------------------------------------

def test_season_stats_computed_from_real_shapes(client, monkeypatch):
    from app.integrations.football_data import client as fd

    monkeypatch.setattr(fd, "standings_full", lambda code, season=None: {
        "season": {"startDate": "2025-08-15", "endDate": "2026-05-24"},
        "standings": [{"type": "TOTAL", "table": [
            {"position": 1, "team": {"name": "A FC"}, "playedGames": 2, "points": 6, "goalsFor": 5, "goalsAgainst": 1, "goalDifference": 4, "won": 2, "draw": 0, "lost": 0, "form": "W,W"},
            {"position": 2, "team": {"name": "B FC"}, "playedGames": 2, "points": 0, "goalsFor": 1, "goalsAgainst": 5, "goalDifference": -4, "won": 0, "draw": 0, "lost": 2},
        ]}],
    })
    monkeypatch.setattr(fd, "scorers", lambda code, limit=10, season=None: [
        {"player": {"name": "Striker"}, "team": {"name": "A FC"}, "goals": 4, "assists": 1, "playedMatches": 2},
    ])
    d = client.get("/api/v1/stats/season", params={"competition": "PL", "season": 2025}).json()
    assert d["season"] == "2025/26"
    assert d["summary"] == {"total_goals": 6, "matches_played": 2, "goals_per_match": 3.0, "best_attack": "A FC", "best_defence": "A FC"}
    assert d["scorers"][0]["goals_per_game"] == 2.0 and d["teams"][0]["points_per_game"] == 3.0
