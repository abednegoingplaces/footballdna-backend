from typing import Optional

from pydantic import BaseModel, Field, ConfigDict


class VenueOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    address: str
    city: Optional[str] = None
    county: Optional[str] = None
    country: Optional[str] = None
    area: Optional[str] = None
    lat: Optional[float] = None
    lng: Optional[float] = None
    description: Optional[str] = None
    verified: bool = False
    distance_km: Optional[float] = None


class VenueList(BaseModel):
    venues: list[VenueOut]
    total: int


class VenueSubmissionCreate(BaseModel):
    """A fan's suggestion for a venue anywhere in the world. Who submitted it is
    taken from the signed-in user, never from the request body."""

    name: str = Field(min_length=2, max_length=120)
    address: str = Field(min_length=3, max_length=200)
    city: str = Field(min_length=2, max_length=80)
    county: Optional[str] = Field(default=None, max_length=80)  # state / region / county
    country: str = Field(min_length=2, max_length=80)
    lat: Optional[float] = Field(default=None, ge=-90, le=90)
    lng: Optional[float] = Field(default=None, ge=-180, le=180)
    description: Optional[str] = Field(default=None, max_length=500)
    contact: Optional[str] = Field(default=None, max_length=120)