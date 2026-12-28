"""Fishing location queries and mutations."""

from collections.abc import Mapping
from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import joinedload, selectinload
from werkzeug.datastructures import MultiDict

from app.extensions import db
from app.models.enums import Difficulty, Season, TimeOfDay, WaterType
from app.models.interactions import Favorite, Rating
from app.models.location import MAX_TAG_LENGTH, MAX_TAGS, FishingLocation, FishSpecies
from app.models.user import User
from app.utils.errors import NotFoundError, ValidationError
from app.utils.pagination import paginate
from app.utils.time import utc_now
from app.utils.validation import parse_enum, require_fields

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


def _popular_location_query():
    # Each join must contribute at most one row per location, even with many favorites.
    ratings = (
        select(
            Rating.location_id,
            func.round(func.avg(Rating.score), 2).label("average_rating"),
            func.count().label("rating_count"),
            func.sum(Rating.score - 3).label("support"),
        )
        .group_by(Rating.location_id)
        .subquery()
    )
    favorites = (
        select(Favorite.location_id, func.count().label("favorite_count"))
        .group_by(Favorite.location_id)
        .subquery()
    )
    favorite_count = func.coalesce(favorites.c.favorite_count, 0)
    rating_count = func.coalesce(ratings.c.rating_count, 0).label("rating_count")
    score = (favorite_count + func.coalesce(ratings.c.support, 0)).label("popularity_score")
    return (
        _location_query()
        .outerjoin(ratings, ratings.c.location_id == FishingLocation.id)
        .outerjoin(favorites, favorites.c.location_id == FishingLocation.id)
        .add_columns(ratings.c.average_rating, rating_count, score)
        .order_by(
            score.desc(), favorite_count.desc(), rating_count.desc(),
            FishingLocation.created_at.desc(), FishingLocation.id.desc(),
        )
    )


def list_popular_locations(
    args: MultiDict[str, str],
) -> list[tuple[FishingLocation, tuple[float, int] | None]]:
    limits = args.getlist("limit")
    limit = 10
    if limits:
        digits = limits[0].lstrip("0")
        if (len(limits) != 1 or not digits.isascii() or not digits.isdecimal()
                or len(digits) > 2 or int(digits) > 50):
            raise ValidationError(details={"limit": ["Provide one integer between 1 and 50."]})
        limit = int(digits)

    rows = db.session.execute(_popular_location_query().limit(limit))
    return [
        (location, (float(average), count) if count else None)
        for location, average, count, _score in rows
    ]


def get_location(location_id: int) -> FishingLocation:
    location = db.session.scalar(_location_query().where(FishingLocation.id == location_id))
    if location is None:
        raise NotFoundError()
    return location


def _valid_text(value: object) -> bool:
    if not isinstance(value, str) or "\x00" in value:
        return False
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _resolve_species(ids: object) -> list[FishSpecies]:
    if not isinstance(ids, list) or not ids:
        raise ValueError("Provide at least one fish species ID.")
    if any(type(item) is not int or not 1 <= item <= 2_147_483_647 for item in ids):
        raise ValueError("Species IDs must be positive 32-bit integers.")
    unique_ids = set(ids)
    statement = select(FishSpecies).where(FishSpecies.id.in_(unique_ids)).order_by(FishSpecies.name)
    species = list(db.session.scalars(statement))
    if len(species) != len(unique_ids):
        raise ValueError("One or more fish species do not exist.")
    return species


def _validate_location(data: dict, *, partial: bool) -> dict:
    """Build only writable values without changing a persistent location."""
    enums = {
        "water_type": WaterType,
        "recommended_season": Season,
        "recommended_time_of_day": TimeOfDay,
        "difficulty": Difficulty,
    }
    # Minimum, maximum and fractional digits supported by the database.
    numbers = {
        "latitude": (-90, 90, 6),
        "longitude": (-180, 180, 6),
        "recommended_duration_hours": (Decimal("0.1"), 720, 1),
    }
    values = {}
    errors = {}
    required = ("name", "fish_species_ids", "recommended_anglers", *enums, *numbers)
    if partial:
        required = tuple(field for field in required if field in data)
    try:
        require_fields(data, *required)
    except ValidationError as exc:
        errors.update(exc.details)

    for field, limit in (
        ("name", 120), ("description", None), ("equipment_and_bait", None),
        ("fishing_technique", 200), ("image_url", 500),
    ):
        if field not in data or field in errors:
            continue
        value = data[field]
        if value is None:
            values[field] = None
        elif not _valid_text(value):
            errors[field] = ["Must be a valid string."]
        elif limit and len(value.strip()) > limit:
            errors[field] = [f"Must be at most {limit} characters long."]
        else:
            values[field] = value.strip() or None

    for field, enum_class in enums.items():
        if field not in data or field in errors:
            continue
        value = data[field]
        try:
            parsed = parse_enum(enum_class, value.strip() if isinstance(value, str) else value, field)
        except ValidationError as exc:
            errors.update(exc.details)
        else:
            values[field] = parsed

    for field, (minimum, maximum, scale) in numbers.items():
        if field not in data or field in errors:
            continue
        raw = data[field]
        if type(raw) not in (int, float):
            errors[field] = ["Must be a number."]
            continue
        number = Decimal(str(raw))
        if not number.is_finite() or not minimum <= number <= maximum:
            errors[field] = [f"Must be between {minimum} and {maximum}."]
        elif number != round(number, scale):
            errors[field] = [f"Use at most {scale} decimal places."]
        else:
            values[field] = number

    anglers = data.get("recommended_anglers")
    if "recommended_anglers" in data and "recommended_anglers" not in errors:
        if type(anglers) is not int or not 1 <= anglers <= 50:
            errors["recommended_anglers"] = ["Must be an integer between 1 and 50."]
        else:
            values["recommended_anglers"] = anglers

    tags = data.get("tags", [])
    if not isinstance(tags, list) or len(tags) > MAX_TAGS:
        errors["tags"] = [f"Provide an array of at most {MAX_TAGS} tags."]
    elif any(not _valid_text(tag) or len(tag) > MAX_TAG_LENGTH for tag in tags):
        errors["tags"] = [f"Tags must be strings of at most {MAX_TAG_LENGTH} characters."]
    elif "tags" in data:
        try:
            # Run the model's tag validator before touching the persisted row.
            values["tags"] = FishingLocation(tags=tags).tags
        except ValueError as exc:
            errors["tags"] = [str(exc)]

    if "fish_species_ids" in data and "fish_species_ids" not in errors:
        try:
            values["fish_species"] = _resolve_species(data["fish_species_ids"])
        except ValueError as exc:
            errors["fish_species_ids"] = [str(exc)]
    if errors:
        raise ValidationError(details=errors)
    return values


def create_location(author: User, data: dict) -> FishingLocation:
    location = FishingLocation(author_id=author.id, **_validate_location(data, partial=False))
    db.session.add(location)
    db.session.commit()
    return location


def update_location(location: FishingLocation, data: dict) -> None:
    values = _validate_location(data, partial=True)
    # Association-table writes alone do not trigger TimestampMixin.onupdate.
    if "fish_species" in values and values["fish_species"] != location.fish_species:
        location.updated_at = utc_now()
    for field, value in values.items():
        setattr(location, field, value)
    db.session.commit()


def delete_location(location: FishingLocation) -> None:
    db.session.delete(location)
    db.session.commit()
