"""Personal favorite fishing locations."""

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import joinedload

from app.extensions import db
from app.models.interactions import Favorite
from app.models.location import FishingLocation
from app.services import ranking_cache
from app.utils.auth import get_or_404
from app.utils.errors import ValidationError
from app.utils.pagination import paginate


def list_favorites(user_id: int) -> tuple[list[Favorite], dict[str, int]]:
    location = joinedload(Favorite.location)
    return paginate(
        select(Favorite)
        .where(Favorite.user_id == user_id)
        .options(
            location.joinedload(FishingLocation.author),
            location.selectinload(FishingLocation.fish_species),
        )
        .order_by(Favorite.created_at.desc(), Favorite.location_id.desc())
    )


def favorite_statuses(user_id: int, values: list[str]) -> dict[str, bool]:
    parts = values[0].split(",", 100) if len(values) == 1 else []
    if not 1 <= len(parts) <= 100:
        raise ValidationError(details={"location_ids": ["Provide one list of 1 to 100 IDs."]})

    statuses = {}
    for part in parts:
        # Bound the conversion even for input longer than Python's integer digit limit.
        digits = part.lstrip("0")
        if (not digits or not digits.isascii() or not digits.isdecimal()
                or len(digits) > 10 or int(digits) > 2_147_483_647):
            raise ValidationError(details={"location_ids": ["Expected positive 32-bit integer IDs."]})
        statuses[digits] = False

    statement = select(Favorite.location_id).where(
        Favorite.user_id == user_id, Favorite.location_id.in_([int(key) for key in statuses])
    )
    for location_id in db.session.scalars(statement):
        statuses[str(location_id)] = True
    return statuses


def set_favorite(location_id: int, user_id: int, *, enabled: bool) -> None:
    try:
        get_or_404(FishingLocation, location_id)
        if enabled:
            statement = (
                insert(Favorite)
                .values(user_id=user_id, location_id=location_id)
                .on_conflict_do_nothing(index_elements=[Favorite.user_id, Favorite.location_id])
            )
        else:
            statement = delete(Favorite).where(
                Favorite.user_id == user_id, Favorite.location_id == location_id
            )
        db.session.execute(statement)
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    ranking_cache.invalidate_popular_locations()
