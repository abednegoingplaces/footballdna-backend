from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.venues import service as venues_service
from app.modules.venues.schemas import FeatureVenue, VerifyVenue
from app.core.dependencies import get_current_admin
from app.modules.admin import service
from app.modules.admin.schemas import PlatformStats, ScoreUpdate
from app.modules.matches import service as matches_service
from app.modules.users.models import User

router = APIRouter(
    prefix="/admin",
    tags=["admin"],
    dependencies=[Depends(get_current_admin)],
)


@router.patch("/matches/{match_id}/score")
def update_score(match_id: str, payload: ScoreUpdate, db: Session = Depends(get_db)):
    return service.set_score(db, match_id, payload.home_score, payload.away_score, payload.status)


@router.post("/matches/sync")
def sync_matches(competition: Optional[str] = None, db: Session = Depends(get_db)):
    if competition:
        return {"synced": {competition.upper(): matches_service.sync_competition(db, competition.upper())}}
    return {"synced": matches_service.sync_all(db)}


@router.get("/stats", response_model=PlatformStats)
def platform_stats(db: Session = Depends(get_db)):
    return service.platform_stats(db)


@router.get("/users")
def list_users(skip: int = 0, limit: int = 50, db: Session = Depends(get_db)):
    return service.list_users(db, skip, limit)


@router.patch("/users/{user_id}/deactivate")
def deactivate_user(user_id: str, db: Session = Depends(get_db)):
    return service.set_user_active(db, user_id, False)


@router.patch("/users/{user_id}/activate")
def activate_user(user_id: str, db: Session = Depends(get_db)):
    return service.set_user_active(db, user_id, True)


@router.get("/venues/pending")
def pending_venues(db: Session = Depends(get_db)):
    subs = service.pending_venues(db)
    return {"submissions": subs, "total": len(subs)}


@router.post("/venues/{submission_id}/approve")
def approve_venue(submission_id: str, db: Session = Depends(get_db)):
    return service.approve_venue(db, submission_id)


@router.post("/venues/{submission_id}/reject")
def reject_venue(submission_id: str, db: Session = Depends(get_db)):
    return service.reject_venue(db, submission_id)


# --- Featured venues ------------------------------------------------------------

@router.get("/promotions")
def list_promotions(db: Session = Depends(get_db)):
    from app.modules.venues.models import PromotionRequest

    rows = db.query(PromotionRequest).order_by(PromotionRequest.created_at.desc()).limit(200).all()
    return [
        {c.name: getattr(r, c.name) for c in PromotionRequest.__table__.columns}
        for r in rows
    ]


@router.patch("/promotions/{request_id}")
def update_promotion(request_id: str, status: str, db: Session = Depends(get_db)):
    from fastapi import HTTPException
    from app.modules.venues.models import PromotionRequest

    if status not in ("new", "contacted", "done", "declined"):
        raise HTTPException(status_code=400, detail="Unknown status")
    r = db.query(PromotionRequest).filter(PromotionRequest.id == request_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Request not found")
    r.status = status
    db.commit()
    return {"id": r.id, "status": r.status}


@router.patch("/venues/{venue_id}/feature")
def feature_venue(venue_id: str, payload: FeatureVenue, db: Session = Depends(get_db)):
    v = venues_service.feature(db, venue_id, payload.days, payload.deal)
    return {"id": v.id, "featured_until": v.featured_until, "deal": v.deal}


@router.patch("/venues/{venue_id}/verify")
def verify_venue(venue_id: str, payload: VerifyVenue, db: Session = Depends(get_db)):
    v = venues_service.set_verified(db, venue_id, payload.verified)
    return {"id": v.id, "verified": v.verified}


# --- OpenStreetMap venue import ----------------------------------------------------

class ImportCountry(BaseModel):
    code: str = Field(min_length=2, max_length=2)
    name: str = Field(min_length=2, max_length=80)
    full: bool = False  # True: every named bar/pub; False: football venues only


@router.post("/venues/import-osm")
def import_osm(countries: list[ImportCountry]):
    from app.modules.venues import osm_import

    if not countries or len(countries) > 260:
        from fastapi import HTTPException

        raise HTTPException(status_code=400, detail="Send between 1 and 260 countries")
    return osm_import.start([{"code": c.code.upper(), "name": c.name, "full": c.full} for c in countries])


@router.get("/venues/import-osm")
def import_osm_status():
    from app.modules.venues import osm_import

    return osm_import.snapshot()
