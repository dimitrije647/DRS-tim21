"""Public author eligibility and statistics derived from current locations."""

from decimal import Decimal
from typing import NamedTuple

from flask import current_app
from redis.exceptions import RedisError
from sqlalchemy import distinct, func, select
from sqlalchemy.orm import contains_eager, joinedload
from werkzeug.datastructures import MultiDict

from app.extensions import db
from app.models.catch import CatchRecord
from app.models.enums import UserRole
from app.models.interactions import Rating
from app.models.location import FishingLocation
from app.models.user import User
from app.services import ranking_cache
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


_TOP_MAX = 50
_TOP_FIELDS = {"id", "average_rating_hundredths", "rating_count", "location_count"}
_Ranked = list[tuple[User, AuthorStatistics]]
_Profiles = list[tuple[User, AuthorStatistics, CatchRecord | None]]


def _top_entry(user: User, stats: AuthorStatistics) -> dict:
    # PostgreSQL already rounded the display mean. Keep the original SQL order.
    mean = stats.average_rating
    return {
        "id": user.id,
        "average_rating_hundredths": None if mean is None else int(Decimal(str(mean)) * 100),
        "rating_count": stats.rating_count,
        "location_count": stats.location_count,
    }


def _cached_statistics(raw: bytes) -> dict[int, AuthorStatistics] | None:
    entries = ranking_cache.decode(raw)
    if not isinstance(entries, list) or len(entries) > _TOP_MAX:
        return None
    result = {}
    previous_mean = 500
    last_unrated = None
    for entry in entries:
        if not isinstance(entry, dict) or entry.keys() != _TOP_FIELDS:
            return None
        uid, mean = entry["id"], entry["average_rating_hundredths"]
        ratings, locations = entry["rating_count"], entry["location_count"]
        if (type(uid) is not int or not 1 <= uid <= 2_147_483_647 or uid in result
                or type(ratings) is not int or not 0 <= ratings < 2**63
                or type(locations) is not int or not 1 <= locations < 2**63):
            return None
        if ratings:
            # Equal displayed means can hide different unrounded ranking averages.
            if last_unrated or type(mean) is not int or not 100 <= mean <= previous_mean:
                return None
            previous_mean = mean
        else:
            position = (-locations, uid)
            if mean is not None or (last_unrated and position < last_unrated):
                return None
            last_unrated = position
        result[uid] = AuthorStatistics(locations, None if mean is None else mean / 100, ratings)
    return result


def _hydrate_top(stats: dict[int, AuthorStatistics], limit: int) -> _Ranked | None:
    ids = list(stats)[:limit]
    if not ids:
        return []
    published = select(FishingLocation.id).where(FishingLocation.author_id == User.id).exists()
    statement = select(User).where(User.id.in_(ids), User.role.in_(_AUTHOR_ROLES), published)
    users = {user.id: user for user in db.session.scalars(statement)}
    if len(users) != len(ids):
        return None
    return [(users[uid], stats[uid]) for uid in ids]


def _with_catches(ranked: _Ranked) -> _Profiles:
    catches = _largest_catches_by_author([user.id for user, _ in ranked])
    return [(user, stats, catches.get(user.id)) for user, stats in ranked]


def _rebuild_top(limit: int, token: str) -> _Profiles:
    try:
        ranked = ranked_authors(_TOP_MAX)
        entries = [_top_entry(user, stats) for user, stats in ranked]
        profiles = _with_catches(ranked[:limit])
        ranking_cache.publish(
            ranking_cache.TOP_KEY, ranking_cache.TOP_BUILD, token, entries,
            current_app.config["TOP_AUTHORS_CACHE_TTL_SECONDS"],
        )
        return profiles
    except Exception:
        ranking_cache.release(ranking_cache.TOP_BUILD, token)
        raise


def list_top_authors(args: MultiDict[str, str]) -> _Profiles:
    limit = _top_limit(args)
    if not current_app.config["TOP_AUTHORS_CACHE_ENABLED"]:
        return _with_catches(ranked_authors(limit))
    try:
        raw = ranking_cache.read(ranking_cache.TOP_KEY)
    except RedisError:
        current_app.logger.warning("Top authors cache read failed")
        return _with_catches(ranked_authors(limit))

    if raw is not None:
        stats = _cached_statistics(raw)
        if stats is not None:
            ranked = _hydrate_top(stats, limit)
            if ranked is not None:
                return _with_catches(ranked)

    try:
        token = ranking_cache.acquire(ranking_cache.TOP_KEY, ranking_cache.TOP_BUILD, raw)
    except RedisError:
        current_app.logger.warning("Top authors cache acquisition failed")
        token = None
    if token:
        return _rebuild_top(limit, token)
    return _with_catches(ranked_authors(limit))
