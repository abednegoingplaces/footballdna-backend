from typing import Optional

from pydantic import BaseModel, ConfigDict, field_validator

from app.modules.users.usernames import check_format


class UserPublic(BaseModel):
    """A user as seen by other fans."""
    model_config = ConfigDict(from_attributes=True)

    id: str
    username: str
    favorite_team: Optional[str] = None
    favorite_team_crest: Optional[str] = None
    favorite_competition: Optional[str] = None
    country: Optional[str] = None
    tactical_style: Optional[str] = None
    avatar_url: Optional[str] = None
    total_points: int = 0


class UserMe(UserPublic):
    """The authenticated user's own profile."""
    email: str
    full_name: Optional[str] = None
    rivalry_level: Optional[int] = None
    is_verified: bool = False
    is_admin: bool = False


class UserUpdate(BaseModel):
    username: Optional[str] = None
    full_name: Optional[str] = None
    favorite_team: Optional[str] = None
    favorite_team_crest: Optional[str] = None
    favorite_competition: Optional[str] = None
    country: Optional[str] = None
    tactical_style: Optional[str] = None
    rivalry_level: Optional[int] = None
    avatar_url: Optional[str] = None

    @field_validator("username")
    @classmethod
    def _username(cls, v: Optional[str]) -> Optional[str]:
        return None if v is None else check_format(v)



class InterestsUpdate(BaseModel):
    favorite_team: Optional[str] = None
    favorite_team_crest: Optional[str] = None
    favorite_competition: Optional[str] = None
    country: Optional[str] = None
    tactical_style: Optional[str] = None
    rivalry_level: Optional[int] = None
