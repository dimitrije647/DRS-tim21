"""Fish species queries."""

from collections.abc import Sequence

from sqlalchemy import select

from app.extensions import db
from app.models.location import FishSpecies


def list_fish_species() -> Sequence[FishSpecies]:
    statement = select(FishSpecies).order_by(FishSpecies.name)
    return db.session.scalars(statement).all()
