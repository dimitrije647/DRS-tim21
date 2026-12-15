"""Fishing locations and fish species (shared foundation models; CRUD is owned by Milos)."""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    Column,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    Table,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.extensions import db
from app.models.enums import Difficulty, Season, TimeOfDay, WaterType, string_enum
from app.models.mixins import TimestampMixin

if TYPE_CHECKING:
    from app.models.user import User

MAX_TAGS = 10
MAX_TAG_LENGTH = 40

# Target fish species of a location (many-to-many). Deleting a location removes its
# rows here; a species that is still referenced cannot be deleted.
location_fish_species = Table(
    "location_fish_species",
    db.metadata,
    Column(
        "location_id",
        ForeignKey("fishing_locations.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "fish_species_id",
        ForeignKey("fish_species.id", ondelete="RESTRICT"),
        primary_key=True,
        index=True,
    ),
)


class FishSpecies(TimestampMixin, db.Model):
    """Reference table, shared by locations (target species) and catch records."""

    __tablename__ = "fish_species"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    scientific_name: Mapped[str | None] = mapped_column(String(120), unique=True)

    def __repr__(self) -> str:
        return f"<FishSpecies id={self.id} name={self.name!r}>"


class FishingLocation(TimestampMixin, db.Model):
    __tablename__ = "fishing_locations"
    __table_args__ = (
        CheckConstraint("latitude BETWEEN -90 AND 90", name="latitude_range"),
        CheckConstraint("longitude BETWEEN -180 AND 180", name="longitude_range"),
        CheckConstraint("char_length(btrim(name)) > 0", name="name_not_blank"),
        CheckConstraint("recommended_anglers BETWEEN 1 AND 50", name="recommended_anglers_range"),
        CheckConstraint(
            "recommended_duration_hours > 0 AND recommended_duration_hours <= 720",
            name="recommended_duration_range",
        ),
        Index("ix_fishing_locations_tags", "tags", postgresql_using="gin"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # The owner. An author's account cannot be deleted while they still own locations.
    author_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text)
    latitude: Mapped[Decimal] = mapped_column(Numeric(9, 6))
    longitude: Mapped[Decimal] = mapped_column(Numeric(9, 6))
    water_type: Mapped[WaterType] = mapped_column(string_enum(WaterType, "water_type"), index=True)
    recommended_season: Mapped[Season] = mapped_column(string_enum(Season, "season"))
    recommended_time_of_day: Mapped[TimeOfDay] = mapped_column(
        string_enum(TimeOfDay, "time_of_day")
    )
    recommended_duration_hours: Mapped[Decimal] = mapped_column(Numeric(4, 1))
    difficulty: Mapped[Difficulty] = mapped_column(string_enum(Difficulty, "difficulty"), index=True)
    recommended_anglers: Mapped[int] = mapped_column(SmallInteger)
    equipment_and_bait: Mapped[str | None] = mapped_column(Text)
    fishing_technique: Mapped[str | None] = mapped_column(String(200))
    image_url: Mapped[str | None] = mapped_column(String(500))
    # Free-form labels, normalised to lowercase; GIN index for "has tag" filters.
    tags: Mapped[list[str]] = mapped_column(
        ARRAY(String(MAX_TAG_LENGTH)), default=list, server_default=text("'{}'")
    )

    author: Mapped[User] = relationship(back_populates="locations")
    fish_species: Mapped[list[FishSpecies]] = relationship(
        secondary=location_fish_species, order_by=FishSpecies.name
    )

    @validates("tags")
    def _normalize_tags(self, _key: str, value: list[str] | None) -> list[str]:
        normalized: list[str] = []
        for tag in value or []:
            cleaned = " ".join(str(tag).split()).lower()
            if not cleaned:
                continue
            if len(cleaned) > MAX_TAG_LENGTH:
                raise ValueError(f"Tags can be at most {MAX_TAG_LENGTH} characters long.")
            if cleaned not in normalized:
                normalized.append(cleaned)
        if len(normalized) > MAX_TAGS:
            raise ValueError(f"A location can have at most {MAX_TAGS} tags.")
        return normalized

    def is_owned_by(self, user: User) -> bool:
        return self.author_id == user.id

    def __repr__(self) -> str:
        return f"<FishingLocation id={self.id} name={self.name!r} author_id={self.author_id}>"
