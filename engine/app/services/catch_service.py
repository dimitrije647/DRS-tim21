"""Catch diary business logic."""

from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import joinedload

from app.extensions import db
from app.models.catch import CatchRecord
from app.models.location import FishingLocation, FishSpecies
from app.models.user import User
from app.utils.errors import NotFoundError, ValidationError
from app.utils.pagination import paginate
from app.utils.time import utc_now
from app.utils.validation import require_fields


_SORTS = {
    "caught_at": (
        CatchRecord.caught_at.asc(),
        CatchRecord.id.asc(),
    ),
    "-caught_at": (
        CatchRecord.caught_at.desc(),
        CatchRecord.id.desc(),
    ),
    "weight_kg": (
        CatchRecord.weight_kg.asc(),
        CatchRecord.id.asc(),
    ),
    "-weight_kg": (
        CatchRecord.weight_kg.desc(),
        CatchRecord.id.desc(),
    ),
}


def validate_catch(data: dict, *, partial: bool = False) -> dict:

    values = {}
    errors = {}

    required = (
        "fish_species_id",
        "weight_kg",
        "caught_at",
    )

    if partial:
        required = tuple(
            field for field in required if field in data
        )

    try:
        require_fields(data, *required)
    except ValidationError as exc:
        errors.update(exc.details)

    # Validate foreign keys.
    for field, model in (
        ("fish_species_id", FishSpecies),
        ("location_id", FishingLocation),
    ):
        if field not in data or field in errors:
            continue

        value = data[field]

        if field == "location_id" and value is None:
            values[field] = None
            continue

        if type(value) is not int or not 1 <= value <= 2_147_483_647:
            errors[field] = ["Must be a positive integer."]

        elif db.session.get(model, value) is None:
            errors[field] = ["Referenced resource does not exist."]

        else:
            values[field] = value

    # Validate weight and length.
    for field, minimum, maximum, scale in (
        ("weight_kg", Decimal("0.001"), Decimal("999.999"), 3),
        ("length_cm", Decimal("0.1"), Decimal("9999.9"), 1),
    ):
        if field not in data or field in errors:
            continue

        raw = data[field]

        if field == "length_cm" and raw is None:
            values[field] = None
            continue

        if type(raw) not in (int, float):
            errors[field] = ["Must be a number."]
            continue

        number = Decimal(str(raw))

        if not number.is_finite() or not minimum <= number <= maximum:
            errors[field] = [
                f"Must be between {minimum} and {maximum}."
            ]

        elif number != round(number, scale):
            errors[field] = [
                f"Use at most {scale} decimal places."
            ]

        else:
            values[field] = number

    # Validate catch timestamp.
    if "caught_at" in data and "caught_at" not in errors:

        try:
            raw = data["caught_at"]

            if not isinstance(raw, str):
                raise ValueError()

            caught_at = datetime.fromisoformat(raw)

            if caught_at.utcoffset() is None:
                raise ValueError()

            caught_at = caught_at.astimezone(timezone.utc)

            if caught_at > utc_now():
                errors["caught_at"] = [
                    "Catch date cannot be in the future."
                ]

            else:
                values["caught_at"] = caught_at

        except (ValueError, TypeError, OverflowError):
            errors["caught_at"] = [
                "Must be a valid ISO 8601 datetime with timezone."
            ]

    # Validate optional text fields.
    for field, limit in (
        ("notes", 2000),
        ("image_url", 500),
    ):
        if field not in data:
            continue

        value = data[field]

        if value is None:
            values[field] = None
            continue

        if not isinstance(value, str) or "\x00" in value:
            errors[field] = ["Must be a valid string."]
            continue

        try:
            value.encode("utf-8")

        except UnicodeEncodeError:
            errors[field] = ["Must be a valid string."]
            continue

        if len(value.strip()) > limit:
            errors[field] = [
                f"Must be at most {limit} characters long."
            ]

        else:
            values[field] = value.strip() or None

    if errors:
        raise ValidationError(details=errors)

    return values


# ---------------- CREATE ----------------


def create_catch(user: User, data: dict) -> CatchRecord:

    values = validate_catch(data)

    catch = CatchRecord(
        user_id=user.id,
        **values,
    )

    db.session.add(catch)
    db.session.commit()

    return catch


# ---------------- READ ----------------


