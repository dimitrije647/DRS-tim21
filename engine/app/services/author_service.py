"""Public author eligibility and statistics derived from current locations."""

from typing import NamedTuple

from sqlalchemy import distinct, func, select
from sqlalchemy.orm import contains_eager, joinedload

from app.extensions import db
from app.models.catch import CatchRecord
from app.models.enums import UserRole
from app.models.interactions import Rating
from app.models.location import FishingLocation
from app.models.user import User
from app.utils.errors import NotFoundError


class AuthorStatistics(NamedTuple):
    location_count: int
    average_rating: float | None
    rating_count: int


def get_author(user_id: str) -> User:
    # Bound conversion before parsing even a path longer than Python's digit limit.
    digits = user_id.lstrip("0")
    if not (len(digits) <= 10 and digits.isascii() and digits.isdecimal()
            and int(digits) <= 2_147_483_647):
        raise NotFoundError("Author not found.")

    author = db.session.scalar(select(User).where(
        User.id == int(digits),
        User.role.in_([UserRole.AUTHOR, UserRole.ADMIN]),
    ))
    if author is None:
        raise NotFoundError("Author not found.")
    return author


def author_statistics(author_id: int) -> AuthorStatistics:
    """Each score contributes once. Unrated locations still count as publications."""
    statement = (
        select(
            func.count(distinct(FishingLocation.id)),
            func.round(func.avg(Rating.score), 2),
            func.count(Rating.id),
        )
        .select_from(FishingLocation)
        .outerjoin(Rating, Rating.location_id == FishingLocation.id)
        .where(FishingLocation.author_id == author_id)
    )
    locations, average, ratings = db.session.execute(statement).one()
    return AuthorStatistics(locations, float(average) if average is not None else None, ratings)


def largest_catch(author_id: int) -> CatchRecord | None:
    """The location publisher and the angler can be different people."""
    statement = (
        select(CatchRecord)
        .join(CatchRecord.location)
        .where(FishingLocation.author_id == author_id)
        .options(
            contains_eager(CatchRecord.location),
            joinedload(CatchRecord.user),
            joinedload(CatchRecord.fish_species),
        )
        .order_by(CatchRecord.weight_kg.desc(), CatchRecord.caught_at.asc(), CatchRecord.id.asc())
        .limit(1)
    )
    return db.session.scalar(statement)
