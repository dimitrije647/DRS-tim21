"""Catch record serialisation."""

from typing import Any

from app.models.catch import CatchRecord
from app.models.location import FishingLocation
from app.schemas.location import serialize_fish_species
from app.schemas.user import serialize_public_user
from app.utils.time import to_iso


def serialize_location_summary(
    location: FishingLocation | None,
) -> dict[str, Any] | None:

    if location is None:
        return None

    return {
        "id": location.id,
        "name": location.name,
        "latitude": float(location.latitude),
        "longitude": float(location.longitude),
    }


def serialize_catch(
    catch: CatchRecord,
    *,
    include_notes: bool = True,
) -> dict[str, Any]:

    return {
        "id": catch.id,
        "user_id": catch.user_id,
        "location": serialize_location_summary(
            catch.location
        ),
        "fish_species": serialize_fish_species(
            catch.fish_species
        ),
        "weight_kg": float(catch.weight_kg),
        "length_cm": (
            float(catch.length_cm)
            if catch.length_cm is not None
            else None
        ),
        "caught_at": to_iso(catch.caught_at),
        "notes": catch.notes if include_notes else None,
        "image_url": catch.image_url,
        "created_at": to_iso(catch.created_at),
        "updated_at": to_iso(catch.updated_at),
    }


def serialize_record_catch(
    catch: CatchRecord,
) -> dict[str, Any]:

    return {
        "catch_id": catch.id,
        "fish_species": serialize_fish_species(
            catch.fish_species
        ),
        "weight_kg": float(catch.weight_kg),
        "length_cm": (
            float(catch.length_cm)
            if catch.length_cm is not None
            else None
        ),
        "caught_at": to_iso(catch.caught_at),
        "angler": serialize_public_user(catch.user),
        "location": serialize_location_summary(
            catch.location
        ),
    }