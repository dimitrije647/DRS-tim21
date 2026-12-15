"""Shared enumerations used by models, API payloads and the frontend types.

Values are stored as strings (VARCHAR + CHECK constraint), so adding a value
later only needs a small migration that recreates the CHECK constraint.
Keep these in sync with client/src/types/ and docs/openapi.yaml.
"""

from enum import StrEnum

from sqlalchemy import Enum


class UserRole(StrEnum):
    ANGLER = "ANGLER"  # default for new users
    AUTHOR = "AUTHOR"  # may publish fishing locations
    ADMIN = "ADMIN"  # administration


class Gender(StrEnum):
    MALE = "MALE"
    FEMALE = "FEMALE"
    OTHER = "OTHER"


class WaterType(StrEnum):
    RIVER = "RIVER"
    LAKE = "LAKE"
    RESERVOIR = "RESERVOIR"
    POND = "POND"
    CANAL = "CANAL"
    SEA = "SEA"


class Difficulty(StrEnum):
    EASY = "EASY"
    MEDIUM = "MEDIUM"
    HARD = "HARD"


class Season(StrEnum):
    SPRING = "SPRING"
    SUMMER = "SUMMER"
    AUTUMN = "AUTUMN"
    WINTER = "WINTER"
    ALL_YEAR = "ALL_YEAR"


class TimeOfDay(StrEnum):
    DAWN = "DAWN"
    MORNING = "MORNING"
    AFTERNOON = "AFTERNOON"
    EVENING = "EVENING"
    NIGHT = "NIGHT"
    ANY_TIME = "ANY_TIME"


def string_enum(enum_class: type[StrEnum], name: str) -> Enum:
    """SQLAlchemy column type for a StrEnum: VARCHAR with a named CHECK constraint."""
    return Enum(
        enum_class,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=20,
        validate_strings=True,
    )
