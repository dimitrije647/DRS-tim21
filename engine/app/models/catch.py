"""Catch diary model (owned by Dusan)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import db
from app.models.mixins import TimestampMixin

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.location import FishingLocation, FishSpecies


class CatchRecord(TimestampMixin, db.Model):

    __tablename__ = "catch_records"

    __table_args__ = (
        CheckConstraint(
            "weight_kg > 0",
            name="weight_positive",
        ),
        CheckConstraint(
            "length_cm > 0",
            name="length_positive",
        ),
        Index(
            "ix_catch_records_user_caught_at",
            "user_id",
            "caught_at",
        ),
        Index(
            "ix_catch_records_location_caught_at",
            "location_id",
            "caught_at",
        ),
        Index(
            "ix_catch_records_species_weight",
            "fish_species_id",
            text("weight_kg DESC"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE")
    )

    location_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "fishing_locations.id",
            ondelete="SET NULL",
        )
    )

    fish_species_id: Mapped[int] = mapped_column(
        ForeignKey("fish_species.id", ondelete="RESTRICT")
    )

    weight_kg: Mapped[Decimal] = mapped_column(
        Numeric(6, 3)
    )

    length_cm: Mapped[Decimal | None] = mapped_column(
        Numeric(5, 1)
    )

    caught_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True)
    )

    notes: Mapped[str | None] = mapped_column(Text)

    image_url: Mapped[str | None] = mapped_column(
        String(500)
    )

    user: Mapped[User] = relationship()

    location: Mapped[FishingLocation | None] = relationship()

    fish_species: Mapped[FishSpecies] = relationship()

    def is_owned_by(self, user: User) -> bool:
        return self.user_id == user.id

    def __repr__(self) -> str:
        return (
            f"<CatchRecord id={self.id} "
            f"user_id={self.user_id} "
            f"weight_kg={self.weight_kg}>"
        )