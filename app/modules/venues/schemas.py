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
    featured: bool = False
    deal: Optional[str] = None
    source: Optional[str] = None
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

class PromotionRequestCreate(BaseModel):
    """Venue owner asking to be featured on Watch Parties."""

    venue_name: str = Field(min_length=2, max_length=120)
    city: str = Field(min_length=2, max_length=80)
    country: str = Field(min_length=2, max_length=80)
    contact_name: str = Field(min_length=2, max_length=80)
    contact: str = Field(min_length=5, max_length=120)
    deal: Optional[str] = Field(default=None, max_length=200)
    message: Optional[str] = Field(default=None, max_length=1000)


class FeatureVenue(BaseModel):
    """Admin: feature a venue for `days` days (0 removes it) with an optional fan deal."""

    days: int = Field(ge=0, le=366)
    deal: Optional[str] = Field(default=None, max_length=200)


class VerifyVenue(BaseModel):
    verified: bool
