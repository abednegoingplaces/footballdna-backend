"""Match logic (multi-league).

Source of truth for fixtures/results is football-data.org. We sync matches
into our ``matches`` table so predictions can reference them and so we can serve
the bulk of reads from our own DB (cheap, no rate limit). Standings are proxied
live (and cached) since they change as results come in.
"""
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.config import settings
from app.integrations.football_data import client as fd
from app.integrations.football_data.normalize import normalize_match
from app.modules.matches.models import Match

# How often a read is allowed to trigger a fresh upstream sync for one league.
# football-data moves matches SCHEDULED -> IN_PLAY -> FINISHED and only exposes
# updated scores when you re-poll. The free tier allows 10 req/min and each
# league sync is one request, so syncing leagues lazily (only the one being
# viewed) with a short TTL stays well inside the limit.
_SYNC_TTL = timedelta(seconds=120)
_last_sync: dict[str, datetime] = {}


def _parse_dt(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _check_code(code: Optional[str]) -> Optional[str]:
    if code is None:
        return None
    code = code.upper()
    if code not in settings.competition_codes and code != "WC":
        raise HTTPException(status_code=404, detail=f"Unknown competition '{code}'")
    return code


# --- Competitions --------------------------------------------------------------

def competitions() -> list[dict]:
    """The leagues we follow, with names and emblems (cached upstream for 1h).
    Falls back to bare codes if the upstream is unavailable."""
    result = []
    for code in settings.competition_codes:
        try:
            c = fd.get_competition(code)
            result.append(
                {
                    "code": code,
                    "name": c.get("name") or code,
                    "emblem": c.get("emblem"),
                    "area": (c.get("area") or {}).get("name"),
                    "current_matchday": (c.get("currentSeason") or {}).get("currentMatchday"),
                }
            )
        except Exception:
            result.append({"code": code, "name": code})
    return result


def teams(code: str) -> list[dict]:
    code = _check_code(code)
    return [
        {"id": t.get("id"), "name": t.get("name"), "short_name": t.get("shortName"),
         "code": t.get("tla"), "crest": t.get("crest")}
        for t in fd.teams(code)
    ]


# --- Syncing -----------------------------------------------------------------

def sync_competition(db: Session, code: str) -> int:
    """Pull the current season of one league from football-data and upsert it.
    Returns the number of matches written."""
    raw_matches = fd.competition_matches(code)
    count = 0
    for raw in raw_matches:
        data = normalize_match(raw)
        match_id = data["id"]
        existing = db.query(Match).filter(Match.id == match_id).first()
        fields = dict(
            external_id=data["external_id"],
            competition_code=data["competition_code"] or code,
            season=data["season"],
            home_team=data["home_team"] or "TBD",
            home_team_code=data["home_team_code"],
            home_team_crest=data["home_team_crest"],
            away_team=data["away_team"] or "TBD",
            away_team_code=data["away_team_code"],
            away_team_crest=data["away_team_crest"],
            home_score=data["home_score"],
            away_score=data["away_score"],
            match_date=_parse_dt(data["match_date"]),
            stage=data["stage"],
            stage_code=data["stage_code"],
            group_name=data["group_name"],
            matchday=data["matchday"],
            status=data["status"],
            venue=data["venue"],
        )
        if existing:
            for k, v in fields.items():
                setattr(existing, k, v)
        else:
            db.add(Match(id=match_id, **fields))
        count += 1
    db.commit()
    _last_sync[code] = datetime.now(timezone.utc)
    _score_finished(db, code)
    return count


def _score_finished(db: Session, code: str) -> None:
    """Award points for predictions on matches that have just finished."""
    from app.modules.predictions.models import Prediction
    from app.modules.predictions.service import score_match

    pending = (
        db.query(Match.id)
        .join(Prediction, Prediction.match_id == Match.id)
        .filter(
            Match.competition_code == code,
            Match.status == "finished",
            Match.home_score.isnot(None),
            Prediction.scored == 0,
        )
        .distinct()
        .all()
    )
    for (match_id,) in pending:
        score_match(db, match_id)


def sync_all(db: Session, pause_seconds: float = 7.0) -> dict[str, int]:
    """Sync every configured league, pausing between requests for the rate limit."""
    import time

    counts: dict[str, int] = {}
    for i, code in enumerate(settings.competition_codes):
        if i:
            time.sleep(pause_seconds)
        counts[code] = sync_competition(db, code)
    return counts


def ensure_synced(db: Session, code: Optional[str] = None) -> None:
    """Keep the matches table fresh on read.

    Syncs only the league being viewed (or the first configured league when no
    league is given) at most once per ``_SYNC_TTL``. A cron running
    ``scripts.sync_matches`` keeps every league fresh in the background.
    """
    if not settings.FOOTBALL_API_KEY or code == "WC":
        return
    code = code or settings.competition_codes[0]
    now = datetime.now(timezone.utc)
    last = _last_sync.get(code)
    if last and (now - last) <= _SYNC_TTL:
        return
    # Mark the attempt up front so concurrent requests don't all hit the upstream
    # within the same window; on failure we keep serving the cached DB rows.
    _last_sync[code] = now
    try:
        sync_competition(db, code)
    except Exception:
        db.rollback()


def _scoped(db: Session, code: Optional[str]):
    query = db.query(Match)
    if code:
        query = query.filter(Match.competition_code == code)
    else:
        # Default views cover the live leagues, not the archived World Cup.
        query = query.filter(Match.competition_code.in_(settings.competition_codes))
    return query


# --- Reads -------------------------------------------------------------------

def list_matches(
    db: Session,
    competition: Optional[str] = None,
    stage: Optional[str] = None,
    status: Optional[str] = None,
    group: Optional[str] = None,
    matchday: Optional[int] = None,
) -> list[Match]:
    code = _check_code(competition)
    ensure_synced(db, code)
    query = _scoped(db, code)
    if stage:
        query = query.filter(Match.stage.ilike(f"%{stage}%"))
    if status:
        query = query.filter(Match.status == status)
    if group:
        query = query.filter(Match.group_name.ilike(f"%{group}%"))
    if matchday:
        query = query.filter(Match.matchday == matchday)
    return query.order_by(Match.match_date).all()


def _between(db: Session, code: Optional[str], start: datetime, end: datetime) -> list[Match]:
    return (
        _scoped(db, code)
        .filter(Match.match_date >= start, Match.match_date < end)
        .order_by(Match.match_date)
        .all()
    )


def today(db: Session, competition: Optional[str] = None) -> list[Match]:
    code = _check_code(competition)
    ensure_synced(db, code)
    now = datetime.now(timezone.utc)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return _between(db, code, start, start + timedelta(days=1))


def recent(db: Session, days: int = 3, competition: Optional[str] = None) -> list[Match]:
    code = _check_code(competition)
    ensure_synced(db, code)
    now = datetime.now(timezone.utc)
    matches = (
        _scoped(db, code)
        .filter(
            Match.match_date >= now - timedelta(days=days),
            Match.match_date <= now,
            Match.status == "finished",
        )
        .order_by(Match.match_date.desc())
        .all()
    )
    return matches


def upcoming(db: Session, limit: int = 12, competition: Optional[str] = None) -> list[Match]:
    code = _check_code(competition)
    ensure_synced(db, code)
    now = datetime.now(timezone.utc)
    return (
        _scoped(db, code)
        .filter(Match.match_date >= now, Match.status == "scheduled")
        .order_by(Match.match_date)
        .limit(limit)
        .all()
    )


def live(db: Session, competition: Optional[str] = None) -> list[Match]:
    code = _check_code(competition)
    ensure_synced(db, code)
    return (
        _scoped(db, code)
        .filter(Match.status == "live")
        .order_by(Match.match_date)
        .all()
    )


def get(db: Session, match_id: str) -> Match:
    match = db.query(Match).filter(Match.id == match_id).first()
    if not match:
        raise HTTPException(status_code=404, detail="Match not found")
    return match


def standings(competition: Optional[str] = None) -> list[dict]:
    """Live league table (or UCL league-phase table) from football-data."""
    code = _check_code(competition) or settings.competition_codes[0]
    groups = fd.standings(code)
    result = []
    for g in groups:
        if g.get("type") and g["type"] != "TOTAL":
            continue
        table = []
        for row in g.get("table", []):
            team = row.get("team") or {}
            table.append(
                {
                    "position": row.get("position"),
                    "team": team.get("name"),
                    "team_code": team.get("tla"),
                    "crest": team.get("crest"),
                    "played": row.get("playedGames", 0),
                    "won": row.get("won", 0),
                    "draw": row.get("draw", 0),
                    "lost": row.get("lost", 0),
                    "goals_for": row.get("goalsFor", 0),
                    "goals_against": row.get("goalsAgainst", 0),
                    "goal_difference": row.get("goalDifference", 0),
                    "points": row.get("points", 0),
                }
            )
        result.append({"group": g.get("group"), "table": table})
    return result
