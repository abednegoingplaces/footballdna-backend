"""Global leaderboard derived from each user's accumulated prediction points."""
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.modules.matches.models import Match
from app.modules.predictions.models import Prediction
from app.modules.users.models import User


def _row(rank: int, user: User) -> dict:
    return {
        "rank": rank,
        "user_id": user.id,
        "username": user.username,
        "avatar_url": user.avatar_url,
        "favorite_team": user.favorite_team,
        "total_points": user.total_points or 0,
    }


def global_board(db: Session, limit: int = 100) -> list[dict]:
    users = (
        db.query(User)
        .filter(User.is_active == True)  # noqa: E712
        .order_by(User.total_points.desc(), User.username.asc())
        .limit(limit)
        .all()
    )
    return [_row(i + 1, u) for i, u in enumerate(users)]


def rank_for(db: Session, user: User) -> dict:
    """Dense rank of a single user across the whole board."""
    points = user.total_points or 0
    higher = (
        db.query(func.count(User.id))
        .filter(User.is_active == True, User.total_points > points)  # noqa: E712
        .scalar()
    )
    return _row(int(higher) + 1, user)


def _league_points(db: Session, code: str):
    """Subquery: (user_id, points) summed over scored predictions in one league."""
    return (
        db.query(Prediction.user_id.label("user_id"), func.sum(Prediction.points).label("points"))
        .join(Match, Match.id == Prediction.match_id)
        .filter(Match.competition_code == code, Prediction.scored == 1)
        .group_by(Prediction.user_id)
        .subquery()
    )


def league_board_for(db: Session, code: str, me: Optional[User], limit: int = 100) -> dict:
    """Leaderboard counting only points earned in one league."""
    pts = _league_points(db, code)
    ranked = (
        db.query(User, pts.c.points)
        .join(pts, pts.c.user_id == User.id)
        .filter(User.is_active == True)  # noqa: E712
        .order_by(pts.c.points.desc(), User.username.asc())
        .all()
    )

    def row(rank: int, user: User, points) -> dict:
        r = _row(rank, user)
        r["total_points"] = int(points or 0)
        return r

    rows = [row(i + 1, u, p) for i, (u, p) in enumerate(ranked[:limit])]
    me_row = None
    if me:
        for i, (u, p) in enumerate(ranked):
            if u.id == me.id:
                me_row = row(i + 1, u, p)
                break
    return {"rows": rows, "total": len(ranked), "me": me_row}


def board_for(db: Session, me: Optional[User], limit: int = 100) -> dict:
    rows = global_board(db, limit)
    total = db.query(func.count(User.id)).filter(User.is_active == True).scalar()  # noqa: E712
    me_row = rank_for(db, me) if me else None
    return {"rows": rows, "total": int(total or 0), "me": me_row}
