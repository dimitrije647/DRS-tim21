"""Public author eligibility and statistics derived from current locations."""

from typing import NamedTuple

from sqlalchemy import distinct, func, select
from sqlalchemy.orm import contains_eager, joinedload
from werkzeug.datastructures import MultiDict

from app.extensions import db
from app.models.catch import CatchRecord
from app.models.enums import UserRole
from app.models.interactions import Rating
from app.models.location import FishingLocation
from app.models.user import User
from app.utils.errors import NotFoundError, ValidationError

_AUTHOR_ROLES = (UserRole.AUTHOR, UserRole.ADMIN)
_CATCH_ORDER = (CatchRecord.weight_kg.desc(), CatchRecord.caught_at.asc(), CatchRecord.id.asc())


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
        User.role.in_(_AUTHOR_ROLES),
    ))
    if author is None:
        raise NotFoundError("Author not found.")
    return author


def _statistics_query():
    """Each score contributes once. Unrated locations still count as publications."""
    return (
        select(
            func.count(distinct(FishingLocation.id)).label("location_count"),
            func.round(func.avg(Rating.score), 2).label("average_rating"),
            func.count(Rating.id).label("rating_count"),
        )
        .select_from(FishingLocation)
        .outerjoin(Rating, Rating.location_id == FishingLocation.id)
    )


def author_statistics(author_id: int) -> AuthorStatistics:
    statement = _statistics_query().where(FishingLocation.author_id == author_id)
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
        .order_by(*_CATCH_ORDER)
        .limit(1)
    )
    return db.session.scalar(statement)


def ranked_authors(limit: int) -> list[tuple[User, AuthorStatistics]]:
    """Rank current publishers independently of HTTP requests and catch retrieval."""
    stats = (
        _statistics_query()
        .add_columns(FishingLocation.author_id, func.avg(Rating.score).label("ranking_average"))
        .group_by(FishingLocation.author_id)
        .subquery()
    )
    statement = (
        select(User, stats.c.location_count, stats.c.average_rating, stats.c.rating_count)
        .join(stats, stats.c.author_id == User.id)
        .where(User.role.in_(_AUTHOR_ROLES))
        .order_by(
            stats.c.ranking_average.desc().nulls_last(),
            stats.c.rating_count.desc(),
            stats.c.location_count.desc(),
            User.id.asc(),
        )
        .limit(limit)
    )
    return [
        (user, AuthorStatistics(locations, float(average) if average is not None else None, ratings))
        for user, locations, average, ratings in db.session.execute(statement)
    ]


def _largest_catches_by_author(author_ids: list[int]) -> dict[int, CatchRecord]:
    if not author_ids:
        return {}
    ranked = (
        select(
            FishingLocation.author_id,
            CatchRecord.id,
            func.row_number().over(
                partition_by=FishingLocation.author_id, order_by=_CATCH_ORDER,
            ).label("position"),
        )
        .select_from(CatchRecord)
        .join(CatchRecord.location)
        .where(FishingLocation.author_id.in_(author_ids))
        .subquery()
    )
    winners = (
        select(ranked.c.author_id, CatchRecord)
        .join_from(CatchRecord, ranked, ranked.c.id == CatchRecord.id)
        .where(ranked.c.position == 1)
        .options(
            joinedload(CatchRecord.location),
            joinedload(CatchRecord.user),
            joinedload(CatchRecord.fish_species),
        )
    )
    return {author_id: catch for author_id, catch in db.session.execute(winners)}


def _top_limit(args: MultiDict[str, str]) -> int:
    limits = args.getlist("limit")
    if not limits:
        return 10
    digits = limits[0].lstrip("0")
    if len(limits) == 1 and len(digits) <= 2 and digits.isascii() and digits.isdecimal():
        value = int(digits)
        if 1 <= value <= 50:
            return value
    raise ValidationError(details={"limit": ["Provide one integer between 1 and 50."]})


def list_top_authors(
    args: MultiDict[str, str],
) -> list[tuple[User, AuthorStatistics, CatchRecord | None]]:
    ranked = ranked_authors(_top_limit(args))
    catches = _largest_catches_by_author([user.id for user, _ in ranked])
    return [(user, stats, catches.get(user.id)) for user, stats in ranked]
