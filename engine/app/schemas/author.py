"""Public author profile representation."""

from typing import Any

from app.models.catch import CatchRecord
from app.models.user import User
from app.schemas.catch import serialize_record_catch
from app.schemas.user import serialize_public_user
from app.services.author_service import AuthorStatistics
from app.utils.time import to_iso


def serialize_author_profile(
    author: User, stats: AuthorStatistics, catch: CatchRecord | None
) -> dict[str, Any]:
    return {
        **serialize_public_user(author),
        "created_at": to_iso(author.created_at),
        "location_count": stats.location_count,
        "average_rating": stats.average_rating,
        "rating_count": stats.rating_count,
        "largest_catch": serialize_record_catch(catch) if catch is not None else None,
    }