def list_catches(user: User, args):

    statement = (
        select(CatchRecord)
        .options(
            joinedload(CatchRecord.location),
            joinedload(CatchRecord.fish_species),
        )
        .where(CatchRecord.user_id == user.id)
    )

    errors = {}

    # Filter by location or fish species.
    for field, column in (
        ("location_id", CatchRecord.location_id),
        ("fish_species_id", CatchRecord.fish_species_id),
    ):
        if field not in args:
            continue

        raw = args[field].lstrip("0")

        if (
            not raw.isascii()
            or not raw.isdecimal()
            or len(raw) > 10
        ):
            errors[field] = ["Must be a positive integer."]
            continue

        value = int(raw)

        if not 1 <= value <= 2_147_483_647:
            errors[field] = ["Must be a positive integer."]

        else:
            statement = statement.where(column == value)

    # Filter by date range.
    dates = {}

    for field in ("from", "to"):
        if field not in args:
            continue

        try:
            value = datetime.fromisoformat(args[field])

            if value.utcoffset() is None:
                raise ValueError()

            dates[field] = value.astimezone(timezone.utc)

        except (ValueError, OverflowError):
            errors[field] = [
                "Must be a valid ISO 8601 datetime with timezone."
            ]

    if "from" in dates:
        statement = statement.where(
            CatchRecord.caught_at >= dates["from"]
        )

    if "to" in dates:
        statement = statement.where(
            CatchRecord.caught_at <= dates["to"]
        )

    if (
        "from" in dates
        and "to" in dates
        and dates["from"] > dates["to"]
    ):
        errors["from"] = [
            "Must not be later than the end date."
        ]

    # Sorting.
    sort = args.get("sort", "-caught_at")

    if sort not in _SORTS:
        errors["sort"] = [
            f"Must be one of: {', '.join(_SORTS)}."
        ]

    if errors:
        raise ValidationError(details=errors)

    return paginate(
        statement.order_by(*_SORTS[sort])
    )


def get_catch(catch_id: int) -> CatchRecord:

    if not 1 <= catch_id <= 2_147_483_647:
        raise NotFoundError("Catch not found.")

    catch = db.session.get(CatchRecord, catch_id)

    if catch is None:
        raise NotFoundError("Catch not found.")

    return catch


# ---------------- UPDATE ----------------


def update_catch(
    catch: CatchRecord,
    data: dict,
) -> CatchRecord:

    values = validate_catch(data, partial=True)

    for field, value in values.items():
        setattr(catch, field, value)

    db.session.commit()

    return catch


# ---------------- DELETE ----------------


def delete_catch(catch: CatchRecord) -> None:

    db.session.delete(catch)
    db.session.commit()


# ---------------- RECORD CATCHES ----------------


def list_record_catches(args):

    errors = {}
    filters = []

    # Optional filters.
    for field, column in (
        ("location_id", CatchRecord.location_id),
        ("fish_species_id", CatchRecord.fish_species_id),
    ):
        if field not in args:
            continue

        raw = args[field].lstrip("0")

        if (
            not raw.isascii()
            or not raw.isdecimal()
            or len(raw) > 10
        ):
            errors[field] = ["Must be a positive integer."]
            continue

        value = int(raw)

        if not 1 <= value <= 2_147_483_647:
            errors[field] = ["Must be a positive integer."]

        else:
            filters.append(column == value)

    # Limit the number of returned records.
    raw_limit = args.get("limit", "10")

    try:
        limit = int(raw_limit)

        if not 1 <= limit <= 50:
            raise ValueError()

    except ValueError:
        errors["limit"] = [
            "Must be an integer between 1 and 50."
        ]

    if errors:
        raise ValidationError(details=errors)

    # Rank catches within each fish species.
    ranked = (
        select(
            CatchRecord.id.label("catch_id"),
            func.row_number().over(
                partition_by=CatchRecord.fish_species_id,
                order_by=(
                    CatchRecord.weight_kg.desc(),
                    CatchRecord.caught_at.asc(),
                    CatchRecord.id.asc(),
                ),
            ).label("position"),
        )
        .where(*filters)
        .subquery()
    )

    # Select the heaviest catch from each species.
    statement = (
        select(CatchRecord)
        .join(
            ranked,
            ranked.c.catch_id == CatchRecord.id,
        )
        .where(ranked.c.position == 1)
        .options(
            joinedload(CatchRecord.user),
            joinedload(CatchRecord.location),
            joinedload(CatchRecord.fish_species),
        )
        .order_by(
            CatchRecord.weight_kg.desc(),
            CatchRecord.id.asc(),
        )
        .limit(limit)
    )

    return list(db.session.scalars(statement))