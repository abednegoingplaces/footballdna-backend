"""Player data.

Top scorers come from football-data.org (free tier). Player headshots are
fetched from TheSportsDB (free, no key). Advanced metrics (xG, shot maps)
come from StatsBomb when configured — see ``app.integrations.statsbomb``.
"""
from typing import Optional

import httpx

from app.core import cache
from app.core.config import settings
from app.integrations.football_data import client as fd

# "123" is TheSportsDB's current free key (the old "3" key was retired).
_SPORTSDB = "https://www.thesportsdb.com/api/v1/json/123/searchplayers.php"


def top_scorers(limit: int = 20, competition: Optional[str] = None) -> list[dict]:
    code = (competition or settings.competition_codes[0]).upper()
    raw = fd.scorers(code, limit=limit)
    result = []
    for i, s in enumerate(raw):
        player = s.get("player") or {}
        team = s.get("team") or {}
        result.append(
            {
                "rank": i + 1,
                "player": player.get("name"),
                "player_id": player.get("id"),
                "team": team.get("name"),
                "team_crest": team.get("crest"),
                "nationality": player.get("nationality"),
                "goals": s.get("goals") or 0,
                "assists": s.get("assists"),
                "penalties": s.get("penalties"),
            }
        )
    return result


def _club_key(team: str) -> str:
    """'Sporting Clube de Portugal' -> 'sporting'; drops FC/AC/CF-style tokens."""
    words = [w for w in team.lower().replace(".", "").split() if len(w) > 3 or w.isdigit()]
    return words[0] if words else team.lower()


def player_photo(
    player_name: str, team: Optional[str] = None, nationality: Optional[str] = None
) -> dict:
    """Headshot for a player. A result only counts if it is at ``team`` or, when
    the club does not match (TheSportsDB sometimes only has a national-team
    entry), shares ``nationality``. So two players with the same name never
    swap faces."""
    name = player_name.replace("_", " ")
    cache_key = f"player_photo:{name.lower()}:{(team or '').lower()}:{(nationality or '').lower()}"

    def _fetch():
        try:
            resp = httpx.get(_SPORTSDB, params={"p": name.replace(" ", "_")}, timeout=10)
            if resp.status_code == 200:
                players = (resp.json() or {}).get("player") or []
                # Name searches can hit other sports; keep footballers only.
                players = [p for p in players if (p.get("strSport") or "Soccer") == "Soccer"]
                if team:
                    key = _club_key(team)
                    at_club = [p for p in players if key in (p.get("strTeam") or "").lower()]
                    if at_club:
                        players = at_club
                    elif nationality:
                        nat = nationality.lower()
                        players = [
                            p for p in players
                            if nat in ((p.get("strNationality") or "") + " " + (p.get("strTeam") or "")).lower()
                        ]
                    else:
                        players = []
                for p in players:
                    photo = p.get("strCutout") or p.get("strThumb")
                    if photo:
                        return {"photo": photo}
        except Exception:
            pass
        return {"photo": None}

    return cache.get_or_set(cache_key, 86400, _fetch)
