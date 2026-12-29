"""Writable comment fields and public representation."""

from typing import Any

from app.models.interactions import Comment
from app.schemas.user import serialize_public_user
from app.utils.errors import ValidationError
from app.utils.image_url import parse_image_url
from app.utils.time import to_iso
from app.utils.validation import REQUIRED_MESSAGE


def validate_comment(data: dict[str, Any], *, partial: bool = False) -> dict:
    values = {}
    errors = {}
    for field, limit in (("title", None), ("content", 2000)):
        if partial and field not in data:
            continue
        value = data.get(field)
        if isinstance(value, str):
            value = value.strip()
        if value is None or value == "":
            errors[field] = [REQUIRED_MESSAGE]
        elif not isinstance(value, str) or "\x00" in value:
            errors[field] = ["Must be a valid string."]
        elif limit and len(value) > limit:
            errors[field] = [f"Must be at most {limit} characters long."]
        else:
            try:
                value.encode("utf-8")
            except UnicodeEncodeError:
                errors[field] = ["Must be a valid string."]
            else:
                values[field] = value
    if not partial or "image_url" in data:
        try:
            values["image_url"] = parse_image_url(data.get("image_url"))
        except ValueError as exc:
            errors["image_url"] = [str(exc)]
    if errors:
        raise ValidationError(details=errors)
    return values


def serialize_comment(comment: Comment) -> dict[str, Any]:
    return {
        "id": comment.id,
        "location_id": comment.location_id,
        "user_id": comment.user_id,
        "user": serialize_public_user(comment.user),
        "title": comment.title,
        "content": comment.content,
        "image_url": comment.image_url,
        "created_at": to_iso(comment.created_at),
        "updated_at": to_iso(comment.updated_at),
    }
