"""Fishing location queries."""

from collections.abc import Mapping

from sqlalchemy import or_, select
from sqlalchemy.orm import joinedload, selectinload

from app.extensions import db
from app.models.enums import Difficulty, WaterType
from app.models.location import MAX_TAG_LENGTH, FishingLocation, FishSpecies
from app.utils.errors import NotFoundError, ValidationError
from app.utils.pagination import paginate
from app.utils.validation import parse_enum

_SORTS = {
    "created_at": (FishingLocation.created_at.asc(), FishingLocation.id.asc()),
    "-created_at": (FishingLocation.created_at.desc(), FishingLocation.id.desc()),
    "name": (FishingLocation.name.asc(), FishingLocation.id.asc()),
    "-name": (FishingLocation.name.desc(), FishingLocation.id.desc()),
}


def _location_query():
    return select(FishingLocation).options(
        joinedload(FishingLocation.author),
        selectinload(FishingLocation.fish_species),
    )


def list_locations(args: Mapping[str, str]) -> tuple[list[FishingLocation], dict[str, int]]:
    """Filter and order locations before counting and selecting the requested page."""
    statement = _location_query()
    errors = {}

    query = args.get("q", "").strip()
    if query:
        statement = statement.where(
            or_(
                FishingLocation.name.icontains(query, autoescape=True),
                FishingLocation.description.icontains(query, autoescape=True),
            )
        )

    for field, enum_class, column in (
        ("water_type", WaterType, FishingLocation.water_type),
        ("difficulty", Difficulty, FishingLocation.difficulty),
    ):
        if field in args:
            try:
                value = parse_enum(enum_class, args[field], field)
            except ValidationError as exc:
                errors.update(exc.details)
            else:
                statement = statement.where(column == value)

    for field in ("author_id", "fish_species_id"):
        if field not in args:
            continue
        raw = args[field].lstrip("0")
        value_id = int(raw) if len(raw) <= 10 and raw.isascii() and raw.isdecimal() else 0
        if not 1 <= value_id <= 2_147_483_647:
            errors[field] = ["Must be a positive 32-bit integer."]
        elif field == "author_id":
            statement = statement.where(FishingLocation.author_id == value_id)
        else:
            statement = statement.where(FishingLocation.fish_species.any(FishSpecies.id == value_id))

    tag = " ".join(args.get("tag", "").split()).lower()
    if len(tag) > MAX_TAG_LENGTH:
        errors["tag"] = [f"Tags can be at most {MAX_TAG_LENGTH} characters long."]
    elif tag:
        statement = statement.where(FishingLocation.tags.contains([tag]))

    sort = args.get("sort", "-created_at")
    if sort not in _SORTS:
        errors["sort"] = [f"Must be one of: {', '.join(_SORTS)}."]
    if errors:
        raise ValidationError(details=errors)

    return paginate(statement.order_by(*_SORTS[sort]))


def get_location(location_id: int) -> FishingLocation:
    location = db.session.scalar(_location_query().where(FishingLocation.id == location_id))
    if location is None:
        raise NotFoundError()
    return location
