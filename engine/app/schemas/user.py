"""User serialisation — matches `User` / `PublicUser` in client/src/types/user.ts
and docs/openapi.yaml. Never serialise password_hash."""

from typing import Any

from app.models.user import User
from app.utils.time import to_iso


def serialize_public_user(user: User) -> dict[str, Any]:
    """Safe for anyone (author cards, comments, public profiles)."""
    return {
        "id": user.id,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "role": user.role.value,
        "profile_image_url": user.profile_image_url,
    }


def serialize_user(user: User) -> dict[str, Any]:
    """Full profile: only for the user themself and administrators."""
    return {
        **serialize_public_user(user),
        "email": user.email,
        "date_of_birth": to_iso(user.date_of_birth),
        "gender": user.gender.value,
        "country": user.country,
        "street": user.street,
        "street_number": user.street_number,
        "created_at": to_iso(user.created_at),
        "updated_at": to_iso(user.updated_at),
    }
