"""Pagination convention for list endpoints.

Query parameters: ``page`` (1-based, default 1) and ``per_page`` (default 20, max 100).
Response: {"data": [...], "meta": {"page", "per_page", "total", "pages"}}

    items, meta = paginate(select(FishingLocation).order_by(FishingLocation.id))
    return success_response([serialize_location(item) for item in items], meta=meta)
"""

from typing import Any

from flask import request
from sqlalchemy import Select

from app.extensions import db
from app.utils.errors import ValidationError

DEFAULT_PER_PAGE = 20
MAX_PER_PAGE = 100
MAX_OFFSET = 2**63 - 1  # PostgreSQL OFFSET is a signed bigint.


def _positive_int(name: str, default: int, maximum: int | None = None) -> int:
    raw = request.args.get(name)
    if raw is None or raw == "":
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ValidationError(details={name: ["Must be an integer."]}) from None
    if value < 1 or (maximum is not None and value > maximum):
        message = f"Must be between 1 and {maximum}." if maximum else "Must be 1 or greater."
        raise ValidationError(details={name: [message]})
    return value


def get_pagination_args() -> tuple[int, int]:
    page = _positive_int("page", 1)
    per_page = _positive_int("per_page", DEFAULT_PER_PAGE, MAX_PER_PAGE)
    if (page - 1) * per_page > MAX_OFFSET:
        raise ValidationError(details={"page": ["Page offset is too large for this page size."]})
    return page, per_page


def paginate(statement: Select) -> tuple[list[Any], dict[str, int]]:
    """Run a SELECT with the request's pagination parameters. Always add an ORDER BY."""
    page, per_page = get_pagination_args()
    result = db.paginate(statement, page=page, per_page=per_page, error_out=False)
    meta = {
        "page": page,
        "per_page": per_page,
        "total": result.total or 0,
        "pages": result.pages,
    }
    return list(result.items), meta
