from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_optional_user
from app.core.ratelimit import client_ip, hit
from app.modules.users.models import User
from app.modules.venues import service
from app.modules.venues.schemas import PromotionRequestCreate, VenueList, VenueOut, VenueSubmissionCreate

router = APIRouter(prefix="/venues", tags=["venues"])


@router.get("/", response_model=VenueList)
def get_venues(
    q: Optional[str] = None,
    city: Optional[str] = None,
    county: Optional[str] = None,
    country: Optional[str] = None,
    lat: Optional[float] = None,
    lng: Optional[float] = None,
    radius_km: Optional[float] = None,
    limit: int = Query(300, ge=1, le=1000),
    db: Session = Depends(get_db),
):
    venues = service.search(db, q, city, county, country, lat, lng, radius_km, limit)
    return VenueList(venues=venues, total=len(venues))


@router.post("/submit", status_code=201)
def submit_venue(
    payload: VenueSubmissionCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_optional_user),
):
    hit(f"venue-submit:ip:{client_ip(request)}", 5, 3600)
    submission = service.submit(db, payload, user.id if user else None)
    return {"id": submission.id, "status": submission.status}


@router.post("/promote", status_code=201)
def request_promotion(
    payload: PromotionRequestCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_optional_user),
):
    """A venue owner asks to be featured. FootballDNA replies by hand."""
    hit(f"venue-promote:ip:{client_ip(request)}", 3, 3600)
    req = service.request_promotion(db, payload, user.id if user else None)
    return {"id": req.id, "status": req.status}


@router.get("/{venue_id}", response_model=VenueOut)
def get_venue(venue_id: str, db: Session = Depends(get_db)):
    venue = service.get(db, venue_id)
    if not venue:
        raise HTTPException(status_code=404, detail="Venue not found")
    return venue
