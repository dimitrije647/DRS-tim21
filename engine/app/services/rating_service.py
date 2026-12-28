"""Location ratings and page-scoped aggregates."""

from typing import Any

from sqlalchemy import case, delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import joinedload

from app.extensions import db
from app.models.interactions import Rating
from app.models.location import FishingLocation
from app.schemas.rating import serialize_rating
from app.services import ranking_cache
from app.utils.auth import get_or_404
from app.utils.errors import ForbiddenError, NotFoundError, ValidationError
from app.utils.pagination import paginate
from app.utils.validation import require_fields


def list_ratings(location_id: int) -> tuple[list[Rating], dict[str, int]]:
    get_or_404(FishingLocation, location_id)
    return paginate(
        select(Rating)
        .options(joinedload(Rating.user))
        .where(Rating.location_id == location_id)
        .order_by(Rating.created_at.desc(), Rating.id.desc())
    )


def get_my_rating(location_id: int, user_id: int) -> Rating | None:
    # Keep the location row even when the caller has no rating.
    statement = (
        select(FishingLocation.id, Rating)
        .select_from(FishingLocation)
        .outerjoin(Rating, (Rating.location_id == FishingLocation.id) & (Rating.user_id == user_id))
        .where(FishingLocation.id == location_id)
        .options(joinedload(Rating.user))
    )
    row = db.session.execute(statement).one_or_none()
    if row is None:
        raise NotFoundError()
    return row[1]


def save_rating(location_id: int, user_id: int, data: dict[str, Any]) -> dict[str, Any]:
    location = get_or_404(FishingLocation, location_id)
    if location.author_id == user_id:
        raise ForbiddenError("You cannot rate your own location.")
    require_fields(data, "score")
    score = data["score"]
    if type(score) is not int or not 1 <= score <= 5:
        raise ValidationError(details={"score": ["Must be an integer between 1 and 5."]})

    # The unique pair arbitrates concurrent inserts. An identical PUT keeps both timestamps.
    statement = insert(Rating).values(location_id=location_id, user_id=user_id, score=score)
    statement = statement.on_conflict_do_update(
        index_elements=[Rating.location_id, Rating.user_id],
        set_={
            "score": statement.excluded.score,
            "updated_at": case(
                (Rating.score != statement.excluded.score, func.clock_timestamp()),
                else_=Rating.updated_at,
            ),
        },
    ).returning(Rating)

    try:
        saved = db.session.scalars(statement, execution_options={"populate_existing": True}).one()
        # Snapshot RETURNING before commit expires the row and another writer can change it.
        result = serialize_rating(saved)
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    ranking_cache.invalidate_both_rankings()
    return result


def delete_rating(location_id: int, user_id: int) -> None:
    get_or_404(FishingLocation, location_id)
    try:
        deleted = db.session.scalar(
            delete(Rating)
            .where(Rating.location_id == location_id, Rating.user_id == user_id)
            .returning(Rating.id)
        )
        if deleted is None:
            raise NotFoundError("You have not rated this location.")
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    ranking_cache.invalidate_both_rankings()


def rating_summaries(location_ids: list[int]) -> dict[int, tuple[float, int]]:
    """Fetch all summaries for the requested page without changing location pagination."""
    if not location_ids:
        return {}
    statement = (
        select(Rating.location_id, func.round(func.avg(Rating.score), 2), func.count())
        .where(Rating.location_id.in_(location_ids))
        .group_by(Rating.location_id)
    )
    return {
        location_id: (float(average), count)
        for location_id, average, count in db.session.execute(statement)
    }
