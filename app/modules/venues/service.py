"""Watch-party venue discovery (sports bars / fan zones)."""
import logging
from datetime import datetime, timedelta, timezone
import math
from typing import Optional

import httpx

from fastapi import HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.modules.venues.models import PromotionRequest, Venue, VenueSubmission
from app.modules.venues.schemas import PromotionRequestCreate, VenueSubmissionCreate


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in kilometres."""
    radius = 6371
    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)
    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(d_lon / 2) ** 2
    )
    return radius * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def search(
    db: Session,
    q: Optional[str] = None,
    city: Optional[str] = None,
    county: Optional[str] = None,
    country: Optional[str] = None,
    lat: Optional[float] = None,
    lng: Optional[float] = None,
    radius_km: Optional[float] = None,
    limit: int = 300,
) -> list[dict]:
    """Venues anywhere in the world. ``q`` matches name, area, city, region or
    country. With lat/lng the list is sorted by distance (and cut off at
    ``radius_km`` if given)."""
    query = db.query(Venue).order_by(Venue.verified.desc())
    if q:
        like = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Venue.name.ilike(like),
                Venue.area.ilike(like),
                Venue.city.ilike(like),
                Venue.county.ilike(like),
                Venue.country.ilike(like),
                Venue.address.ilike(like),
            )
        )
    if city:
        query = query.filter(Venue.city.ilike(f"%{city}%"))
    if county:
        query = query.filter(Venue.county.ilike(f"%{county}%"))
    if country:
        query = query.filter(Venue.country.ilike(f"%{country}%"))

    now = datetime.now(timezone.utc)
    result: list[dict] = []
    for v in query.all():
        data = {
            "id": v.id,
            "name": v.name,
            "address": v.address,
            "city": v.city,
            "county": v.county,
            "country": v.country,
            "area": v.area,
            "lat": v.lat,
            "lng": v.lng,
            "description": v.description,
            "verified": v.verified,
            "featured": _is_featured(v, now),
            "deal": v.deal,
            "source": v.source or "manual",
            "distance_km": None,
        }
        if lat is not None and lng is not None and v.lat and v.lng:
            distance = haversine_km(lat, lng, v.lat, v.lng)
            if radius_km is not None and distance > radius_km:
                continue
            data["distance_km"] = round(distance, 2)
        result.append(data)

    if lat is not None and lng is not None:
        result.sort(key=lambda x: x["distance_km"] if x["distance_km"] is not None else 9999)
    # Featured (paid) venues go first; the stable sort keeps the rest in order.
    result.sort(key=lambda x: not x["featured"])
    return result[:limit]


def _is_featured(v: Venue, now: datetime) -> bool:
    if not v.featured_until:
        return False
    until = v.featured_until if v.featured_until.tzinfo else v.featured_until.replace(tzinfo=timezone.utc)
    return until > now


def request_promotion(db: Session, payload: PromotionRequestCreate, user_id: Optional[str]) -> PromotionRequest:
    req = PromotionRequest(**payload.model_dump(), submitted_by=user_id, status="new")
    db.add(req)
    db.commit()
    db.refresh(req)
    return req


def feature(db: Session, venue_id: str, days: int, deal: Optional[str]) -> Venue:
    v = db.query(Venue).filter(Venue.id == venue_id).first()
    if not v:
        raise HTTPException(status_code=404, detail="Venue not found")
    v.featured_until = datetime.now(timezone.utc) + timedelta(days=days) if days else None
    v.deal = (deal or "").strip() or None
    db.commit()
    db.refresh(v)
    return v


def set_verified(db: Session, venue_id: str, verified: bool) -> Venue:
    v = db.query(Venue).filter(Venue.id == venue_id).first()
    if not v:
        raise HTTPException(status_code=404, detail="Venue not found")
    v.verified = verified
    db.commit()
    db.refresh(v)
    return v


def get(db: Session, venue_id: str) -> Optional[Venue]:
    return db.query(Venue).filter(Venue.id == venue_id).first()


log = logging.getLogger("uvicorn.error")
NOMINATIM = "https://nominatim.openstreetmap.org/search"


def geocode(address: str, city: str, region: Optional[str], country: str) -> Optional[tuple[float, float]]:
    """Coordinates for a venue address via OpenStreetMap Nominatim (free; one
    request per submission, which the submission rate limit keeps well within
    Nominatim's usage policy). Returns None if it can't be found."""
    query = ", ".join(x for x in (address, city, region, country) if x)
    try:
        r = httpx.get(
            NOMINATIM,
            params={"q": query, "format": "json", "limit": 1},
            headers={"User-Agent": "FootballDNA/1.0 (https://footballdna-frontend.vercel.app)"},
            timeout=8,
        )
        hits = r.json() if r.status_code == 200 else []
        if hits:
            return float(hits[0]["lat"]), float(hits[0]["lon"])
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        log.warning("Geocoding %r failed: %s", query, exc)
    return None


def submit(db: Session, payload: VenueSubmissionCreate, user_id: Optional[str] = None) -> VenueSubmission:
    data = payload.model_dump()
    if data.get("lat") is None or data.get("lng") is None:
        found = geocode(data["address"], data["city"], data.get("county"), data["country"])
        if found:
            data["lat"], data["lng"] = found
    submission = VenueSubmission(**data, submitted_by=user_id, status="pending")
    db.add(submission)
    db.commit()
    db.refresh(submission)
    return submission
