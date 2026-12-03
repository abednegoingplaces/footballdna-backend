from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.integrations.football_data.client import FootballDataError
from app.modules.matches import service
from app.modules.matches.schemas import Competition, GroupStanding, MatchList, MatchOut

router = APIRouter(prefix="/matches", tags=["matches"])


def _as_list(matches) -> MatchList:
    return MatchList(matches=matches, total=len(matches))


@router.get("/competitions", response_model=list[Competition])
def get_competitions():
    return service.competitions()


@router.get("/competitions/{code}/teams")
def get_teams(code: str):
    try:
        return service.teams(code)
    except FootballDataError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.get("/", response_model=MatchList)
def get_matches(
    competition: Optional[str] = None,
    stage: Optional[str] = None,
    status: Optional[str] = None,
    group: Optional[str] = None,
    matchday: Optional[int] = None,
    db: Session = Depends(get_db),
):
    return _as_list(service.list_matches(db, competition, stage, status, group, matchday))


@router.get("/today", response_model=MatchList)
def get_today(competition: Optional[str] = None, db: Session = Depends(get_db)):
    return _as_list(service.today(db, competition))


@router.get("/recent", response_model=MatchList)
def get_recent(days: int = 3, competition: Optional[str] = None, db: Session = Depends(get_db)):
    return _as_list(service.recent(db, days, competition))


@router.get("/upcoming", response_model=MatchList)
def get_upcoming(limit: int = 12, competition: Optional[str] = None, db: Session = Depends(get_db)):
    return _as_list(service.upcoming(db, limit, competition))


@router.get("/live", response_model=MatchList)
def get_live(competition: Optional[str] = None, db: Session = Depends(get_db)):
    return _as_list(service.live(db, competition))


@router.get("/standings", response_model=list[GroupStanding])
def get_standings(competition: Optional[str] = None):
    try:
        return service.standings(competition)
    except FootballDataError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.get("/{match_id}", response_model=MatchOut)
def get_match(match_id: str, db: Session = Depends(get_db)):
    return service.get(db, match_id)
