from sqlalchemy import Boolean, Column, DateTime, Float, String
from sqlalchemy.sql import func

from app.core.database import Base
from app.shared.ids import generate_uuid


class Venue(Base):
    __tablename__ = "venues"

    id = Column(String, primary_key=True, default=generate_uuid)
    name = Column(String, nullable=False)
    address = Column(String, nullable=False)
    city = Column(String, nullable=True)
    county = Column(String, nullable=True)
    country = Column(String, nullable=True)
    area = Column(String, nullable=True)
    lat = Column(Float, nullable=True)
    lng = Column(Float, nullable=True)
    description = Column(String, nullable=True)
    verified = Column(Boolean, default=False)
    # Paid placement: shown first and marked "Featured" until this time.
    featured_until = Column(DateTime(timezone=True), nullable=True)
    # Offer for FootballDNA fans, e.g. "10% off food on match nights".
    deal = Column(String, nullable=True)
    # Where the venue came from: "manual" (fans/admin) or "osm" (OpenStreetMap import)
    source = Column(String, nullable=True, default="manual")
    external_id = Column(String, nullable=True, index=True)  # e.g. "node/12345" for OSM
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class PromotionRequest(Base):
    """A venue asking to be featured. Handled by hand (invoice over M-Pesa)."""

    __tablename__ = "promotion_requests"

    id = Column(String, primary_key=True, default=generate_uuid)
    submitted_by = Column(String, nullable=True)
    venue_name = Column(String, nullable=False)
    city = Column(String, nullable=False)
    country = Column(String, nullable=False)
    contact_name = Column(String, nullable=False)
    contact = Column(String, nullable=False)  # phone or email the venue chose to give
    deal = Column(String, nullable=True)      # offer they'd give fans
    message = Column(String, nullable=True)
    status = Column(String, default="new")    # new / contacted / done / declined
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class VenueSubmission(Base):
    __tablename__ = "venue_submissions"

    id = Column(String, primary_key=True, default=generate_uuid)
    submitted_by = Column(String, nullable=True)
    name = Column(String, nullable=False)
    address = Column(String, nullable=False)
    city = Column(String, nullable=False)
    county = Column(String, nullable=True)
    country = Column(String, nullable=True)
    lat = Column(Float, nullable=True)
    lng = Column(Float, nullable=True)
    description = Column(String, nullable=True)
    contact = Column(String, nullable=True)
    status = Column(String, default="pending")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
