"""Fishing location interactions. No aggregate counts are stored on locations."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint, DateTime, ForeignKey, Index, SmallInteger, String, Text, UniqueConstraint, func,
)
from sqlalchemy.orm import Mapped, backref, mapped_column, relationship

from app.extensions import db
from app.models.mixins import TimestampMixin
from app.utils.time import utc_now

if TYPE_CHECKING:
    from app.models.location import FishingLocation
    from app.models.user import User


def _collection(name: str):
    # Define reverse collections here to keep the shared parent models independent.
    # The ORM deletes loaded children; PostgreSQL handles unloaded collections.
    return backref(name, cascade="all, delete-orphan", passive_deletes=True)


class Rating(TimestampMixin, db.Model):
    __tablename__ = "location_ratings"
    __table_args__ = (
        CheckConstraint("score BETWEEN 1 AND 5", name="score_range"),
        UniqueConstraint("location_id", "user_id", name="uq_location_ratings_location_user"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("fishing_locations.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    score: Mapped[int] = mapped_column(SmallInteger)

    location: Mapped[FishingLocation] = relationship(backref=_collection("ratings"))
    user: Mapped[User] = relationship(backref=_collection("ratings"))


class Comment(TimestampMixin, db.Model):
    __tablename__ = "location_comments"
    __table_args__ = (
        CheckConstraint("title ~ '[^[:space:]]'", name="title_not_blank"),
        CheckConstraint("content ~ '[^[:space:]]'", name="content_not_blank"),
        Index("ix_location_comments_location_created_at", "location_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("fishing_locations.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(Text)
    content: Mapped[str] = mapped_column(Text)
    image_url: Mapped[str | None] = mapped_column(String(500))

    location: Mapped[FishingLocation] = relationship(backref=_collection("comments"))
    user: Mapped[User] = relationship(backref=_collection("comments"))


class Favorite(db.Model):
    __tablename__ = "favorite_locations"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    location_id: Mapped[int] = mapped_column(
        ForeignKey("fishing_locations.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now()
    )

    location: Mapped[FishingLocation] = relationship(backref=_collection("favorites"))
    user: Mapped[User] = relationship(backref=_collection("favorites"))
