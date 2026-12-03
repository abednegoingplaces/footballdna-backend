from typing import Optional

from fastapi import APIRouter, HTTPException

from app.integrations.football_data.client import FootballDataError
from app.modules.players import service
from app.modules.players.schemas import ScorerList

router = APIRouter(prefix="/players", tags=["players"])


@router.get("/scorers", response_model=ScorerList)
def top_scorers(limit: int = 20, competition: Optional[str] = None):
    try:
        scorers = service.top_scorers(limit, competition)
    except FootballDataError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    return ScorerList(scorers=scorers, total=len(scorers))


@router.get("/photo/{player_name}")
def player_photo(
    player_name: str, team: Optional[str] = None, nationality: Optional[str] = None
):
    return service.player_photo(player_name, team, nationality)
