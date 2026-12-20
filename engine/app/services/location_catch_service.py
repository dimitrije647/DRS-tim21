"""Public catch feed for fishing locations."""

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.extensions import db
from app.models.catch import CatchRecord
from app.models.location import FishingLocation
from app.utils.errors import NotFoundError
from app.utils.pagination import paginate


def list_location_catches(location_id: int):

    if not 1 <= location_id <= 2_147_483_647:
        raise NotFoundError("Fishing location not found.")

    location = db.session.get(
        FishingLocation,
        location_id,
    )

    if location is None:
        raise NotFoundError("Fishing location not found.")

    statement = (
        select(CatchRecord)
        .options(
            joinedload(CatchRecord.user),
            joinedload(CatchRecord.location),
            joinedload(CatchRecord.fish_species),
        )
        .where(CatchRecord.location_id == location_id)
        .order_by(
            CatchRecord.caught_at.desc(),
            CatchRecord.id.desc(),
        )
    )

    return paginate(statement)