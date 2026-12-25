"""Public rating representation shared by listing and PUT."""

from typing import Any

from app.models.interactions import Rating
from app.schemas.user import serialize_public_user
from app.utils.time import to_iso


def serialize_rating(rating: Rating) -> dict[str, Any]:
    return {
        "id": rating.id,
        "location_id": rating.location_id,
        "user_id": rating.user_id,
        "user": serialize_public_user(rating.user),
        "score": rating.score,
        "created_at": to_iso(rating.created_at),
        "updated_at": to_iso(rating.updated_at),
    }
