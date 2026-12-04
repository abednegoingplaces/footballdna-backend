"""Advanced football analytics via StatsBomb.

By default this reads StatsBomb **Open Data** (free, historical — includes past
World Cups with full event data and xG). If paid StatsBomb credentials are
configured, the same calls transparently use the paid API which carries live /
current-season coverage. See ``app.integrations.statsbomb``.
"""
import re
from typing import Optional

from app.core.config import settings
from app.integrations.football_data import client as fd
from app.integrations.statsbomb import client as sb


def _season_year(name: str) -> int:
    years = [int(y) for y in re.findall(r"\d{4}", name or "")]
    return max(years) if years else 0


def competitions() -> list[dict]:
    """StatsBomb seasons, newest first (open data ends around 2024)."""
    raw = sorted(sb.list_competitions() or [], key=lambda c: _season_year(c.get("season_name", "")), reverse=True)
    return [
        {
            "competition_id": c.get("competition_id"),
            "season_id": c.get("season_id"),
            "competition_name": c.get("competition_name"),
            "season_name": c.get("season_name"),
            "country_name": c.get("country_name"),
        }
        for c in (raw or [])
    ]


def matches(competition_id: int, season_id: int) -> list[dict]:
    raw = sb.list_matches(competition_id, season_id)
    result = []
    for m in raw or []:
        home = m.get("home_team") or {}
        away = m.get("away_team") or {}
        result.append(
            {
                "match_id": m.get("match_id"),
                "home_team": home.get("home_team_name") if isinstance(home, dict) else home,
                "away_team": away.get("away_team_name") if isinstance(away, dict) else away,
                "home_score": m.get("home_score"),
                "away_score": m.get("away_score"),
                "match_date": m.get("match_date"),
                "competition_stage": (m.get("competition_stage") or {}).get("name")
                if isinstance(m.get("competition_stage"), dict)
                else m.get("competition_stage"),
            }
        )
    return result


def shot_map(match_id: int) -> list[dict]:
    return sb.shot_xg(match_id)


def is_paid() -> bool:
    return sb.has_paid_access()



# --- Season stats (football-data.org: this season and last season) -------------------

def _per(n, d) -> Optional[float]:
    return round(n / d, 2) if d else None


def season_stats(competition: Optional[str] = None, season: Optional[int] = None) -> dict:
    """Real season numbers for one league: scorers and team stats.

    ``season`` is the starting year (2025 = 2025/26); omit for the current one."""
    code = (competition or settings.competition_codes[0]).upper()
    payload = fd.standings_full(code, season)
    info = payload.get("season") or {}
    start, end = (info.get("startDate") or "")[:4], (info.get("endDate") or "")[:4]
    label = f"{start}/{end[2:]}" if start and end and start != end else start

    table = []
    for g in payload.get("standings", []):
        if g.get("type") and g["type"] != "TOTAL":
            continue
        for r in g.get("table", []):
            team = r.get("team") or {}
            played = r.get("playedGames") or 0
            table.append({
                "position": r.get("position"),
                "group": g.get("group"),
                "team": team.get("name"),
                "crest": team.get("crest"),
                "played": played,
                "points": r.get("points", 0),
                "goals_for": r.get("goalsFor", 0),
                "goals_against": r.get("goalsAgainst", 0),
                "goal_difference": r.get("goalDifference", 0),
                "won": r.get("won", 0),
                "draw": r.get("draw", 0),
                "lost": r.get("lost", 0),
                "form": r.get("form"),
                "points_per_game": _per(r.get("points", 0), played),
                "scored_per_game": _per(r.get("goalsFor", 0), played),
                "conceded_per_game": _per(r.get("goalsAgainst", 0), played),
            })

    scorers = []
    for i, s in enumerate(fd.scorers(code, limit=15, season=season)):
        player, team = s.get("player") or {}, s.get("team") or {}
        played = s.get("playedMatches") or 0
        goals = s.get("goals") or 0
        scorers.append({
            "rank": i + 1,
            "player": player.get("name"),
            "nationality": player.get("nationality"),
            "team": team.get("name"),
            "team_crest": team.get("crest"),
            "goals": goals,
            "assists": s.get("assists"),
            "penalties": s.get("penalties"),
            "played": played,
            "goals_per_game": _per(goals, played),
        })

    total_goals = sum(t["goals_for"] for t in table)
    matches_played = sum(t["played"] for t in table) / 2
    with_games = [t for t in table if t["played"]]
    summary = {
        "total_goals": total_goals,
        "matches_played": int(matches_played),
        "goals_per_match": _per(total_goals, matches_played),
        "best_attack": max(with_games, key=lambda t: t["scored_per_game"] or 0)["team"] if with_games else None,
        "best_defence": min(with_games, key=lambda t: t["conceded_per_game"] or 99)["team"] if with_games else None,
    }
    return {
        "competition": code,
        "season": label,
        "season_start_year": int(start) if start.isdigit() else None,
        "summary": summary,
        "scorers": scorers,
        "teams": table,
    }
