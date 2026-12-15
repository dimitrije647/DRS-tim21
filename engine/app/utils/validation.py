"""Request validation helpers.

Convention: validate in the route/service, collect *all* field problems, then
raise one ValidationError whose details map field names to lists of messages:

    {"error": {"code": "VALIDATION_ERROR", "message": "...",
               "details": {"latitude": ["Must be between -90 and 90."]}}}
"""

from enum import StrEnum
from typing import Any

from flask import request

from app.utils.errors import ValidationError

REQUIRED_MESSAGE = "This field is required."


def get_json_object() -> dict[str, Any]:
    """Return the JSON request body, which must be a JSON object."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValidationError("The request body must be a JSON object.")
    return data


def require_fields(data: dict[str, Any], *fields: str) -> None:
    missing = {
        field: [REQUIRED_MESSAGE]
        for field in fields
        if data.get(field) is None or (isinstance(data.get(field), str) and not data[field].strip())
    }
    if missing:
        raise ValidationError(details=missing)


def parse_enum[E: StrEnum](enum_class: type[E], value: Any, field: str) -> E:
    try:
        return enum_class(value)
    except ValueError:
        allowed = ", ".join(member.value for member in enum_class)
        raise ValidationError(details={field: [f"Must be one of: {allowed}."]}) from None
